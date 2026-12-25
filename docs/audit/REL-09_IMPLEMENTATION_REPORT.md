# REL-09 implementation report

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


**Phase 1B.1 · 22 December 2026 · Medium · RESOLVED for the authorized database backup and restore scope**

**Original finding** — Backup and maintenance scripts disagree with production service names.

The [remediation plan](REMEDIATION_PLAN.md) requires independent restoration from both backup paths and correct service selection. This report records the backup outcome separately so the protected planning document remains byte-identical. The BuildKit pruning lookup in `scripts/prune_disk.sh:21–25` is unchanged by explicit scope exclusion. This report makes no claim that pruning or any other finding was fixed.

## 1. Baseline and investigation

- Authorized checkout `/home/swordrookie/projects/api_sandbox_links/api-sandbox-links-dnsexit-work`
- Branch `remediation/audit-hardening`
- Starting commit and final HEAD `e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5`
- Initial status contained only the two untracked files listed in section 6. No branch, commit, stage or push operation was performed.
- History from `git log -- scripts/backup_db.sh` showed introduction in `8447d69` and a subsequent change in `536eea0`. No dedicated restore utility or backup tests were found. The old runbook at line 173 selected the development port. The key rotation wrapper calls the backup entry point at line 29 and was left unchanged.

In the original script, lines 17–18 passed the entire connection URI as an argument to the host dump tool. Without it, lines 19–24 searched the daemon for a literal container named postgres, allocated a TTY and guessed role and database defaults. This could miss the deployment or select an unrelated namesake. Neither path established service identity. Both wrote directly to the same second-resolution SQL gzip filename. Pipeline failure could leave a partial file or replace an earlier archive. Lines 27–32 only tested compression. There was no source manifest, independent restore or ownership check. Retention failures were ignored.

| Environment | Compose service | Container name in repository | Host port | Data mount source |
|---|---|---|---|---|
| dev | postgres | sandbox-platform-db | 5434 | postgres_data |
| prod | postgres | sandbox-platform-db | 5432 | postgres_data |
| qa | qa_postgres | api-sandbox-qa-postgres | 5433 | qa_postgres_data |

The production file interpolates the database and role. Development and QA declare their own settings. Each mounts PostgreSQL data at `/var/lib/postgresql/data`. Backups are written outside that mount by the invoking host.

## 2. Files and execution paths

| Path | Change |
|---|---|
| scripts/backup_db.sh | Modified existing executable entry point |
| scripts/postgres_backup.py | Added shared selection, dump, verification, publication, retention and restore logic |
| scripts/restore_db.sh | Added executable fresh-database recovery entry point |
| scripts/test_backup_db.py | Added offline failure checks and opt-in disposable integration tests |
| docs/RUNBOOK.md | Replaced the database example with the operational contract |
| docs/audit/REL-09_IMPLEMENTATION_REPORT.md | Added this evidence record |

**Direct URL.** An explicit single-host PostgreSQL URI determines host, port, user and database. The helper rejects conflicting project selection, empty or ambiguous input and unsupported routing parameters. It clears inherited PG settings, passes credentials through the client environment and checks the dump tool major against the actual server. The environment label is descriptive. An operator must verify the intended URL before scheduling.

**Compose.** With DATABASE_URL unset, require BACKUP_ENV and BACKUP_PROJECT. Resolve the selected repository file using Compose JSON, read that service's database and role, require exactly one running container and match its project, service and absolute configuration-file labels. Verify live database and role settings. Run the local socket dump and verification against the same container ID without a TTY. No fallback occurs. A different checkout path, multi-file deployment or changed settings require deliberate operator review.

## 3. Publication, recovery and compatibility

Both paths use a private temporary directory in BACKUP_DIR (default `/var/backups/api-sandbox`), mode mask 077, custom-format pg_dump with level 6 compression and a full pg_restore decode to a discard sink. The script flushes the dump, records its SHA-256 and publishes both files by same-filesystem directory rename. The final path is `db_backup_<UTC>_<random>/`. Metadata records the source endpoint or Compose project and service, environment, database, time, archive format, dump version and optional checkout revision. The revision describes the local checkout when available and does not identify a deployed binary.

Success exits 0. Invalid selection, failed commands, invalid archives or failed restores exit nonzero. Staging is removed on ordinary exceptions. A retention error is reported after publication. Retention defaults to 14 days by directory mtime, can be disabled with 0 and selects only matching source bundles with the expected two regular files. Legacy SQL gzip files are excluded. Update file consumers and cron settings before rollout.

For either mode use the [runbook](../RUNBOOK.md) and a trusted bundle with RESTORE_DATABASE_URL naming a new database. The helper checks SHA-256, client compatibility and archive decoding, requires successful creation from template0, then replays in a single transaction with error-stop behavior. No existing database is overwritten. On failure the newly created database may remain empty. Provision source roles and extension packages separately. The creating role owns the database, while archive object owners and ACL statements are retained. The snapshot supports normal concurrent writes. It excludes later changes, cluster-wide roles, external files and keys. Concurrent DDL and point-in-time recovery were outside this test.

Python 3.9+ standard library replaces shell parsing of URI and Compose JSON. No packages were installed. Use matching PostgreSQL clients and server majors. The legacy SQL gzip format is not accepted by this restore helper. No production or existing development database was used.

## 4. Disposable validation evidence

Final command `python3 -Bu scripts/test_backup_db.py --docker` exited **0**. The suite copied each Compose file to an isolated directory, confirmed the service key and image, then used only that service in a synthetic Compose model. The real stacks were never started. Random projects used cached postgres:16-alpine, fresh tmpfs data, random loopback ports, generated credentials and synthetic names. Client wrappers ran the matching image over loopback with variables forwarded by name. No image pull or package installation was required.

Each environment launched three concurrent backups (two direct and one Compose). All nine bundles had distinct paths within their runs, passed full decode and matched independently recomputed archive hashes. Each mode restored to its own fresh database on the disposable cluster. The fixture comparison included count, seven ordered records, table owner fixture_owner and hstore. The following SHA-256 values cover the deterministic query results, not the binary archives. Both restores were compared directly to the source.

| Environment | Direct URL records | Compose records | Source and both restored result hashes |
|---|---:|---:|---|
| dev | 7 | 7 | `ee111eba141da41af9c690ef0096c9e5cd5e030d1a9c61a764afeca454706eeb` |
| prod | 7 | 7 | `292c5e9a80beaa5a587ac7e8f59a779fb8d20221015c0fd77f0ff963a7dd191e` |
| qa | 7 | 7 | `d0969c268b4df35a7270150cbfee6497bddf4a2058fc38df785db1e9ff2c4a89` |

| Required checks | Final result |
|---|---|
| 1–2 · Development and production selection | PASS. Correct synthetic data from both, plus QA. Cross-file selection with the same service key and a changed database setting failed. |
| 3–4 · Missing service and invalid Compose | PASS. A missing key, no running instance and malformed configuration each failed explicitly. |
| 5–6 · Connection and dump failure | PASS. A nonexistent database failed preflight. A partially writing stub exited 7 and the wrapper returned nonzero without a published bundle. |
| 7–8 · Concurrency and archive integrity | PASS. Three unique outputs per fixture. Invalid dump output and a damaged checksum were rejected. |
| 9–10 · Independent restore, schema and records | PASS. Six fresh restores matched the source results above. |
| 11 · Restore failures | PASS. Existing targets rejected. A limited-role replay failed with no success message and no restored table after rollback. |
| 12 · Secret handling | PASS. Generated credential absent from final suite command logs and metadata, including the failing stub's forwarded output check. |
| 13 · Unrelated database | PASS. Existing unrelated target rejected and sentinel value 42 preserved. Source contents were rechecked. |
| 14 · Partial files | PASS. Failed dump and decode left an empty destination. Successful concurrent runs left exactly the expected bundles. |

Earlier runs exposed a genuine incompatibility between host PostgreSQL 18.6 tooling and PostgreSQL 16 replay (transaction_timeout). A major-version preflight was added and the suite used matching 16 clients. A diagnostic handling error, an assertion expecting an empty directory before its creation and a fixture setup check that captured expanded Compose settings were corrected. Final fixture discovery requests only service and image names. No credential was printed. These results do not certify the original mismatched host tools.

## 5. Additional checks, security and limitations

- `bash -n scripts/backup_db.sh` and `bash -n scripts/restore_db.sh` exited 0. Python source compilation passed.
- `python3 -B scripts/test_backup_db.py` exited 0. Separate temporary retention selection with removal mocked passed for disabled retention, aged matching, recent, unrelated, extra-file and legacy fixtures.
- `docker compose -f <file> config --quiet` exited 0 for dev, QA and prod. QA retained its existing obsolete version warning.
- ShellCheck was unavailable. No required integration check was blocked. Go tests were not repeated because backend code and behavior were unchanged.
- Only newly created synthetic servers were stopped. The final filtered Docker inventory showed seven exited fixture containers across attempts. They were left in place to respect the cleanup restriction. Test database storage was memory-backed. Short-lived matching clients auto-exited with automatic removal. No shared resources were pruned.
- Child diagnostics are suppressed or mapped to safe errors. Authorized process or Docker administrators may still inspect environments. Protect backup storage and metadata. A checksum detects accidental changes but cannot authenticate an archive or encrypt data. Hard termination may leave hidden staging output. No live rollout, forced power-loss test, retention deletion or load benchmark was performed.

## 6. Git safety and rollback

`git diff --check` and `git diff --cached --exit-code` passed. New files were reviewed separately for whitespace, source contents and literal credential patterns. Only the runbook and backup entry point are tracked modifications. The other four listed files are new and unstaged. Protected SHA-256 values were unchanged.

- traefik/dynamic.test.yml — `1dab268026e6f47bff2021f639d6c8561e8aa16175a448369303abe5f824ffba`
- docs/audit/REMEDIATION_PLAN.md — `cb78487675d7b7ceac62e01993a714aafcb73a40a11cec4801b3d255141e484b`

For rollback pause the affected schedule, retain both old and new archives, preserve the matching restore tools and verify a recovery copy. Revert only these deployment artifacts through normal review. Do not resume the historical container fallback. Use an explicitly verified database endpoint and a tested client until the corrected version is available. Never replace a live database during a rollback rehearsal. No application migration or data rollback is required for these script changes.
