"""Private, offline reconciliation of the pinned Task 5 comparison inputs."""
import argparse
from collections import Counter, defaultdict
import hashlib
from difflib import get_close_matches
import json
import math
from pathlib import Path
import unicodedata

from research.reconcile import CHANNELS, STATS, emit, read_table

GROUPS = ("weapons", "shields", "armors", "talismans", "bosses", "classes")
ARMOR_SLOTS = {"helm": "0", "chest armor": "1", "gauntlets": "2", "gauntlet": "2", "leg armor": "3"}
FAN_COMMIT = "1d2626ceda5eb8c08997e345e303344a64edc106"
FAN_SNAPSHOT_DATE = "2022-05-30"
ATTRIBUTES = dict(zip(("Str", "Dex", "Int", "Fai", "Arc"), STATS.values(), strict=True))


def name_key(value):
    value = unicodedata.normalize("NFKC", value or "").casefold().replace("’", "'")
    return " ".join(value.split())


def number(value):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (ValueError, TypeError):
        return None
    return result if math.isfinite(result) else None


def compare(source, local, tolerance=0.0001):
    source, local = number(source), number(local)
    state = ("unknown" if local is None else "local_observed" if source is None
             else "agree" if abs(source - local) <= tolerance else "conflict")
    return {"source": source, "local": local, "state": state}


def values(entries, value="amount"):
    return {row["name"]: row.get(value) for row in entries}


def load_inputs(raw, pins):
    data = {}
    for key, pin in pins.items():
        content = (raw / (key + ".json")).read_bytes()
        if len(content) != pin["bytes"] or hashlib.sha256(content).hexdigest() != pin["sha256"]:
            raise ValueError(f"Input integrity failure: {key}")
        data[key] = json.loads(content)
    if set(data) != {*GROUPS, "Aweapons", "Abosses", "labels"}:
        raise ValueError("Unexpected source inventory")
    return data


def localized_index(table, labels):
    index = defaultdict(list)
    for identifier, row in table.items():
        key = name_key(labels.get(str(identifier)))
        if key:
            index[key].append(row)
    return index


def equipment_fields(group, source, local):
    checks = {"weight": compare(source.get("weight"), local.get("weight"))}
    if group in {"weapons", "shields"}:
        requirements = values(source.get("requiredAttributes", []))
        attack = values(source.get("attack", []))
        guard = values(source.get("defence", []))
        for short, suffix in ATTRIBUTES.items():
            checks[f"requirements.{short}"] = compare(requirements.get(short), local.get("proper" + suffix))
            checks[f"scaling_coefficient.{short}"] = compare(None, local.get("correct" + suffix))
        for label, suffix in zip(("Phy", "Mag", "Fire", "Ligt", "Holy"), CHANNELS.values(), strict=True):
            checks[f"attack.{label}"] = compare(attack.get(label), local.get("attackBase" + suffix))
        for label, suffix in zip(("Phy", "Mag", "Fire", "Ligt", "Holy"), ("phys", "mag", "fire", "thun", "dark"), strict=True):
            checks[f"guard.{label}"] = compare(guard.get(label), local.get(suffix + "GuardCutRate"))
        checks["guard.Boost"] = compare(guard.get("Boost"), local.get("staminaGuardDef"))
        checks["reinforcement_id"] = compare(None, local.get("reinforceTypeId"))
    elif group == "armors":
        defenses = values(source.get("dmgNegation", []))
        for label, suffix in zip(("Phy", "Strike", "Slash", "Pierce", "Magic", "Fire", "Ligt", "Holy"),
                                 ("neutral", "blow", "slash", "thrust", "magic", "fire", "thunder", "dark"), strict=True):
            rate = number(local.get(suffix + "DamageCutRate"))
            result = compare(defenses.get(label), None if rate is None else round(100 * (1 - rate), 6), 0.001)
            if (result["state"] == "conflict" and result["source"] == math.floor(result["local"])):
                result["state"] = "possible_truncation"
            checks[f"defense.{label}"] = result
        resistances = values(source.get("resistance", []))
        for label, suffix in zip(("Immunity", "Robustness", "Focus", "Vitality"), ("Poison", "Blood", "Sleep", "Curse"), strict=True):
            checks[f"resistance.{label}"] = compare(resistances.get(label), local.get("resist" + suffix))
    return checks


def unique_match(group, source, candidates, types):
    if group in {"weapons", "shields"}:
        category = name_key(source.get("category"))
        category_matches = [r for r in candidates if name_key(types.get(int(r["wepType"]))) == category]
        if category_matches:
            candidates = category_matches
    elif group == "armors":
        slot = ARMOR_SLOTS.get(name_key(source.get("category")))
        if slot:
            candidates = [r for r in candidates if r.get("protectorCategory") == slot]
    if len(candidates) > 1:
        weight_matches = [r for r in candidates if compare(source.get("weight"), r.get("weight"))["state"] == "agree"]
        if weight_matches:
            candidates = weight_matches
    return candidates


def reconcile(data, params, pins):
    labels = {key.replace("\\", "/").rsplit("/", 1)[-1]: value for key, value in data["labels"].items()}
    indexes = {}
    for group, table, fmg in (("weapons", "EquipParamWeapon", "WeaponName.fmg"),
                              ("armors", "EquipParamProtector", "ProtectorName.fmg"),
                              ("talismans", "EquipParamAccessory", "AccessoryName.fmg")):
        indexes[group] = localized_index(read_table(params, table), labels[fmg])
    indexes["shields"] = indexes["weapons"]
    types = dict(data["Aweapons"]["weaponTypes"])
    reinforcement = read_table(params, "ReinforceParamWeapon")
    acquisition = defaultdict(list)
    for row in read_table(params, "ShopLineupParam").values():
        category = {"0": "weapons", "1": "armors", "2": "talismans"}.get(row["equipType"])
        if category:
            acquisition[category, int(row["equipId"])].append(["ShopLineupParam", row["id"]])
    for table in ("ItemLotParam_map", "ItemLotParam_enemy"):
        for row in read_table(params, table).values():
            for slot in range(1, 9):
                category = {"2": "weapons", "3": "armors", "4": "talismans"}.get(row[f"lotItemCategory{slot:02}"])
                if category:
                    acquisition[category, int(row[f"lotItemId{slot:02}"])].append([table, row["id"]])
    comparison = defaultdict(list)
    for weapon in data["Aweapons"]["weapons"]:
        for infusion in weapon["infusions"]:
            comparison[name_key(infusion["name"]), weapon["type"], infusion["reinforce"]].append(infusion)
    a_bosses = defaultdict(list)
    for row in data["Abosses"]["bosses"]:
        a_bosses[name_key(row["name"])].append(row)
    classes = read_table(params, "CharaInitParam")
    class_names = ("Vagabond", "Warrior", "Hero", "Bandit", "Astrologer", "Prophet", "Confessor", "Samurai", "Prisoner", "Wretch")
    class_ids = {name_key(name): 3000 + i for i, name in enumerate(class_names)}
    class_fields = dict(zip(("vigor", "mind", "endurance", "strength", "dexterity", "intelligence", "faith", "arcane"),
                            ("baseVit", "baseWil", "baseEnd", "baseStr", "baseDex", "baseMag", "baseFai", "baseLuc"), strict=True))
    records, seen = [], {}
    for group in GROUPS:
        for source in data[group]:
            key = name_key(source["name"])
            source_id = source["id"]
            record = {"group": group, "source_id": source_id, "name": unicodedata.normalize("NFKC", source["name"]).strip(),
                      "source_sha256": pins[group]["sha256"], "source_patch": None, "target_regulation": "1.17.3",
                      "scope": "unresolved", "approved": False, "public_eligible": False,
                      "private_eligible": False, "fields": {}, "state": "unmatched"}
            # Preserve input facts without copying artwork or descriptive prose.
            if FAN_COMMIT in pins[group]["url"]:
                record["source_snapshot_date"] = FAN_SNAPSHOT_DATE
                record["scope"] = "historical_pre_dlc_lead"
            record["reported"] = {k: v for k, v in source.items() if k not in {"id", "name", "image", "description"}}
            numeric = {}
            for field in ("weight", "healthPoints"):
                if field in source:
                    numeric[field] = number(source[field])
            for field in ("attack", "defence", "requiredAttributes", "dmgNegation", "resistance"):
                if field in source:
                    numeric[field] = {key: number(value) for key, value in values(source[field]).items()}
            if "stats" in source:
                numeric["stats"] = {key: number(value) for key, value in source["stats"].items()}
            record["normalized_numeric"] = numeric
            identity = (group, key, json.dumps(record["reported"], sort_keys=True))
            if identity in seen:
                record.update(state="duplicate", duplicate_of=seen[identity])
            else:
                seen[identity] = source_id
                if group in indexes:
                    candidates = unique_match(group, source, indexes[group].get(key, []), types)
                    record["identity_leads"] = [r["id"] for r in candidates]
                    if len(candidates) == 1:
                        record.update(state="matched", parameter_id=candidates[0]["id"],
                                      fields=equipment_fields(group, source, candidates[0]))
                        local = candidates[0]
                        record["acquisition_leads"] = acquisition["weapons" if group == "shields" else group, local["id"]]
                        if group in {"weapons", "shields"}:
                            record["local_type"] = types.get(int(local["wepType"]))
                            path = int(local["reinforceTypeId"])
                            levels = [i - path for i in range(path, path + 26)
                                      if i in reinforcement and int(reinforcement[i]["maxReinforceLevel"]) == i - path]
                            record["reinforcement_level_leads"] = levels
                            matches = comparison[key, int(local["wepType"]), path]
                            if len(matches) == 1:
                                a = matches[0]
                                record["baseline_1_17"] = {
                                    f"attack.{channel}": compare(a["attack"].get(channel), local["attackBase" + suffix])
                                    for channel, suffix in CHANNELS.items()
                                } | {
                                    f"scaling.{attribute}": compare(a["scaling"].get(attribute),
                                                                   float(local["correct" + suffix]) / 100)
                                    for attribute, suffix in STATS.items()
                                }
                    elif candidates:
                        record["state"] = "ambiguous"
                    else:
                        # Spelling and category inconsistencies remain review leads.
                        record["alternate_label_leads"] = [
                            {"label": candidate_key,
                             "parameter_ids": [r["id"] for r in unique_match(group, source, indexes[group][candidate_key], types)]}
                            for candidate_key in get_close_matches(key, indexes[group], n=3, cutoff=0.78)
                        ]
                elif group == "classes":
                    if key in class_ids:
                        row = classes[class_ids[key]]
                        record["fields"] = {field: compare(source["stats"].get(field), row[column])
                                            for field, column in class_fields.items()}
                        record["state"] = "matched" if all(v["state"] == "agree" for v in record["fields"].values()) else "conflicting_class"
                        record["parameter_id"] = row["id"]
                        record["scope"] = "base_class_lead"
                    else:
                        record["state"] = "non_release_class"
                        record["scope"] = "excluded_non_release_class"
                else:
                    leads = a_bosses[key]
                    location = name_key(source.get("location"))
                    exact = [r for r in leads if name_key(r.get("location")) == location]
                    record["encounter_leads"] = [r["id"] for r in leads]
                    if len(exact) == 1:
                        record["state"] = "external_encounter_lead"
                        record["scope"] = "dlc_lead" if exact[0]["dlc"] else "base_game_lead"
                        record["external_hp"] = compare(source.get("healthPoints"), exact[0]["hp"])
                    elif leads:
                        record["state"] = "ambiguous_encounter"
            records.append(record)
    return records


def summarize(records):
    counts = defaultdict(Counter)
    fields = defaultdict(Counter)
    for row in records:
        group = row["group"]
        counts[group].update(["input", row["state"], "scope:" + row["scope"]])
        if any(v["state"] == "agree" for v in row["fields"].values()):
            counts[group]["at_least_one_field_agrees"] += 1
        if any(v["state"] == "conflict" for v in row["fields"].values()):
            counts[group]["has_conflict"] += 1
        if row.get("local_type") in {"Glintstone Staff", "Sacred Seal", "Dual Catalyst"}:
            counts[group]["catalyst_lead"] += 1
        if row.get("acquisition_leads"):
            counts[group]["acquisition_lead"] += 1
        for field, result in row.get("baseline_1_17", {}).items():
            fields[group]["baseline_1_17:" + field + ":" + result["state"]] += 1
        for field, result in row["fields"].items():
            fields[group][field + ":" + result["state"]] += 1
    return {"input": len(records), "normalized_unique": sum(r["state"] != "duplicate" for r in records),
            "matched": sum(r["state"] == "matched" for r in records),
            "verified_at_least_one_local_field": sum(any(v["state"] == "agree" for v in r["fields"].values()) for r in records),
            "eligible_private": 0, "eligible_public": 0, "imported": 0, "groups": counts, "fields": fields}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("pins", type=Path)
    parser.add_argument("params", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--regulation-file", type=Path, required=True)
    parser.add_argument("--regulation-sha256", required=True)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Private normalized records must remain outside the repository.")
    regulation_digest = hashlib.sha256(args.regulation_file.read_bytes()).hexdigest()
    if regulation_digest != args.regulation_sha256.lower():
        raise ValueError("Unexpected local regulation digest.")
    xml_hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in sorted(args.params.glob("*.param.xml"))}
    pins = json.loads(args.pins.read_text(encoding="utf-8"))
    records = reconcile(load_inputs(args.raw, pins), args.params, pins)
    args.output.mkdir(parents=True, exist_ok=True)
    path = args.output / "normalized.private.json"
    emit(path, {"version": "task5-v1", "records": records, "approved": False, "sources": pins, "regulation_sha256": regulation_digest, "xml_sha256": xml_hashes})
    result = summarize(records)
    result["manifest_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    emit(args.output / "quality-summary.json", result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"groups", "fields"}}, sort_keys=True))


if __name__ == "__main__":
    main()
