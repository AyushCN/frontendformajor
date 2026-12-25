# REL-09 R2 restore metadata and source provenance

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


## 1. Executive summary

**R2 PASS for authenticated original v1 bundles under the stated prerequisites**. The restore helper requires an external approval plan, the escrowed generation key, a signed original bundle and a matching PostgreSQL 16 target. Legacy URL-only jobs must migrate before use. This report concerns R2 only.

## 2. Original findings and investigation

Both wrappers forward argv to Python. The original restore at scripts/postgres_backup.py 423–439 accepted a database URL and path, read only metadata.sha256, checked the local pg_restore major against the destination and decoded the dump. It then created a database and reopened the path for transactional replay. There was no independent source expectation, versioned manifest check, authenticated archive binding, cluster identity check or post-replay connection check. This allowed inconsistent source claims and left an interval between verification and consumption. The previous R1CV report also established that the adjacent key/ID pair cannot independently establish provenance.

I compared the six previous REL-09 reports with the helper, wrappers, tests, runbook and Compose definitions. Direct backup identifies the URL endpoint. Compose validates the selected project, service and configuration. Dev and prod use postgres, QA uses qa_postgres. All use postgres:16-alpine. The application encryption rotation script calls backup only.

## 3. Architecture and validation flow

The Python CLI routes restore to restore_plan → snapshot_archive → validate_manifest → check_archive → check_cluster → read-only name availability → createdb → check_cluster → transactional pg_restore → check_cluster. Authorization is announced after preflight. Completion requires successful replay and a fresh target identity query. The shell wrapper already forwards all arguments and needed no edit.

## 4. Files changed

- scripts/postgres_backup.py — extracted common manifest validation, added independent restore validation and execution. Retention still verifies archive digest after manifest verification and returns the same timestamp and token. No key lifecycle changes.
- scripts/test_backup_db.py — migrated Docker integration callers, supplied cluster labels, added negative cases and a missing-owner replay failure.
- scripts/test_restore_db.py — new offline command-recorder regressions.
- docs/RUNBOOK.md — migration, plan example, key escrow, version and target requirements, recovery.
- docs/audit/REL-09_R2_IMPLEMENTATION_REPORT.md — new report.

## 5. Metadata contract

Version 1 only. Validate the original directory name, timestamp and ID, UID, permissions, single-link regular files, exact two-member layout, bounded UTF-8 JSON with unique fields, exact keys and types, source, archive descriptor, tool and major, revision, size, SHA-256 and directory-bound HMAC. Archive paths never come from JSON. Require the original generation key in a separate private file beside the approval plan. No fallback to the bundle root key or checksum-only legacy recovery. A copied directory generally cannot authenticate.

## 6. Provenance contract

RESTORE_PLAN names a private absolute JSON file outside the backup root. It selects one bundle basename and exact source and target objects. The expected source comes from independent job records. The HMAC must verify using RESTORE_PLAN with .key appended. The source includes mode, explicit dev/qa/prod environment and database. URL jobs also bind host and port. Compose jobs bind project and environment-specific service. No source passwords or connection URLs enter metadata. Job labels and endpoints cannot establish a physical source cluster ID that v1 never recorded. Unlabelled direct jobs must start producing explicit environment labels for future automated restores. Cross-environment operations are denied.

## 7. Target protection

RESTORE_DATABASE_URL must agree with the target role, numeric IP, explicit port and fresh database. Ignore ambient PG routing variables. Non-loopback requires verify-full. Check server-reported cluster_name, system_identifier, major, role, database and primary status on postgres and again on the new database before and after replay. Require explicit --authorize-production bound to the system ID, database and bundle for prod. The argument prevents accidental reuse across targets. Actual authorization depends on trusted plan custody and database privileges. The read-only name check uses psql literal quoting and createdb independently rejects collisions.

## 8. PostgreSQL compatibility

Require major 16 throughout, including pg_restore, psql, createdb, signed dump tool, source archive header and target server. Require custom gzip, matching source database and pg_dump version in the archive listing. Decode the complete private snapshot offline before any target connection. This cannot establish that all destination roles, extension packages or privileges are available.

## 9. Failure and recovery

Preflight errors exit nonzero before creation. Creation from template0 commits separately. Transactional replay uses --exit-on-error and preserves object ownership and ACL commands. A failed replay may leave a fresh empty database. A lost connection or failed final check may leave committed data. Quarantine and inspect the database, verify logs and contents, and use a newly approved name for retry. No automatic drop, overwrite or retry. A successful connection check is not application-level data verification.

## 10. Security considerations

Commands use argv arrays. URL credentials stay out of arguments and ordinary diagnostics. Authorization output includes validated environment, database and cluster identifiers. The private temporary snapshot uses a non-following input open, file identity check, bounded streaming and digest verification. The helper reuses that same temporary file through decode and replay. Trusted parent directories, stable mounts, exclusive operator access, independently protected plans and keys, trusted executable search path and trusted archive publishers remain prerequisites. PostgreSQL dumps can contain privileged code. No sandbox for untrusted SQL is provided.

## 11. Commands and results

- `python3 -B scripts/test_restore_db.py` — exit 0, 8 passed.
- `python3 -B -m unittest discover -s scripts -p test_backup_db.py -k test_key_` — exit 0, 10 passed.
- `python3 -B scripts/test_backup_db.py --retention` — exit 0, 19 passed.
- `python3 -B scripts/test_backup_db.py` — exit 0, 19 passed plus offline CLI assertions.
- `python3 -B -c 'from pathlib import Path; [compile(p.read_bytes(),str(p),"exec") for p in map(Path,["scripts/postgres_backup.py","scripts/test_backup_db.py","scripts/test_restore_db.py"])]'` — exit 0, 3 helpers compiled.
- `bash -n scripts/backup_db.sh && bash -n scripts/restore_db.sh` — exit 0, both wrappers parsed.
- `git diff --check` — exit 0, no tracked whitespace errors.

Counts overlap. Each rejected offline preflight checks a recorded command list for absence of creation or replay. Signed malformed cases isolate validation from HMAC failure. Separate tests cover source permutations, production binding, unavailable names, wrong versions, post-check failure and mutation of the original archive after validation. Git omits untracked files from diff, so edited contents were compared against the starting snapshots and checked separately.

Local AST inspection exited 0. ShellCheck, Bandit, Ruff, Semgrep, Pylint and Pyflakes were unavailable. No tools were installed.

```bash
python3 -B - <<'PY'
import ast,pathlib
tree=ast.parse(pathlib.Path("scripts/postgres_backup.py").read_text())
for n in ast.walk(tree):
    if isinstance(n,ast.Call):
        assert ast.unparse(n.func) not in ("eval","exec","os.system","os.popen")
        assert not any(k.arg=="shell" and ast.unparse(k.value)!="False" for k in n.keywords)
print("AST check passed")
PY
```

## 12. Integration environment and evidence

The host has PostgreSQL 18.6 clients and no local initdb. The harness used the cached postgres:16-alpine image and matching short-lived clients with new random Compose projects, loopback ephemeral ports and tmpfs PostgreSQL data. It uses temporary copies of the repository definitions to check service and image selection, then starts only synthetic definitions. No deployment stack was started. Each fixture is stopped in finally. Existing fixtures are never selected. A preliminary dev run passed before adding the occupied-name preflight.

Final integration command

```bash
python3 -B - <<'PY'
import sys,tempfile
from pathlib import Path
sys.path.insert(0,"scripts")
import test_backup_db as t
for stage in ("dev","qa","prod"):
    with tempfile.TemporaryDirectory(prefix="r2-") as directory:
        t.integration(Path(directory),stage)
PY
```

Exit 0. Dev, QA and prod are synthetic labels only. Six independent restores passed (URL and Compose for each). Each compared all seven ordered rows and count, object owner and hstore extension with the source. Each environment rejected malformed metadata, a same-size byte modification, wrong source, wrong system ID and a signed incompatible major. The catalog confirmed zero databases under the five invalid target names. Occupied names failed. A deliberately unavailable owner caused replay failure and the records table was absent afterward. The source comparison and the unrelated sentinel value 42 were unchanged.

The preliminary command was the same Python harness with only the dev call, exit 0. The four new stopped container IDs begin 0cd6b7d97d36, 1ac2e4fcc5b8, 93df2645b7b5 and f2acc8b33d13. They were left stopped. Excluding those additions, the sorted Docker container ID/state/name digest matched baseline. The original seven REL-09 fixtures were unchanged. Image IDs, volume names and network IDs also matched. No existing Docker resources were removed.

## 13. Remaining limitations

Separate client connections require a stable primary endpoint without failover or proxy rerouting. Physical clones can share system IDs. Operator verification of the intended endpoint is mandatory. The server label is required even on installations that previously left cluster_name empty. The test used loopback, not remote TLS. Only the supported PostgreSQL major was run. Negative version tests used signed incompatible metadata and simulated client/server responses. The TOC listing is captured in memory and the snapshot needs local disk space approximately equal to the archive size. No changes to reader coordination, crash recovery or maintenance scripts.

## 14. Acceptance and repository safety

PASS for strict manifest and independent signing-key validation, source and target authorization, supported version checks, fresh-only creation, transactional failure reporting, offline regressions and six disposable recoveries. This does not certify legacy copies, live deployment configuration or actual production recovery.

Working tree /home/swordrookie/projects/api_sandbox_links/api-sandbox-links-dnsexit-work, branch remediation/audit-hardening, HEAD e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5. The runbook and backup wrapper were already tracked modifications. The wrapper was left unchanged. The helper and backup tests were existing untracked files edited in place. New paths are the focused test and this report. The six previous reports retain their starting hashes. Protected SHA-256 values

- docs/audit/REMEDIATION_PLAN.md — cb78487675d7b7ceac62e01993a714aafcb73a40a11cec4801b3d255141e484b
- traefik/dynamic.test.yml — 1dab268026e6f47bff2021f639d6c8561e8aa16175a448369303abe5f824ffba

No existing backup bundle, protected original checkout, real deployment database or retention key was used. No staging, commit, push or branch change.

## 15. Recommended next phase

R3 may be considered under separate authorization. No R3 or R4 work was started.
