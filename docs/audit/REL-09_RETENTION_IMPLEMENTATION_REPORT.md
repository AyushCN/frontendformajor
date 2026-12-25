# REL-09 retention eligibility and archive integrity

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


**Phase 1B.1-R1 · 22 December 2026 · R1 PASS under the assumptions below · Overall REL-09 OPEN**

Original finding (Medium) — Backup and maintenance scripts disagree with production service names.

## 1. Root cause and scope

The previous expiry loop trusted a directory prefix, age, two names and a matching source field. The pre-change mock selected a manual copy and a malformed JSON object raised JSONDecodeError out of the sweep. A plain checksum alone would still allow a directory creator to recompute a digest over arbitrary bytes.

This change addresses publication and retention only. No restore validation, reader coordination, BuildKit, infrastructure or application changes are included.

| File | R1 change |
|---|---|
| scripts/postgres_backup.py | Edited the existing helper in place. Added the manifest, publication validation, atomic no-replace publication, discovery and two eligibility checks. |
| scripts/test_backup_db.py | Extended the existing offline suite and accounted for the single private root key in the optional Docker suite's exact inventory assertion. |
| docs/audit/REL-09_RETENTION_IMPLEMENTATION_REPORT.md | Only new file in this phase. |

## 2. Version 1 contract

The bundle contains exactly database.dump and metadata.json. The existing metadata file doubles as the manifest to preserve the current restore interface. JSON is UTF-8, bounded to 16 KiB, with a single object, unique field names at every level and no extra fields.

| Field | Requirement |
|---|---|
| version | Integer 1. Boolean values do not qualify. |
| id | Random 128-bit identifier, 32 lowercase hexadecimal digits, equal to the directory suffix. |
| utc | UTC creation time YYYYMMDDTHHMMSSZ, valid calendar time matching the name and no later than the current time. |
| source | Exact equality to the separately configured job identity. URL mode has mode, environment, database, host and port. Compose has mode, environment, database, project and the expected service. No passwords. |
| postgres_major, tool | Integer major derived from the recorded pg_dump version. Direct mode already checks that major against the server. Compose reports its in-container tool major, not an independent cluster interrogation. |
| format, archive | Fixed pg_dump custom gzip-6 and database.dump. No manifest path is followed. |
| size, sha256 | Positive integer byte count and 64 lowercase hex digits. Compare with actual regular file size and recomputed streaming SHA-256. |
| revision | Null or full lowercase 40- or 64-digit Git object identifier. |
| signature | HMAC-SHA-256 of canonical JSON containing the directory device and inode and all other manifest fields. |

Names must fully match db_backup_<UTC>_<id>. Directory and required members must belong to the effective user. A real 0700 directory and two single-link 0600 regular files are required. Extra members, directories, symlinks, FIFOs and hard-linked files disqualify the bundle.

### Publication trust

The publisher generates a random 32-byte authentication key in a private stage on first successful archive verification and installs it once at BACKUP_DIR/.retention-v1.key using no-replace rename. Concurrent initialization uses the winner. The key is private to the root, never in a published bundle, unrelated to application encryption and unnecessary for restore. Protect it separately from exported bundles. Do not log, distribute or casually replace it.

A trusted operator-controlled root, trusted PostgreSQL tools and a private publisher account are prerequisites. Anyone able to read or replace the key can defeat provenance. This scheme does not authenticate against an administrator controlling that root. A copied directory with another inode cannot inherit retention eligibility just by copying the manifest. Inode reuse, root compromise and filesystem identity changes are outside that guarantee. Moving bundles to another filesystem, changing ownership or losing the key can leave bundles preserved indefinitely. Retention only reads keys. A later publication can initialize a new key if absent, in which case previous signatures will no longer qualify. An unusable existing key blocks publication. Monitor skipped candidates and capacity.

## 3. Publication lifecycle

1. Create a unique private .partial- directory directly beneath the destination root. Generate the final random ID independently from its staging name.
2. Write the dump exclusively, flush and fsync it. Check the file type, size and hash. Keep the existing full pg_restore decode before signing.
3. Sign the resulting manifest, write it exclusively, flush and fsync it. Recheck the staged directory using the intended final name, including the digest, source and signature.
4. Publish under the final name with Linux renameat2 and RENAME_NOREPLACE. Both paths have the same parent. Even an empty destination directory is preserved. There is no check-then-overwrite fallback.
5. Only final names enter discovery. Ordinary failure cleanup concerns only the newly created stage. No expiry runs after a failed publication. A crash may leave a hidden, ineligible stage or an initialized key. Atomic namespace visibility is distinct from power-loss durability. Parent directories are not fsynced.

Requires a Linux libc and filesystem supporting renameat2 with no-replace semantics and stable device/inode identity across the rename. Unsupported publication fails closed. The offline tests exercised this primitive on the temporary filesystem, not the deployment storage.

## 4. Retention decisions

The default remains 14 days. Zero disables automatic expiry. Directory mtime must be older than the cutoff. The authenticated creation time must also be older, so an accidentally backdated directory cannot accelerate the expiry of a new bundle.

Discovery groups canonical names by ID and skips every member of a duplicate group. Legacy names, SQL gzip files and staging paths are outside discovery. The primary check verifies the key, schema, source, filesystem objects, signature and archive bytes. A second complete check immediately before removal must return the same authenticated token. The two reads of an aged qualifying archive are deliberate. No database or PostgreSQL decode is required during retention because the authenticated digest covers the bytes checked during publication.

Malformed, unsupported, missing, oversized, inconsistent and unreadable candidates fail closed individually. Diagnostics contain a canonical bundle name and fixed reason or exception type, not manifest contents, credentials or arbitrary exception text. Discovery failure at root level can still fail the operation. Actual removal errors remain operational failures.

**TOCTOU remains open.** Revalidation does not lock the directory. A reader may overlap expiry, another sweeper may intervene, or contents may change between the final check and removal. R1 provides no protection against concurrent hostile filesystem changes. The checks establish eligibility at observation time only. Reader and sweeper coordination is reserved for a separate phase.

## 5. Validation evidence

All commands ran in the authorized checkout. Tests used only temporary synthetic directories. The recorder replaced shutil.rmtree during retention sweeps. Before and after snapshots included paths, inode, mode, mtime and content hashes or symlink destinations. Exact recorded candidate lists were asserted. Cleanup of temporary test fixtures was separate from retention. The synthetic CLI test used stub clients with retention disabled in the child. The prior offline regression includes a decode-only check of deliberately invalid output. No database backup, database restore, existing backup access, Docker operation or live integration test was performed.

| Command | Observed result |
|---|---|
| python3 -B scripts/test_backup_db.py --retention | Exit 0, 9 tests OK |
| python3 -B scripts/test_backup_db.py | Exit 0, 9 tests OK and existing ambiguous/invalid targets, failed/invalid dump, redaction and cleanup checks passed |
| python3 -B -m unittest discover -s scripts -p 'test*backup*.py' | Exit 0, 9 tests OK. Same cases under discovery, not additional independent cases. |
| python3 -B -c 'from pathlib import Path; [compile(p.read_bytes(),str(p),"exec") for p in map(Path,("scripts/postgres_backup.py","scripts/test_backup_db.py"))]' | Exit 0, no bytecode written |
| bash -n scripts/backup_db.sh | Exit 0 |
| bash -n scripts/restore_db.sh | Exit 0 |
| git diff --check | Exit 0. Untracked edits were compared separately with pre-edit snapshots and checked for whitespace. |
| git diff --cached --exit-code | Exit 0, nothing staged |
| command -v shellcheck | Exit 1, unavailable. No dependencies installed. |

### Acceptance assessment

| Requirement | Evidence |
|---|---|
| Complete valid, recent and multiple bundles | PASS. Aged published fixtures selected, fresh directory or signed time preserved, zero retention disabled. URL and QA Compose identities tested independently. |
| Invalid and fabricated candidates preserved | PASS. Original manual-copy case, canonical source-only directory, legacy naming, exact byte copy at another inode, changed data with recomputed hash, duplicates and signed staging paths excluded. |
| Strict manifest and archive validation | PASS. Every required field omitted in turn, invalid and deeply nested JSON, duplicate field, unsupported types and versions, invalid date, path traversal, unexpected keys, source mismatch, missing, empty, truncated and same-size corrupted archives tested. |
| Filesystem safety and candidate isolation | PASS. Extra file and directory, missing members, symlinks, FIFO, hard links, unsafe modes, missing key and injected permission and I/O errors at either validation. Unrelated eligible candidates still reached the recorder. |
| Atomic publication | PASS on tested filesystem. Synthetic CLI success, invalid key failure, validation failure, existing empty and populated destinations and private modes checked. |
| Interfaces | PASS within R1. Existing URL and Compose entry points, metadata fields and restore function preserved. No claim of a new live round trip. |
| Scope and integrity | PASS. Protected checksums unchanged. No Docker, production or protected-original operations. |

## 6. Compatibility and remaining work

The root now contains a private key alongside bundle directories. Tools enumerating the root must ignore the key. Existing unversioned bundles and legacy SQL gzip archives are neither migrated nor selected. The previous restore reader still consumes the original sha256 field. R1 does not add restore source verification. The earlier runbook's two-file description still applies inside each bundle, but matching source and age alone no longer describe eligibility.

**Recommended disposition — REL-09 OPEN.** R1 closes the reviewed retention selection defect within the stated trust assumptions. Restore metadata validation and concurrency remain pending. The separate BuildKit issue at scripts/prune_disk.sh:21–25 still expects a literal buildkit container rather than the configured service identity. No pruning or maintenance change was made.

## 7. Git safety

Authorized repository /home/swordrookie/projects/api_sandbox_links/api-sandbox-links-dnsexit-work

Branch remediation/audit-hardening

Starting and final HEAD e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5

Both protected SHA-256 values were unchanged from the accepted baseline.

| Path | Before and after |
|---|---|
| docs/audit/REMEDIATION_PLAN.md | cb78487675d7b7ceac62e01993a714aafcb73a40a11cec4801b3d255141e484b |
| traefik/dynamic.test.yml | 1dab268026e6f47bff2021f639d6c8561e8aa16175a448369303abe5f824ffba |

The only tracked differences predate R1. Both edited helpers were already untracked. The prior reports, plan, Traefik file, wrappers, pruning script, Compose files and runbook retain their initial hashes. The restore function was compared byte-for-byte. No staging, commit, push, branch change or operation on the original repository occurred.

```text
## remediation/audit-hardening
 M docs/RUNBOOK.md
 M scripts/backup_db.sh
?? docs/audit/REL-09_IMPLEMENTATION_REPORT.md
?? docs/audit/REL-09_RETENTION_IMPLEMENTATION_REPORT.md
?? docs/audit/REL-09_REVIEW_REPORT.md
?? docs/audit/REMEDIATION_PLAN.md
?? scripts/postgres_backup.py
?? scripts/restore_db.sh
?? scripts/test_backup_db.py
?? traefik/dynamic.test.yml
```
