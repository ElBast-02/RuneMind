"""Prepare a private review artifact. Never import, grant permissions or publish."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.import_equipment import read_catalog, unique_object
from backend.pilot_review import TASK3B_TARGET, review


def prepare(raw, digest, *, target_database=None):
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Worksheet SHA-256 mismatch")
    sheet = json.loads(raw, object_pairs_hook=unique_object)
    if not isinstance(sheet, dict) or sheet.get("schema") != 2:
        raise ValueError("A schema 2 worksheet is required")
    template = json.loads(Path(__file__).with_name("task5i-worksheet.json").read_bytes())
    expected = {(row["category"], row["name"]) for row in template["candidates"]}
    candidates = sheet.get("candidates")
    if not isinstance(candidates, list) or any(not isinstance(row, dict) or
            not isinstance(row.get("category"), str) or not isinstance(row.get("name"), str) for row in candidates):
        raise ValueError("Expected a candidate list with category and name")
    actual = {(row["category"], row["name"]) for row in candidates}
    if actual != expected or len(candidates) != len(expected):
        raise ValueError("Expected the exact 16 pilot labels and categories")
    report = review(sheet)
    report.update(worksheet_sha256=digest, target=TASK3B_TARGET, import_authorized=False,
                  intended_scope="private_academic_review", public_redistribution_authorized=False,
                  target_database=target_database)
    if report["blocked"]:
        return report, None
    if not target_database or not re.fullmatch(r"runemind_test_task5(?:j)?_[a-z0-9_]+", target_database):
        raise ValueError("Supply an exact isolated Task 5 review database")
    source = sheet.get("source")
    if not isinstance(source, dict) or source.get("patch") != TASK3B_TARGET["regulation"]:
        raise ValueError("Missing source or incorrect regulation")
    if set(source) != {"revision", "url", "license", "license_url", "patch", "scope", "permission_reference"}:
        raise ValueError("Use a single reviewed source without unverified metadata or capacity curves")
    items = []
    for row in sheet["candidates"]:
        if (row["permission_url"] != source["license_url"]
                or row["permission_reference"] != source["permission_reference"]):
            raise ValueError("Source permission must cover each record")
        fields = row["fields"]
        item = {k: row[k] for k in ("id", "category", "scope", "name", "stats")}
        item["evidence"] = fields["encounter" if row["category"] == "boss" else "acquisition"]["url"]
        item["stat_evidence"] = source["url"]
        if "reinforcement" in row:
            item["reinforcement"] = row["reinforcement"]
        items.append(item)
    manifest = {"schema": 1, "source": source | {"worksheet_sha256": digest, "target": TASK3B_TARGET},
                "items": items}
    draft = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    checksum = hashlib.sha256(draft).hexdigest()
    with TemporaryDirectory() as folder:
        path = Path(folder) / "candidate.json"
        path.write_bytes(draft)
        read_catalog(path, checksum, source["permission_reference"])
    # The review envelope cannot itself be passed to the production importer.
    # An independent approval must review the exact inner draft, scope and target.
    envelope = {"schema": "task5i-review-v1", "import_authorized": False,
                "public_redistribution_authorized": False, "target_database": target_database,
                "draft_sha256": checksum, "draft_catalog": manifest}
    payload = (json.dumps(envelope, sort_keys=True, indent=2) + "\n").encode()
    report["manifest_sha256"] = hashlib.sha256(payload).hexdigest()
    report["draft_sha256"] = checksum
    return report, payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worksheet", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--database", help="Exact isolated Task 5 review target")
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Choose a fresh output filename")
        if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
            raise ValueError("Review output must stay outside the repository")
        report, payload = prepare(args.worksheet.read_bytes(), args.sha256, target_database=args.database)
        if payload:
            with args.output.open("xb") as file:
                file.write(payload)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Cannot prepare catalog. {exc}\n")
    print(json.dumps(report, indent=2))
    return 0 if payload else 2


if __name__ == "__main__":
    raise SystemExit(main())
