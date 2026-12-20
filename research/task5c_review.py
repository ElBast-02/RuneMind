"""Read-only Task 5C field adjudication using pinned local and comparison evidence.

Outputs are private review worksheets, never catalog-import authorization.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_EVEN
import hashlib
import json
import math
from pathlib import Path
import re

from backend.import_equipment import namespace, unique_object, validate_stats
from backend.pilot_review import TASK3B_TARGET
from research.reconcile import CHANNELS, STATS, emit, read_table
from research.task5_reconcile import load_inputs, name_key, number, values

HAND = {"weapon", "shield", "catalyst"}
ARMOR = {"head", "chest", "arms", "legs"}
ARMOR_CATEGORY = dict(zip(("0", "1", "2", "3"), ("head", "chest", "arms", "legs"), strict=True))
ATTR_NAMES = dict(zip(STATS, ("strength", "dexterity", "intelligence", "faith", "arcane"), strict=True))
SHORT_ATTR = dict(zip(STATS, ("Str", "Dex", "Int", "Fai", "Arc"), strict=True))
DAMAGE = dict(zip(CHANNELS, ("Phy", "Mag", "Fire", "Ligt", "Holy"), strict=True))
GUARD = dict(zip(CHANNELS, ("phys", "mag", "fire", "thun", "dark"), strict=True))
DEFENSE = {"physical": ("Phy", "neutral"), "strike": ("Strike", "blow"), "slash": ("Slash", "slash"),
           "pierce": ("Pierce", "thrust"), "magic": ("Magic", "magic"), "fire": ("Fire", "fire"),
           "lightning": ("Ligt", "thunder"), "holy": ("Holy", "dark")}
RESIST = {"immunity": ("Immunity", "resistPoison", "resistDisease"),
          "robustness": ("Robustness", "resistBlood", "resistFreeze"),
          "focus": ("Focus", "resistSleep", "resistMadness"),
          "vitality": ("Vitality", "resistCurse", "resistCurse")}
STATES = {"verified", "provisional", "conflicting", "unsupported", "missing"}
FEATURES = {"browsing", "attribute_compatibility", "equipment_weight", "equipment_load",
            "recommendation_ranking", "boss_analysis", "upgrade_level_validation", "upgrade_calculation"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def observation(value, source, locator, *, state="verified", reason="parameter_mapping", baseline=None):
    return {"status": state if value is not None else "missing", "value": value,
            "historical_value": source, "comparison_1_17": baseline, "locator": locator, "reason": reason}


def armor_display(rate):
    return float(((Decimal(1) - Decimal(rate)) * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_EVEN))


def preferred_defense(source, rate):
    value = armor_display(rate)
    reason = "parameter_mapping"
    if source is not None and source != value:
        reason = ("historical_truncation_consistent" if source == math.trunc(value)
                  else "historical_rounding_consistent" if source == round(value) else "historical_difference_unresolved_cause")
    return value, reason


def field_reason(source, value, *, baseline=None, focus=False, guard=False):
    if source is None:
        return "missing_historical_value"
    if math.isclose(source, value, abs_tol=.0001, rel_tol=0):
        return "agreement"
    if focus and source == 0 and value > 0:
        return "historical_zero_against_paired_local_resistance"
    if baseline is not None and math.isclose(baseline, value, abs_tol=.0001, rel_tol=0):
        return "baseline_1_17_agrees_with_target"
    if guard:
        return "historical_balance_change_plausible_exact_cause_unknown"
    return "historical_difference_unresolved_cause"


def material_path(row, tables, goods_labels):
    path = int(row["reinforceTypeId"])
    stages = []
    for level in range(1, 26):
        entry = tables["ReinforceParamWeapon"].get(path + level)
        if not entry or int(entry["maxReinforceLevel"]) != level:
            break
        material = tables["EquipMtrlSetParam"].get(int(entry["materialSetId"]))
        if not material:
            break
        goods = int(material["materialId01"])
        name = goods_labels.get(str(goods), "")
        if goods not in tables["EquipParamGoods"] or not name or "Smithing Stone" not in name:
            break
        stages.append({"level": level, "reinforce_id": path + level, "goods_id": goods,
                       "quantity": int(material["itemNum01"]), "somber": "Somber" in name})
    maximum = len(stages)
    kind = "standard" if maximum == 25 and not any(s["somber"] for s in stages) else (
        "somber" if maximum == 10 and all(s["somber"] for s in stages) else None)
    return {"path_id": path, "stages": stages, "classification": kind,
            "maximum": maximum if kind else None, "status": "provisional" if kind else "missing"}


def source_fields(record, tables, goods_labels, armament_reference):
    """Return raw observations and the independently supported subset usable by the schema."""
    group, identifier = record["group"], record["parameter_id"]
    table = {"weapons": "EquipParamWeapon", "shields": "EquipParamWeapon", "armors": "EquipParamProtector",
             "talismans": "EquipParamAccessory"}[group]
    row = tables[table][identifier]
    category = ("shield" if group == "shields" else "catalyst" if record.get("local_type") in
                {"Glintstone Staff", "Sacred Seal", "Dual Catalyst"} else "weapon") if group in {"weapons", "shields"} else (
                ARMOR_CATEGORY[row["protectorCategory"]] if group == "armors" else "talisman")
    fields, stats, extra = {}, {}, {}

    def add(key, field, value, historical=None, *, state="verified", reason=None, baseline=None, locator=None):
        fields[key] = observation(value, historical, locator or f"{table}/{identifier}/{field}", state=state,
                                  reason=reason or field_reason(historical, value, baseline=baseline), baseline=baseline)
        if fields[key]["status"] == "verified":
            parent, separator, child = key.partition(".")
            if separator:
                stats.setdefault(parent, {})[child] = value
            else:
                stats[parent] = value

    add("weight", "weight", float(row["weight"]), number(record["reported"].get("weight")))
    if category in HAND:
        base = tables["ReinforceParamWeapon"].get(int(row["reinforceTypeId"]))
        baseline = record.get("baseline_1_17", {})
        reference_path = armament_reference["reinforce"].get(row["reinforceTypeId"], [])
        reference_base = reference_path[0] if reference_path else None
        source_req = values(record["reported"].get("requiredAttributes", []))
        source_attack = values(record["reported"].get("attack", []))
        source_guard = values(record["reported"].get("defence", []))
        source_grade = values(record["reported"].get("scalesWith", []), "scaling")
        extra["historical_scaling_grades"] = source_grade
        for index, (short, suffix) in enumerate(STATS.items()):
            attribute = ATTR_NAMES[short]
            add(f"requirements.{attribute}", "proper" + suffix, int(row["proper" + suffix]),
                number(source_req.get(SHORT_ATTR[short])))
            coefficient = float(row["correct" + suffix]) / 100
            other = baseline.get("scaling." + short, {}).get("source")
            rate = None if base is None else float(base["correct" + suffix + "Rate"])
            supported = rate == 1 or (reference_base is not None and rate == reference_base["scaling"][index])
            effective = coefficient if rate is None else coefficient * rate
            add(f"scaling_coefficients.{attribute}", "correct" + suffix + "/100", effective, None,
                state="verified" if supported else "provisional", baseline=other,
                reason="percent_to_coefficient" if rate == 1 else "base_scaling_multiplier_corroborated" if supported
                else "nonunit_base_reinforcement_scaling")
            result = fields[f"scaling_coefficients.{attribute}"]
            result.update(raw_coefficient=coefficient, base_multiplier=rate)
            if supported:
                derived_grade = next((grade for threshold, grade in armament_reference["scalingTiers"]
                                      if effective >= threshold), "-")
                extra.setdefault("grade_comparison", {})[attribute] = {
                    "historical": source_grade.get(SHORT_ATTR[short]), "calculated_grade": derived_grade,
                    "grade_source": "1.17 comparison threshold table", "status": "provisional"}
        for index, (channel, suffix) in enumerate(CHANNELS.items()):
            raw = int(row["attackBase" + suffix])
            other = baseline.get("attack." + channel, {}).get("source")
            rate = None if base is None else Decimal(base[suffix.lower() + "AtkRate"])
            source = number(source_attack.get(DAMAGE[channel]))
            unit = rate == 1
            base_supported = base is not None and float(base["baseAtkRate"]) == 1
            multiplier_supported = (unit or (reference_base is not None and rate is not None
                                    and float(rate) == reference_base["attack"][index]))
            # Nonunit stage-zero factors are corroborated by the pinned calculator.
            # Its result is a base component; truncation is additionally checked against the historical display.
            effective = raw if rate is None else math.floor(Decimal(raw) * rate)
            supported = base_supported and multiplier_supported
            reason = (None if unit and supported else
                      "base_attack_multiplier_and_truncation_agree" if supported and source == effective else
                      "base_attack_multiplier_corroborated_historical_difference" if supported else
                      "nonunit_base_reinforcement_attack")
            add(f"base_damage.{channel}", "attackBase" + suffix, effective, source,
                state="verified" if supported else "provisional", baseline=other, reason=reason)
            fields[f"base_damage.{channel}"].update(raw_parameter=raw, base_multiplier=float(rate) if rate is not None else None,
                                                    additional_base_rate=number(base.get("baseAtkRate")) if base else None)
            raw_guard = float(row[GUARD[channel] + "GuardCutRate"])
            previous = number(source_guard.get(DAMAGE[channel]))
            add(f"guard.{channel}", GUARD[channel] + "GuardCutRate", raw_guard, previous,
                reason=field_reason(previous, raw_guard, guard=True))
        boost = float(row["staminaGuardDef"])
        previous = number(source_guard.get("Boost"))
        add("guard.boost", "staminaGuardDef", boost, previous, reason=field_reason(previous, boost, guard=True))
        extra["reinforcement"] = material_path(row, tables, goods_labels)
        fields["upgrade_max"] = observation(extra["reinforcement"]["maximum"], None,
                                             f"ReinforceParamWeapon/{row['reinforceTypeId']}/materialSetId",
                                             state="provisional", reason="material_path_requires_runtime_identity")
        fields["status_buildup"] = observation(None, None, f"{table}/{identifier}", reason="effect_semantics_not_validated")
        fields["upgrade_calculation"] = observation(None, None, f"{table}/{identifier}", reason="upgrade_curve_not_validated")
    elif category in ARMOR:
        defenses = values(record["reported"].get("dmgNegation", []))
        resistance = values(record["reported"].get("resistance", []))
        for key, (label, suffix) in DEFENSE.items():
            source = number(defenses.get(label))
            value, reason = preferred_defense(source, row[suffix + "DamageCutRate"])
            add(f"defenses.{key}", suffix + "DamageCutRate", value, source, reason=reason)
        for key, (label, left, right) in RESIST.items():
            local, paired = int(row[left]), int(row[right])
            source = number(resistance.get(label))
            same = local == paired
            add(f"defenses.{key}", left + "+" + right, local, source,
                state="verified" if same else "conflicting",
                reason=field_reason(source, local, focus=key == "focus") if same else "local_paired_resistance_disagrees")
            fields[f"defenses.{key}"]["paired_value"] = paired
        # ERDB maps the fractional poise field to integer display units.
        poise = round(Decimal(row["toughnessCorrectRate"]) * 1000)
        add("defenses.poise", "toughnessCorrectRate*1000", poise, number(resistance.get("Poise")))
    else:
        effect_ids = sorted({int(row[key]) for key in ("refId", "residentSpEffectId1", "residentSpEffectId2",
                                                       "residentSpEffectId3", "residentSpEffectId4") if int(row[key]) > 0})
        effect_fields = ("staminaRecoverChangeSpeed", "equipWeightChangeRate", "allItemWeightChangeRate",
                         "maxHpRate", "maxStaminaRate", "maxMpRate", "physicsAttackPowerRate",
                         "magicAttackPowerRate", "fireAttackPowerRate", "thunderAttackPowerRate", "darkAttackPowerRate")
        extra["effect_leads"] = [{"id": i, "values": {key: number(tables["SpEffectParam"][i].get(key))
                                for key in effect_fields}} for i in effect_ids if i in tables["SpEffectParam"]]
        fields["effect"] = observation(record["reported"].get("effect"), None, f"{table}/{identifier}/refId",
                                       state="provisional", reason="text_claim_and_raw_effect_links_require_semantic_review")
        fields["load_neutral"] = {"status": "unsupported", "value": None, "historical_value": None,
                                  "reason": "capacity_effect_not_verified_for_application", "locator": f"{table}/{identifier}"}
    if not validate_stats(stats, category):
        raise ValueError(f"Invalid proposed schema projection for {table}/{identifier}")
    return category, fields, stats, extra


def capabilities(category, fields, stats, extra, acquisition):
    # These are numerical readiness flags conditional on identity, acquisition and permission approval.
    flags = {"browsing"}
    if "weight" in stats:
        flags.add("equipment_weight")
        if category != "talisman":
            flags.add("equipment_load")
    if category in HAND and set(stats.get("requirements", {})) == set(ATTR_NAMES.values()):
        flags.add("attribute_compatibility")
        if set(stats.get("base_damage", {})) == set(CHANNELS) and set(stats.get("scaling_coefficients", {})) == set(ATTR_NAMES.values()) and "weight" in stats:
            flags.add("recommendation_ranking")
    elif category in ARMOR and set(stats.get("defenses", {})) >= set(CHANNELS) and "weight" in stats:
        flags.add("recommendation_ranking")
    provisional = ["upgrade_level_validation"] if category in HAND and extra["reinforcement"]["classification"] else []
    return {"numerical_ready": sorted(flags), "missing_or_restricted": sorted(FEATURES - flags),
            "acquisition_lead": bool(acquisition), "provisional_feature_leads": provisional, "approved_features": []}


def boss_key(value):
    return " ".join(re.sub(r"[^\w]+", " ", name_key(value)).split())


def boss_leads(records, data, tables, labels, known_boss_code):
    """Cross-reference explicit source IDs and locations; names alone are leads."""
    by_name, explicit, a_bosses = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in tables["NpcParam"].values():
        label = labels["NpcName.fmg"].get(row.get("nameId"))
        if label:
            by_name[boss_key(label)].append(row["id"])
    # Restrict to entries where the C# text gives a numeric NPC ID, literal location and optional area ID.
    pattern = r'new\(\s*(\d+)\s*,\s*"([^"]+)"[^)]*\)\s*\{([^{}]*)\}'
    for match in re.finditer(pattern, known_boss_code, re.S):
        identifier, name, body = match.groups()
        location = re.search(r'\bLocation\s*=\s*"([^"]+)"', body)
        area = re.search(r'\bGameAreaID\s*=\s*(\d+)', body)
        if location:
            explicit[boss_key(name), boss_key(location.group(1))].append({
                "npc_id": int(identifier), "game_area_id": int(area.group(1)) if area else None,
                "npc_exists": int(identifier) in tables["NpcParam"],
                "area_exists": bool(area and int(area.group(1)) in tables["GameAreaParam"])})
    for row in data["Abosses"]["bosses"]:
        a_bosses[boss_key(row["name"]), boss_key(row["location"])].append(row)
    for record in records:
        if record["group"] != "bosses":
            continue
        key = boss_key(record["name"])
        location = boss_key(record["reported"].get("location"))
        matches = a_bosses[key, location]
        references = explicit[key, location]
        record["boss_review"] = {
            "npc_name_leads": by_name[key], "explicit_placement_leads": references,
            "external_encounter_leads": [{"id": row["id"], "cycle": data["Abosses"]["meta"]["cycle"],
                                          "hp": row["hp"], "defense": row["defense"],
                                          "negation": row["negation"], "status": row["status"]}
                                         for row in matches],
            "fan_cycle": None, "phase": None, "variant": None, "ng_plus_verified": False,
            "status": "provisional" if matches or references else "missing", "local_encounter_verified": False,
            "required": ["same-version map/event placement", "phase", "variant", "game cycle", "runtime statistical semantics"]}


def threshold_review(tables, data, prior):
    """Compare all local NPC effect multipliers, floor and nearest integer hypotheses."""
    rate_fields = {"poison": ("poison", "registPoizonChangeRate", "PoisionResistRate"),
                   "rot": ("desease", "registDiseaseChangeRate", "DiseaseResistRate"),
                   "bleed": ("blood", "registBloodChangeRate", "BloodResistRate"),
                   "frost": ("freeze", "registFreezeChangeRate", "FreezeResistRate"),
                   "sleep": ("sleep", "registSleepChangeRate", "SleepResistRate"),
                   "madness": ("madness", "registMadnessChangeRate", "MadnessResistRate")}
    external = {row["id"]: row for row in data["Abosses"]["bosses"]}
    result = []
    for item in prior["boss_threshold_checks"]:
        npc_id, encounter = item["candidate_npc"], item["source_A_encounter"]
        npc = tables["NpcParam"][npc_id]
        effects = [tables["SpEffectParam"][int(value)] for key, value in npc.items() if key.startswith("spEffectID")
                   and int(value) > 0 and int(value) in tables["SpEffectParam"]
                   and tables["SpEffectParam"][int(value)].get("invocationConditionsStateChange1") != "2287"]
        ngp = tables["SpEffectParam"].get(int(npc["GameClearSpEffectID"]))
        checks = []
        for status, (field, rate, clear_rate) in rate_fields.items():
            reference = external[encounter]["status"][status]
            raw = int(npc["resist_" + field])
            if raw == 999:
                checks.append({"status": status, "immune_marker": True, "floor_agrees": reference is None,
                               "nearest_agrees": reference is None, "runtime_verified": False})
                continue
            start = Decimal(raw) * math.prod(Decimal(effect[rate]) for effect in effects)
            correction = tables["ResistCorrectParam"][int(npc["resistCorrectId_" + ("disease" if field == "desease" else field)])]
            offsets = [Decimal(0)] + [Decimal(correction["addPoint" + str(i)]) for i in range(1, 6)]
            floor = list(dict.fromkeys(math.floor(start + offset) for offset in offsets))
            nearest = list(dict.fromkeys(round(start + offset) for offset in offsets))
            ng_plus = None if ngp is None else [math.floor(start * Decimal(ngp[rate]) + offset) for offset in offsets]
            checks.append({"status": status, "floor": floor, "nearest": nearest, "external_new_game": reference,
                           "floor_agrees": floor == reference, "nearest_agrees": nearest == reference,
                           "ng_plus_floor_hypothesis": ng_plus, "clear_count_field": clear_rate,
                           "runtime_verified": False})
        result.append({"npc_id": npc_id, "encounter_lead": encounter, "checks": checks, "placement_verified": False})
    return result


def completeness(fields):
    counts = Counter(field["status"] for field in fields.values())
    return {"states": dict(counts), "verified_fraction": counts["verified"] / len(fields) if fields else 0}


def verify_review_manifest(path, expected):
    if sha(path) != expected.lower():
        raise ValueError("Proposed manifest digest mismatch")
    data = json.loads(path.read_bytes(), object_pairs_hook=unique_object)
    if (data["target"] != TASK3B_TARGET or not re.fullmatch(r"runemind_test_task5_[a-z0-9_]+", data["isolated_database"])
            or any(data[key] is not False for key in ("approved", "private_eligible", "public_eligible"))):
        raise ValueError("Expected unapproved Task 5C worksheet")
    seen = set()
    for record in data["records"]:
        identity = tuple(record["identity"])
        if (record["category"] not in HAND | ARMOR | {"talisman"}
                or len(identity) != 2 or identity[0] != namespace(record["category"]) or type(identity[1]) is not int
                or not 0 < identity[1] <= 2147483647 or identity in seen
                or record["private_eligible"] is not False or record["public_eligible"] is not False):
            raise ValueError("Duplicate identity or improperly approved record")
        seen.add(identity)
        if not validate_stats(record["verified_stats"], record["category"]):
            raise ValueError("Invalid proposed stats")
        if any(field["status"] not in STATES for field in record["fields"].values()):
            raise ValueError("Invalid evidence status")
        projected = {}
        for key, field in record["fields"].items():
            if field["status"] != "verified":
                continue
            parent, separator, child = key.partition(".")
            if separator:
                projected.setdefault(parent, {})[child] = field["value"]
            else:
                projected[parent] = field["value"]
        if projected != record["verified_stats"]:
            raise ValueError("Proposed stats differ from verified evidence")
    if data.get("version") == "task5c-minimum-viable-v1":
        bosses = data.get("boss_candidates", [])
        if len(seen) != 14 or len(bosses) != 2 or any(
                boss["private_eligible"] is not False or boss["public_eligible"] is not False for boss in bosses):
            raise ValueError("Minimum viable worksheet requires 14 equipment and two blocked encounters")
    return {"status": "validated_unapproved", "records": len(seen), "records_written": 0, "eligible": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corrected", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("raw", type=Path)
    parser.add_argument("params", type=Path)
    parser.add_argument("task2c", type=Path)
    parser.add_argument("prior_boss", type=Path)
    parser.add_argument("pilot", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--target-database", required=True)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Private research output must remain outside the repository")
    current, previous = (json.loads(path.read_bytes()) for path in (args.corrected, args.previous))
    hashes = {path.name: sha(path) for path in sorted(args.params.glob("*.param.xml"))}
    if hashes != previous["xml_sha256"] or hashes != current["xml_sha256"] or len(hashes) != 194:
        raise ValueError("Local parameter XML differs from the verified Task 5 evidence")
    if current["regulation_sha256"] != previous["regulation_sha256"]:
        raise ValueError("Unexpected regulation")
    data = load_inputs(args.raw, current["sources"])
    ledger = json.loads((args.task2c / "manifests/sources.json").read_bytes())
    mapping_sources = {}
    for entry in ledger:
        for f in entry["files"]:
            loc = args.task2c / "raw" / entry["source"] / f["path"]
            if entry["source"] in {"A", "B", "C", "D"}:
                if sha(loc) != f["sha256"] or loc.stat().st_size != f["bytes"]:
                    raise ValueError("Pinned mapping source differs")
                mapping_sources[entry["source"] + "/" + f["path"]] = f["sha256"]
    table_names = ("EquipParamWeapon", "EquipParamProtector", "EquipParamAccessory", "ReinforceParamWeapon",
                   "EquipMtrlSetParam", "EquipParamGoods", "SpEffectParam", "NpcParam", "GameAreaParam", "ResistCorrectParam", "CalcCorrectGraph")
    tables = {name: read_table(args.params, name) for name in table_names}
    labels = {key.replace("\\", "/").rsplit("/", 1)[-1]: value for key, value in data["labels"].items()}
    records = current["records"]
    boss_leads(records, data, tables, labels, (args.task2c / "raw/D/KnownBosses.cs").read_text(encoding="utf-8-sig"))
    prior_boss = json.loads(args.prior_boss.read_bytes())
    for table, digest in prior_boss["table_hashes"].items():
        if hashes[table + ".param.xml"] != digest:
            raise ValueError("Previous boss evidence table differs")
    thresholds = threshold_review(tables, data, prior_boss)
    old_by_id = {(row["group"], row["source_id"]): row for row in previous["records"]}
    category_counts, conflict_counts, feature_counts = defaultdict(Counter), Counter(), Counter()
    field_counts = defaultdict(Counter)
    provisional_features = Counter()
    prepared, identities = [], set()
    if len(old_by_id) != len(previous["records"]):
        raise ValueError("Duplicate source IDs in prior snapshot")
    for record in records:
        group = record["group"]
        old = old_by_id[group, record["source_id"]]
        old_conflicts = {key for key, value in old["fields"].items() if value["state"] == "conflict"}
        category_counts[group]["source_rows"] += 1
        if old_conflicts:
            category_counts[group]["original_conflict_records"] += 1
        if record["state"] != "matched" or group == "classes":
            if old_conflicts:
                conflict_counts["identity_quarantined_fields"] += len(old_conflicts)
                conflict_counts["identity_quarantined_records"] += 1
            if group == "bosses":
                boss = record["boss_review"]
                record["field_assessments"] = {
                    "identity": {"status": boss["status"], "value": None},
                    "placement": {"status": "provisional" if boss["explicit_placement_leads"] else "missing", "value": None},
                    "phase": {"status": "missing", "value": None}, "variant": {"status": "missing", "value": None},
                    "cycle": {"status": "provisional" if boss["external_encounter_leads"] else "missing", "value": None},
                    "health": {"status": "provisional" if boss["external_encounter_leads"] else "missing", "value": None},
                    "damage_negation": {"status": "provisional" if boss["external_encounter_leads"] else "missing", "value": None},
                    "status_response": {"status": "provisional" if boss["external_encounter_leads"] else "missing", "value": None},
                    "ng_plus": {"status": "missing", "value": None}}
            elif group == "classes" and record["state"] == "matched":
                record["field_assessments"] = {key: {"status": "verified" if value["state"] == "agree" else "conflicting",
                                                     "value": value["local"]} for key, value in record["fields"].items()}
            else:
                record["field_assessments"] = {"identity": {"status": "unsupported", "value": None,
                                                            "reason": record["state"]}}
            record["completeness"] = completeness(record["field_assessments"])
            field_counts[group].update(record["completeness"]["states"])
            continue
        category, fields, stats, extra = source_fields(record, tables, labels["GoodsName.fmg"], data["Aweapons"])
        identity = [namespace(category), record["parameter_id"]]
        if tuple(identity) in identities:
            record["field_assessments"] = {"identity": {"status": "unsupported", "value": None, "reason": "duplicate_parameter_identity"}}
            record["completeness"] = completeness(record["field_assessments"])
            category_counts[group]["duplicate_parameter_identity"] += 1
            if old_conflicts:
                conflict_counts["identity_quarantined_fields"] += len(old_conflicts)
                conflict_counts["identity_quarantined_records"] += 1
            continue
        identities.add(tuple(identity))
        feature = capabilities(category, fields, stats, extra, record.get("acquisition_leads"))
        mapping = {"weight": "weight", "guard.Boost": "guard.boost"}
        mapping.update({"requirements." + SHORT_ATTR[k]: "requirements." + ATTR_NAMES[k] for k in STATS})
        mapping.update({"attack." + v: "base_damage." + k for k, v in DAMAGE.items()})
        mapping.update({"guard." + v: "guard." + k for k, v in DAMAGE.items()})
        mapping.update({"defense." + v[0]: "defenses." + k for k, v in DEFENSE.items()})
        mapping.update({"resistance." + v[0]: "defenses." + k for k, v in RESIST.items()})
        resolution = {}
        for key in old_conflicts:
            field = fields.get(mapping.get(key, ""), {})
            supported = field.get("status") == "verified"
            resolution[key] = {"outcome": "preferred_target_value" if supported else "unresolved",
                               "reason": field.get("reason", "mapping_not_verified")}
            conflict_counts["preferred_target_fields" if supported else "unresolved_fields"] += 1
        if old_conflicts:
            conflict_counts["fully_adjudicated_records" if all(v["outcome"] == "preferred_target_value" for v in resolution.values())
                            else "unresolved_records"] += 1
        for field in fields.values():
            field_counts[category][field["status"]] += 1
        feature_counts.update(feature["numerical_ready"])
        provisional_features.update(feature["provisional_feature_leads"])
        category_counts[group]["prepared"] += 1
        category_counts[group]["with_acquisition_lead"] += bool(record.get("acquisition_leads"))
        record["field_assessments"] = fields
        record["completeness"] = completeness(fields)
        record["conflict_resolution"] = resolution
        prepared.append({"identity": identity, "name": record["name"], "category": category,
                         "fan_source_id": record["source_id"], "source_sha256": record["source_sha256"],
                         "identity_status": "provisional", "scope_status": record["scope"],
                         "fields": fields, "verified_stats": stats, "supplement": extra,
                         "completeness": record["completeness"],
                         "missing_field_declarations": sorted(key for key, value in fields.items() if value["status"] != "verified"),
                         "capabilities": feature, "acquisition_leads": record.get("acquisition_leads", []),
                         "private_eligible": False, "public_eligible": False,
                         "remaining": ["same-version localized identity and obtainability", "private use permission",
                                       "public redistribution permission"]})
    pilot = json.loads(args.pilot.read_bytes())
    pilot_keys = {(r["category"], r["id"]) for r in pilot["candidates"] if r["category"] != "boss"}
    pilot_rows = [row for row in prepared if (row["category"], row["identity"][1]) in pilot_keys]
    capacity_row = tables["CalcCorrectGraph"][220]
    capacity_lead = {"status": "provisional", "locator": "CalcCorrectGraph/220",
                     "knots": [{key: capacity_row[key + str(i)] for key in ("stageMaxVal", "stageMaxGrowVal", "adjPt_maxGrowVal")}
                               for i in range(5)], "reason": "unmodified runtime curve and rounded display need confirmation"}
    manifest = {"version": "task5c-proposed-v1", "target": TASK3B_TARGET, "baseline": "1.17",
                "approved": False, "private_eligible": False, "public_eligible": False,
                "isolated_database": args.target_database, "capacity_curve_lead": capacity_lead,
                "regulation_sha256": current["regulation_sha256"], "xml_sha256": hashes,
                "source_pins": current["sources"], "mapping_source_hashes": mapping_sources,
                "normalized_sha256": sha(args.corrected), "previous_sha256": sha(args.previous),
                "records": prepared, "minimum_viable_pilot_identities": [r["identity"] for r in pilot_rows],
                "boss_pilot_review": thresholds, "restrictions": ["no real import", "no public release", "no boss ranking",
                    "no upgrade damage calculation", "equipment load requires verified character capacity and talisman semantics"]}
    args.output.mkdir(parents=True, exist_ok=True)
    output = args.output / "proposed-import.private.json"
    emit(output, manifest)
    emit(args.output / "catalog-review.private.json", {"version": "task5c-v1", "records": records, "threshold_review": thresholds})
    pilot_output = args.output / "minimum-viable.private.json"
    emit(pilot_output, {**manifest, "version": "task5c-minimum-viable-v1", "records": pilot_rows,
                        "boss_candidates": [{"name": r["name"], "id": r["id"], "phase_verified": False,
                                            "private_eligible": False, "public_eligible": False}
                                           for r in pilot["candidates"] if r["category"] == "boss"]})
    completeness_by_category = {group: {"states": counts, "verified_fraction": counts["verified"] / sum(counts.values())}
                    for group, counts in field_counts.items()}
    result = {"original_matches": sum(r["state"] == "matched" for r in previous["records"]),
              "corrected_matches": sum(r["state"] == "matched" for r in records),
              "original_conflict_records": sum(c["original_conflict_records"] for c in category_counts.values()),
              "original_conflict_fields": sum(v for k, v in conflict_counts.items() if k in {
                  "preferred_target_fields", "unresolved_fields", "identity_quarantined_fields"}),
              "conflict_resolution": conflict_counts, "category_counts": category_counts, "completeness": completeness_by_category,
              "feature_numerical_readiness": feature_counts, "feature_provisional_leads": provisional_features, "feature_approved": dict.fromkeys(sorted(FEATURES), 0),
              "proposed_equipment": len(prepared), "pilot_equipment_leads": len(pilot_rows),
              "boss_input": 106, "boss_external_exact": sum(len(r.get("boss_review", {}).get("external_encounter_leads", [])) == 1 for r in records),
              "boss_explicit_placement_leads": sum(bool(r.get("boss_review", {}).get("explicit_placement_leads")) for r in records),
              "boss_verified": 0, "talisman_effect_links": sum(bool(r["supplement"].get("effect_leads")) for r in prepared if r["category"] == "talisman"),
              "threshold_floor_agreements": sum(c["floor_agrees"] for r in thresholds for c in r["checks"]),
              "threshold_nearest_agreements": sum(c["nearest_agrees"] for r in thresholds for c in r["checks"]),
              "manifest_sha256": sha(output), "minimum_viable_sha256": sha(pilot_output),
              "dry_run": verify_review_manifest(output, sha(output)),
              "minimum_viable_dry_run": verify_review_manifest(pilot_output, sha(pilot_output))}
    emit(args.output / "reconciliation-summary.json", result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"category_counts", "completeness"}}, sort_keys=True))


if __name__ == "__main__":
    main()
