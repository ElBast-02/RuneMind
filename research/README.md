# Task 2 | Base-game pilot research

Research date 17 December 2026. Proposed target Steam, base game, application and regulation 1.17. This is a reproducible historical target. Confirm it against the owner's chosen game build before approving data. Keep DLC, cut content and ambiguous entries outside the pilot.

## Source register

| Candidate | Evidence and intended use | Decision |
|---|---|---|
| [Bandai Namco 1.17](https://en.bandainamcoent.eu/elden-ring/news/elden-ring-patch-notes-version-117) | Publisher names Steam, App 1.17 and Regulation 1.17. The release also supports Tarnished Pack content. | Version evidence only. A record's presence in this version cannot establish base-game eligibility. |
| [ERDB](https://github.com/EldenRingDatabase/erdb) | JSON parser and schema reference. | Investigate field names and IDs. No dataset permission or exact export established. |
| [Fan API](https://github.com/deliton/eldenring-api/blob/main/README.md) | Bundled community JSON and scraping described upstream. | Discovery only. Numeric namespace mapping, field provenance, target patch and reuse scope unverified. |
| [Weapon calculator](https://github.com/ThomasJClark/elden-ring-weapon-calculator/blob/master/README.md) | Upstream describes regulation data extraction. | Possible comparator. Require a pinned export and separate review of data permissions. |
| [Alternative calculator](https://mandude.github.io/elden-ring-weapon-calculator/) | Reviewed page advertises 1.16.1. | Excluded from 1.17 evidence unless the exact record is independently verified. |
| [Kaggle candidate](https://www.kaggle.com/datasets/l3llff/elden-ring-weapons) | Direct retrieval unsuccessful. | Unverified. No claims about its contents or license. |

Repository code licensing does not establish the permitted uses of each underlying dataset. Record explicit evidence for local academic use and separately for redistribution. Do not include third-party screenshots, artwork or source descriptions in the manifest. Prefer a reusable contribution with clear terms, or document independently observed facts with an appropriate rights assessment. Keep restricted evidence in private storage.

## Pilot procedure

Task 2C adds `python -m research.reconcile` for private, offline comparison.
It checks the source ledger, upstream weapon lineage, local regulation digest,
and Binder metadata. It uses the stable local ID and localization namespace,
then checks a comparison candidate's contextual identity using name, type,
reinforcement path and requirements. It keeps unknown scope and absent
properties explicit. Output belongs outside the checkout. The candidate
review manifest is for evidence review and contains no authorization.

The worksheet contains proposed labels only. Four weapons, two shields, two catalysts, four armor pieces and two talismans make 14 equippable candidates. The two remaining records are boss references. Confirm spellings, game IDs and edition separately. Never use position in the list as the game ID.

Copy research/pilot.json to an ignored private review folder before editing. Leave the tracked worksheet as the regression fixture. Run from the repository root using CMD.

~~~cmd
python -m backend.pilot_review research/pilot.json
~~~

Exit 2 with the blocked count is expected for the blank template. The report lists gaps per candidate and hashes the exact input bytes. A zero exit only signals complete structural evidence fields. Independent review, manifest creation and approval are still required. The worksheet cannot be passed to the import command.

Use `--sha256 <reviewed-digest>` to detect changed worksheet bytes. A digest
mismatch or malformed input exits 1. Record all five armament requirements,
including a verified zero where applicable. Partial requirements are flagged.

Steam App 1.17 / Regulation 1.17 is a historical comparison target. The publisher's
[October update](https://en.bandainamcoent.eu/elden-ring/news/elden-ring-patch-notes-version-1172)
reports App 1.17.2 / Regulation 1.17.3. Confirm the actual installed title-screen
versions before recording fresh measurements. Never transfer a value from one
regulation to the other without independent evidence.

For each row fill id, scope (base_game), platform (Steam), app, regulation, identity_url, patch_url, permission_url and permission_reference. Set rights_review to documented only when the permission record is available. Record source author, original key, revision, retrieval date, scope evidence, permitted use, attribution and conflicts alongside the private copy. For each stats key add an entry in fields with url, locator, units, regulation, observed and status. Use verified only for independently checked values. A nested requirements map must match the evidence exactly. Keep raw values and conversions in the source notes.

| Category | Minimum review facts | Further checks before recommendations |
|---|---|---|
| Hand equipment | Weight and requirements | Affinity, reinforcement, upgrade maximum, scaling, damage type |
| Armor | Weight and defenses | Exact slot, units and resistance definitions |
| Talisman | Weight and effect | Capacity modifiers and supported interactions |
| Boss | Damage negation and status response | Phase, damage type, PvE scope and independent comparison |

Never infer zero from missing values. Unknown, conflicting and inapplicable fields require separate notes. The checker validates structure and equality only. A person must inspect the cited pages. Do not claim the SHA-256 proves truth or licensing.

## Historical inspection

### Offline normalized parameter checks

`python -m backend.parameter_review <private-input.json> --app <observed-app>
--regulation <observed-regulation> --sha256 <reviewed-digest>` validates a
private normalized projection. Use one line in CMD. Use the review test's
synthetic example for the input shape. The projection needs explicit
reinforcement path and level mappings. Raw IDs are insufficient evidence for
the progression rule. Declare a non-upgradeable item with an explicit null
path only after review.

The output contains aggregate counts and validation categories. Exit 1 means
the input, provenance, digest or patch check failed. Exit 2 means validation
found row issues. Exit 0 indicates the implemented checks passed. Independent
source and reuse approval is required in every case.

The sanitized inventory reports 1,114 rows under one historical source and zero canonical items at the Task 1B snapshot. No row-level historical dataset was provided. Run quarantine-review.sql with psql -X -v ON_ERROR_STOP=1 only against the independently confirmed historical database. Group totals with null category show cross-category namespace counts. If records exceed distinct IDs, investigate before mapping. Empty statistics and source state do not establish DLC status. No writes, replacements or retirement are part of Task 2.

## Manual research lab

Choose Longsword, Knight Helm and Margit. For each, trace the ID, version, scope and one relevant field to an exact location. Record conflicting values and attribution. Run the checker on the private copy. Explain why a successful HTTP response is insufficient. Name the missing evidence before each record can be accepted. Confirm public Equipment remains off. No catalog publication is authorized.
# Task 3A fictional PostgreSQL pilot

Use `python -m backend.task3a_import tests/fixtures/task3a-pilot.json --sha256 <reviewed-digest> --dry-run`
to verify the manifest offline. For an import, replace `--dry-run` with
`--database <existing-runemind_test_task3a_database>`. The target must be loopback PostgreSQL
at revision `0010_character_attributes`. Use a dedicated disposable database.

The fixture contains 14 fictional equipment records and two fictional boss encounters.
The importer checks the database name on the same connection as the write and reuses the
catalog transaction and constraints. Reapplying the same manifest preserves row IDs and
values. The reported write count counts processed records, including matching records on a replay.

## Task 3B evidence and staging

The version 2 candidate worksheet targets Steam application 1.17.2, regulation 1.17.3
and binder 11730034. Run `python -m backend.pilot_review <private-worksheet> --sha256 <reviewed-digest>`
for a checksum-pinned offline review. Each candidate must establish identity, base-game scope,
acquisition or encounter evidence, category-specific minimum statistics and reuse evidence.
Provisional observations remain pending. The worksheet report always requires independent approval.

The Task 3B importer accepts fictional fixtures only. It reuses the catalog transaction,
validates an existing `runemind_test_task3b_*` target and revision 0010, and rejects Task 3A
and canonical databases. Run `python -m backend.task3b_import tests/fixtures/task3b-pilot.json --sha256 <reviewed-digest> --dry-run`.
An isolated synthetic catalog can be populated with `--database <existing-task3b-target>` in place
of `--dry-run`. The existing local launcher can serve that pinned fictional catalog.
Real population requires separate review of eligibility, the exact manifest and its isolated target.
