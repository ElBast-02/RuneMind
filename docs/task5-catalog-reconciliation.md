# Task 5 catalog reconciliation

Scope: private research and isolated synthetic PostgreSQL rehearsal. Issues #31, #34, #46, #48, #42.

The Task 5A archive pins six historical Fan API JSON files and three comparison exports. The offline tool accepts the source manifest, cache, existing PARAM XML directory and private output directory. It hashes all input bytes before parsing, verifies the supplied original regulation SHA-256, and records XML digests. Keep the original source files, XML and all normalized field values outside the repository. The checksum links a candidate review to exact input bytes; it does not establish legal reuse permission or prove the XML was extracted correctly.

## Evidence model

A name is normalized with Unicode NFKC, casefold, apostrophe normalization and whitespace reduction. Duplicate payloads within one source category retain a pointer to the first record. Names can refer to several parameter rows, so category and weight are used as disambiguation leads, and remaining ambiguity stays unresolved. Local armament, protector and accessory IDs use separate namespaces; boss encounters require location and phase evidence. Starting-class comparisons use the original ten release-class IDs and eight attributes. The normalized JSON includes numeric projections and original reported fields, so a missing or unparseable value remains null. A zero is a known observation.

Field states are agree, conflict, local_observed, unknown and possible_truncation. The last identifies integer armor values consistent with truncation of a local defense rate. This is a hypothesis requiring runtime confirmation. Parameter IDs, raw coefficients, reinforcement path candidates, shop and lot references are retained as evidence leads. Shop and item-lot references do not prove exact map placement, vendor conditions or obtainability. The 1.17 armament comparison uses normalized label, weapon category and reinforcement path, and compares explicitly present damage and scaling fields to 1.17.3. Sparse external fields stay unknown. The earlier same-version parameter and material-path investigations remain relevant. Images and descriptions are excluded from the normalized projection.

The Fan API snapshot is dated 2022-05-30 (pinned commit 1d2626ceda5eb8c08997e345e303344a64edc106); historical pre-DLC coverage is evidence of the source's age. Current localization, availability, base-game scope and encounter identity each require verification. The 1.17 release includes additional content and balance changes. 1.17.1 and 1.17.2 subsequently document maintenance fixes. Field agreement with the local 1.17.3 regulation is therefore assessed individually.

- [Publisher 1.17 release notes](https://en.bandainamcoent.eu/elden-ring/news/elden-ring-patch-notes-version-117)
- [Official 1.17.1 release notes](https://www.eldenring.jp/newsdetail/news_detail_260908_1.html)
- [Publisher App 1.17.2 / Regulation 1.17.3 release notes](https://en.bandainamcoent.eu/elden-ring/news/elden-ring-patch-notes-version-1172)
- [Fan API source](https://github.com/deliton/eldenring-api)
- [Calculator comparison source](https://github.com/kideuler/Elden-Ring-Calculator)
- [Localization comparison source](https://github.com/elden-ring-playground/elden-ring-data)
- [Applicable Steam publisher terms](https://store.steampowered.com/eula/1245620_eula_0)

GitHub reports no recognized repository license for the three source repositories above. Software source availability and numerical agreement do not convey a game-content redistribution grant. Separate permission review is needed for private academic application import and public release. The publisher terms reserve game content rights and restrict use; review applicable rights or explicit permission before population. Preserve raw evidence privately.

## Import rehearsal

The existing fictional pilot transaction is reused for a distinct loopback PostgreSQL Task 5 target. The guard validates the exact database name, live current_database(), schema revision and fictional identity before writes. The existing importer validates the complete snapshot first, writes catalog sources and items atomically, and rejects inconsistent source/hash or item identities. The test exercises replay equality and an injected foreign-key failure after writes, confirming rollback. No new schema is required for this rehearsal. The empty review target remains available for later approved work, and the separate rehearsal uses fictional fixtures only.

The recommended future workflow is to approve a complete real-candidate worksheet, bind the exact digest and isolated target, design an explicitly approved real-import entry point with equivalent transaction gates, run a rollback rehearsal and compare integrity before accepting the populated catalog. Task 5 intentionally retains the fictional-only import restriction. The recommendation engine already consumes the validated catalog schema, preserves unknown statistics and is regression-tested with fictional records.
