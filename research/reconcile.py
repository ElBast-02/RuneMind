"""Reconcile pinned comparison exports with a private WitchyBND PARAM directory."""

import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree

from backend.research_etl import boss_key, differences, index_rows, read_pinned_json, requirements

HAND = {"Light Bow", "Bow", "Greatbow", "Crossbow", "Ballista"}
STATS = {
    "str": "Strength", "dex": "Agility", "int": "Magic", "fai": "Faith", "arc": "Luck",
}
CHANNELS = {
    "physical": "Physics", "magic": "Magic", "fire": "Fire", "lightning": "Thunder", "holy": "Dark",
}


def read_table(directory, name):
    root = ElementTree.parse(directory / (name + ".param.xml")).getroot()
    defaults = {field.get("name"): field.get("defaultValue") for field in root.find("fields")}
    return index_rows([
        defaults | row.attrib | {"id": int(row.attrib["id"])} for row in root.find("rows")
    ])


def normalized_name(value):
    return " ".join(value.casefold().replace("’", "'").split()) if isinstance(value, str) else ""


def category_name(label):
    if not label:
        return "unknown-armament"
    if "Shield" in label:
        return "shield"
    if label == "Sacred Seal":
        return "sacred-seal"
    if label == "Glintstone Staff":
        return "glintstone-staff"
    if label == "Dual Catalyst":
        return "dual-catalyst"
    return "ranged-weapon" if label in HAND else "melee-or-hand-equipment"


def emit(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def reconcile(root, params):
    if root.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Private research outputs must be outside the repository.")
    ledger = json.loads((root / "manifests/sources.json").read_text(encoding="utf-8"))
    sources = {row["source"]: row for row in ledger}

    def load(source, path):
        entry = next(row for row in sources[source]["files"] if row["path"] == path)
        return read_pinned_json(root / "raw" / source / path, entry["sha256"])

    weapons = load("A", "data/weapons.json")
    upstream = load("B", "public/regulation-vanilla-v1.17.js")
    external_boss = load("A", "data/bosses.json")
    localization = load("E", "msg/engus/item.msgbnd.dcx.json")
    if weapons["meta"]["patch"] != "1.17" or weapons["meta"]["source"]["commit"] != sources["B"]["commit"]:
        raise ValueError("Unexpected weapon release or lineage.")
    b = next(entry for entry in sources["B"]["files"] if entry["path"] == "public/regulation-vanilla-v1.17.js")
    if weapons["meta"]["source"]["sha256"] != b["sha256"]:
        raise ValueError("Upstream bytes differ from the downstream provenance.")
    localized = {key.replace("\\", "/").rsplit("/", 1)[-1]: value for key, value in localization.items()}
    types = dict(weapons["weaponTypes"])
    contextual = defaultdict(list)
    a_count = 0
    for weapon in weapons["weapons"]:
        req = requirements(weapon["requirements"], documented_sparse=True)
        for record in weapon["infusions"]:
            contextual[(normalized_name(record["name"]), weapon["type"], record["reinforce"],
                        tuple(req.items()))].append(record)
            a_count += 1
    b_keys = Counter((normalized_name(x["name"]), x["weaponType"], x["reinforceTypeId"],
                      tuple(requirements(x["requirements"], documented_sparse=True).items()))
                     for x in upstream["weapons"])
    reconciled, findings = [], []
    coverage = defaultdict(Counter)
    for table, fmg, generic in (
        ("EquipParamWeapon", "WeaponName.fmg", None),
        ("EquipParamProtector", "ProtectorName.fmg", "armor"),
        ("EquipParamAccessory", "AccessoryName.fmg", "talisman"),
    ):
        names = localized[fmg]
        for identifier, row in sorted(read_table(params, table).items()):
            name = names.get(str(identifier))
            weapon_type = int(row["wepType"]) if generic is None else None
            category = generic or ("ammunition" if weapon_type in {81, 83, 85, 86}
                                   else category_name(types.get(weapon_type)))
            coverage[category]["raw"] += 1
            if isinstance(name, str) and name.strip():
                coverage[category]["localized"] += 1
            local = {"id": identifier, "namespace": table, "name": name, "category": category,
                     "eligibility": "unknown", "patch": "1.17.3", "weight": row.get("weight"),
                     "sources": {"numeric": f"local Binder 11730034/{table}/{identifier}",
                                 "name": f'{sources["E"]["commit"]}/{fmg}/{identifier}'}}
            if generic is None:
                local_req = {key: int(row["proper" + suffix]) for key, suffix in STATS.items()}
                local["requirements"] = local_req
                key = (normalized_name(name), weapon_type, int(row["reinforceTypeId"]),
                       tuple(local_req.items()))
                candidates = contextual.get(key, ())
                if len(candidates) > 1:
                    coverage[category]["ambiguous_comparison"] += 1
                if len(candidates) == 1:
                    external = candidates[0]
                    coverage[category]["corroborated_comparison"] += 1
                    attack = {channel: int(row["attackBase" + suffix]) for channel, suffix in CHANNELS.items()}
                    scaling = {key: Decimal(row["correct" + suffix]) / 100 for key, suffix in STATS.items()}
                    states = differences(attack, external.get("attack", {}))
                    states |= {"scaling_" + k: v for k, v in differences(
                        scaling, {k: Decimal(str(v)) for k, v in external.get("scaling", {}).items()}).items()}
                    coverage[category].update(states.values())
                    findings.append(dict(id=identifier, category=category, comparison_patch="1.17",
                                         comparison_locator=external["name"], fields=states))
            reconciled.append(local)

    encounters, keys = [], set()
    cycle = external_boss["meta"]["cycle"]
    npc_index = read_table(params, "NpcParam")
    npc_names = localized["NpcName.fmg"]
    npc_by_name = defaultdict(list)
    for identifier, row in npc_index.items():
        name = normalized_name(npc_names.get(row.get("nameId")))
        if name:
            npc_by_name[name].append(identifier)
    for raw in external_boss["bosses"]:
        row = raw | {"cycle": cycle}
        key = boss_key(row)
        if key[0] in keys:
            raise ValueError("Duplicate encounter slug.")
        keys.add(key[0])
        encounters.append({k: row.get(k) for k in ("id", "name", "location", "cycle", "hp", "defense", "negation", "status", "dlc")} |
                          {"local_npc_name_leads": npc_by_name.get(normalized_name(row["name"]), []),
                           "local_encounter_verified": False, "source_commit": sources["A"]["commit"]})
    emit(root / "normalized/equipment.json", reconciled)
    emit(root / "normalized/boss-encounters.json", encounters)
    emit(root / "conflicts/armament-field-checks.json", findings)
    pilot = json.loads(Path(__file__).with_name("pilot.json").read_text(encoding="utf-8"))
    pilot_rows = []
    for candidate in pilot["candidates"]:
        name = candidate["name"]
        if candidate["category"] == "boss":
            leads = [row["id"] for row in encounters if normalized_name(row["name"]) == normalized_name(name)]
        else:
            leads = [f'{row["namespace"]}/{row["id"]}' for row in reconciled
                     if normalized_name(row["name"]) == normalized_name(name)]
        pilot_rows.append({"name": name, "category": candidate["category"], "review_leads": leads,
                          "eligibility": "unverified", "approved": False})
    manifest = {"approved": False, "pilot_count": len(pilot_rows), "blocked": len(pilot_rows),
                "candidates": pilot_rows,
                "blocking_reasons": ["same-version localized identity and acquisition evidence",
                                     "encounter placement and phases", "reuse approval"],
                "required_game": {"app": "1.17.2", "regulation": "1.17.3", "binder": "11730034"}}
    emit(root / "manifests/candidate-review.json", manifest)
    summary = {"equipment_rows": len(reconciled), "encounters": len(encounters), "weapons_a": len(weapons["weapons"]),
               "infusions_a": a_count, "infusions_b": len(upstream["weapons"]),
               "context_keys_shared": len(contextual.keys() & b_keys.keys()),
               "duplicate_context_keys_a": sum(len(rows) > 1 for rows in contextual.values()),
               "comparison_sources_independent": False, "approved_base_game_candidates": 0,
               "coverage": coverage}
    emit(root / "validation/coverage.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_root", type=Path)
    parser.add_argument("param_directory", type=Path)
    parser.add_argument("--regulation-file", type=Path, required=True)
    parser.add_argument("--regulation-sha256", required=True)
    args = parser.parse_args()
    if hashlib.sha256(args.regulation_file.read_bytes()).hexdigest() != args.regulation_sha256.lower():
        parser.error("Local regulation checksum mismatch.")
    binder = ElementTree.parse(args.param_directory / "_witchy-bnd4.xml").getroot()
    if binder.findtext("version") != "11730034":
        parser.error("Unexpected local Binder version.")
    print(json.dumps(reconcile(args.private_root.resolve(), args.param_directory.resolve()), sort_keys=True))


if __name__ == "__main__":
    main()
