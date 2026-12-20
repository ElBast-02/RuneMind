"""Reconcile archived summary labels against the pilot without approving any record."""
import hashlib
import json
from pathlib import Path
import sys

from backend.import_equipment import unique_object
from backend.pilot_review import TASK3B_TARGET


def audit(raw):
    summary = json.loads(raw, object_pairs_hook=unique_object)
    template = json.loads(Path(__file__).with_name("task5i-worksheet.json").read_bytes())
    expected = {(r["category"], r["name"]) for r in template["candidates"]}
    pending = []
    for r in summary["records"]:
        name = r["name"]
        for _ in range(2):
            if (r["category"], name) in expected:
                break
            try:
                name = name.encode("cp1252").decode("utf-8")
            except UnicodeError:
                break
        key = (r["category"], name)
        if key not in expected:
            raise ValueError("Unexpected or duplicate pilot label")
        expected.remove(key)
        pending.append(dict(name=name, category=r["category"], label_repaired=name != r["name"],
                            gaps=r["historical_worksheet_gaps"], private_eligible_in_summary=r["private_eligible"]))
    if expected:
        raise ValueError("Incomplete pilot summary")
    return dict(schema=1, target=TASK3B_TARGET, prior_review_sha256=hashlib.sha256(raw).hexdigest(),
                source="Task 5C summary only", import_authorized=False, items=[], pending=pending)


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1]).read_bytes()), indent=2))
