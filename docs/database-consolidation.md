# Schema upgrade review

The recorded canonical revision was `0005_accounts_activity`. A restored copy reached `0009_login_sessions`. The rehearsal compared pre-existing rows and ownership. No canonical upgrade is claimed here.

1. Obtain approval and stop writers. Confirm the target and revision.
2. Verify a fresh protected backup by restoring it separately. Compare every existing column and row and check active selection ownership.
3. Apply the approved schema revision, repeat the comparison and verify constraints and clean startup before reopening.
4. If verification fails, keep writers stopped. Preserve evidence and obtain separate recovery approval before restoring or rolling back.

Regenerate the [physical diagrams](database-er.md) after live verification. Keep administrator provisioning, catalog import and public release separate.
