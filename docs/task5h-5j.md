# RuneMind · Tasks 5H–5J

This update targets the supplied Task 5G source at cd90622. No migrations or new runtime dependencies are needed.

## Encounter comparisons

In the existing administrator preview, open Build Analysis, compare a boss and use **Compare in simulator** on a hand weapon. Changing the encounter refreshes the shortlist and clears a stale choice. Without JavaScript use **Refresh alternatives**. Choose **Compare all** or one item and run the simulation. Slot changes start a fresh scenario.

The existing suitability score first filters and orders compatible gear for this boss and slot. Up to three options advance. Within that shortlist, a second ordering uses successful trial count, then median DPS, then the original order. The current weapon remains a baseline. Simulating one option means rank 1 only within that selection. Complete input means all five base damage channels explicitly present, required mitigations available for nonzero channels and any enabled status either immune or fully specified. Incomplete results can still illustrate recorded channels. They do not enter the performance ranking. Missing damage channels are never assumed to be verified zeros. The original fictional pilot intentionally contains partial records.

The same timing, stamina, trial seeds and target apply to both sides. All alternatives share their own scaling and upgrade adjustments. No saved build is changed. The change in percent is 100 × (alternative median − current median) / current median. A zero denominator gives no percentage. A lower defeat time is better. This comparison appears only when every trial finishes for both items. Partial estimates carry a warning. These are controlled hypothetical outcomes. They do not establish real combat performance or probability of victory.

The precision tests verify a 166 HP defeat after five hits of 33.2, a near miss and ten increments of 0.1. The 120 new cases span five channels, four mitigation levels, three strength values and two attack intervals. Closed-form checks cover candidate order, damage, DPS and timing under guaranteed hits. Sixty cases require abstention. This matrix complements the 17 existing recommendation scenarios. It does not measure independent player preference or generalization.

## Catalog preparation

The submitted historical pilot summary provides the names of 16 candidates. The private verified observations and permissions are absent. The archived label for Astrologer’s Staff was decoded twice from a Windows-1252 misreading of UTF-8 and matched against the exact pilot roster. This establishes a label match only.

The source worksheet in research/task5i-worksheet.json is a blank private research template. Copy it outside version control before filling it. Preserve the Steam 1.17.2 / Regulation 1.17.3 target and binder. Use the field requirements in backend/pilot_review.py. Each field requires observed value, HTTPS URL, locator, units, regulation and verified status. Include scope and identity observations and the actual permission reference. The top-level source needs revision, url, license, license_url, patch, scope and permission_reference. The compiler expects one common permission covering the batch. Mixed permissions or a capacity curve require a separate review.

Run the following from the repository root with paths to the archived summary and private worksheet. Supply an independently recorded SHA-256 for the exact worksheet. The second command exits 2 on evidence gaps and leaves the output absent. It will not overwrite files.

    python -m research.task5i_audit "PATH_TO_PILOT_STATUS_JSON"
    python -m research.task5i_manifest "PRIVATE_WORKSHEET" --sha256 DIGEST --output "NEW_PRIVATE_MANIFEST"

An evidence-complete worksheet produces a proposed manifest and digest for independent review. Structural checks cannot authenticate sources or establish rights. No auto-import occurs. Before isolated population, review source provenance, authorization scope, exact manifest digest and the intended isolated database. Public distribution requires a separate decision. Never substitute the historical hold report for an import manifest.

Sources checked for compatibility

- [Publisher patch notes](https://en.bandainamcoent.eu/elden-ring/news/elden-ring-patch-notes-version-1172)
- [ERDB extraction project](https://github.com/EldenRingDatabase/erdb/blob/master/README.md)
- [Calculator comparison data](https://github.com/kideuler/Elden-Ring-Calculator/blob/main/README.md) documents a 1.17 snapshot. It does not establish equivalence to the target.
- [Weapon data workbench](https://eldenringcalculator.com/weapon-data-workbench/) distinguishes the pinned export from a verified 1.17.3 dataset.

## Visual review

The dashboard uses decorative build art. Equipment cards show the saved primary hand, a data-backed strength and a limitation when preview access is enabled. Analysis includes suitability meters and paired cards. Combat results include side-by-side comparisons, labeled chart lines and an accessible table. Review the supplied desktop and mobile screenshots against the original Crimson references. The five tested widths are 360, 768, 1080, 1366 and 1920 pixels. The browser checks measure page overflow and exercise interactions. Final visual approval remains with the owner.
