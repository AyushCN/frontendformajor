# REL-09 independent key lifecycle review

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


Phase 1B.1-R1CV · 22 December 2026

## 1. Executive verdict

**R1C PASS WITH CONDITIONS. No blocking defect under the documented trusted-root model. Proceed directly to R2 when authorized.** The publisher rejects missing keys with recognizable history and detects a key-only replacement across restarts. Local state cannot prove which root a recovered pair belongs to. Operators must verify that independently. The previous implementation report's offline results were reproducible.

Scope covered both wrappers, the Python helper (B below), its tests (T), the runbook, five previous REL-09 reports, the rotation caller and relevant Compose settings. Earlier live results predate this review. No live integration was attempted.

## 2. Findings with severity

| ID and severity | File and function | Evidence and verification method | Impact | Recommended action |
|---|---|---|---|---|
| CV-01 Medium, confirmed trust limitation | scripts/postgres_backup.py B215–239 publication_key | Fresh interpreter rejected a different synthetic key with original ID. Installing the matching pair from another synthetic root passed the same gate. With an ID present, the code checks pair consistency without consulting history. | A mistaken escrow pair or writer able to supply both accepted files can change generations. Old genuine bundles failed HMAC and were preserved. | Keep generation-to-root records separately protected. Verify both against escrow before resumption. Do not trust local pair agreement as provenance. |
| CV-02 Medium, confirmed detection limit | B190–201 history, B215–239 publication_key, B401–405 backup | Static trace and empty-root tests. The resolved root is created if absent. No ID and no recognizable child history permit initialization. Only direct children are examined. | A wrong or missing mount, complete state loss or history moved out of view can look new, splitting future retention. No real mount failure was simulated. | Enforce the runbook's independent mount and generation checks before scheduling. Alert on unexpected first use. |
| CV-03 Low, confirmed documentation gap | docs/RUNBOOK.md 204–209 recovery steps, B203–239 authentic_history and publication_key | Step 3 requires historical authentication but supplies no read-only verification procedure. A synthetic valid manifest with damaged archive permitted ID enrollment while expiry correctly rejected the archive. | Successful enrollment or publication could be mistaken for verification of all historical data. | Document a read-only check of representative known originals against trusted generation records, manifest signatures and archive hashes, including how to handle moved copies. Never run expiry as a diagnostic. |
| CV-04 Low, confirmed coverage gap | scripts/test_backup_db.py T151–167, 218–268, 472–493 | Inspected assertions. Persistent contention synchronizes only the key rename. Wrong-key checks are in-process. Interruption is injected. The changed-token test replaces eligible itself. | The suite alone does not prove restart persistence, simultaneous ID contention or crash durability. | Retain the restart and two-barrier probes in future test maintenance. Keep durability claims limited to the evidence. |

CV identifiers belong to this review only. None changes the original audit severity.

## 3. Key lifecycle analysis

Both shell wrappers delegate at line 4. B372–420 routes URL and Compose backups through the same publisher. Dev and prod use postgres and QA uses qa_postgres (docker-compose.dev.yml 16, prod 15, qa 34). The rotation caller at scripts/rotate_encryption_key.sh 18–29 invokes the backup wrapper. No separate key initializer was found.

B142–188 and 442–457 enforce a private CLI umask, exclusive staged creation, explicit 0600 state mode, complete write, flush and file sync. Reads check regular type by lstat, one link, effective UID, exact 0600 and 32 bytes both before and after reading. Stable symlinks and hard links fail. Only absence at initial stat is treated as missing. Other I/O errors block publication with a fixed diagnostic. A failure may occur after producing a staged dump. B409–417 cleans that stage on ordinary failure and never reaches expiry after a publication rejection.

B312–332 verifies the archive before obtaining the key. Only the dump and metadata pass the exact member check at B264–276. The manifest carries a signature. The key and ID are outside the published directory and are absent from ordinary child arguments and diagnostic formatting. Review found no key output in those paths. Forced termination can strand sensitive staging files. Protect the entire root.

## 4. Missing key and recovery

| State | Observed or traced result |
|---|---|
| Fresh empty root | Synthetic initializers established one random 32-byte key and corresponding ID. |
| Key absent with ID or recognizable history | Publisher rereads for a concurrent winner, otherwise rejects. CLI tests checked unchanged output even with expiry disabled. No sweep initialization. |
| Invalid or inaccessible state | Wrong length, links, permissions, ID mismatch and injected permission denial rejected. Actual foreign-owner access was reviewed statically. |
| Key replaced alone | Original ID rejected it after restart. Without ID, existing history needs a matching signed witness. |
| Valid key without ID | Publisher can finish interrupted enrollment. With history, one matching manifest suffices. With no evidence, original provenance is unknowable. |
| No trustworthy generation available | Pause jobs, preserve history, verify mount and recover the exact generation from independent escrow. If impossible, keep the original root under manual review and use a separately approved fresh root. No in-place rotation. |

Canonical names count even if malformed or duplicated. Other direct non-staging real directories containing metadata also count. Legacy SQL gzip alone does not. Unsigned metadata can conservatively block bootstrap. Enrollment checks a bounded private manifest and its directory-bound signature. It does not confer eligibility. B264–309 and 348–369 still check identity, timestamps, layout, digest, signature and matching second token before removal. A pre-ID sweep uses the original per-bundle MAC without installing an ID.

## 5. Fingerprint trust boundary

The ID is a domain-separated HMAC under the same key, compared in constant time. It persists across restarts and catches accidental single-file substitution. **Yes, control of both acceptable files defeats this comparison.** A different UID with directory write access alone may be unable to create job-owned state but can disrupt availability. An actor controlling the publisher or able to provision accepted state and manifests can sign content. The ID is neither an external trust anchor nor a historical ledger. Pair replacement alone did not authenticate the original signatures.

## 6. Concurrency and interruption

B150–187 uses Linux renameat2 with RENAME_NOREPLACE on the same filesystem. Losers remove only their private candidate and reread the winner. The key and ID are installed separately. Before the first rename an interrupted write leaves no installed partial key. Between renames the installed key survives for retry. A truncated installed file fails length checks. Six synchronized processes agreed at both rename boundaries. No parent directory fsync, power-loss test or guarantee of durable acknowledgment. Namespace atomicity assumes supported local filesystem behavior and stable trusted paths.

## 7. Persistent test quality and execution

T74–114 creates a fresh temporary directory per test, restores umask, records removal calls and compares inode, mode, mtime and contents or symlink targets. T129–216 checks rejection, prohibits generation in rejected_key and checks preservation. T290–326 exercises separate CLI processes with stub clients for missing key and bad permissions. Most other negatives call the key gate directly. T235–263 checks legacy preservation and installed key continuity across injected failures. T270–288 simulates rename errors. T472–493 checks occupied and empty destinations, with a narrower per-target assertion for the empty directory. T451–470 injects failures at both real validation passes. No order dependency was evident. Cleanup uses temporary fixtures. The archive verifier is mocked in synthetic publication tests, so these cannot certify database recovery.

| Command | Actual result | Exit |
|---|---|---|
| `python3 -B -m unittest discover -s scripts -p test_backup_db.py -k test_key_` | 10 passed | 0 |
| `python3 -B scripts/test_backup_db.py --retention` | 19 passed | 0 |
| `python3 -B scripts/test_backup_db.py` | 19 passed plus offline target, dump, redaction and cleanup assertions | 0 |
| `python3 -B -c 'from pathlib import Path; [compile(p.read_bytes(),str(p),"exec") for p in map(Path,["scripts/postgres_backup.py","scripts/test_backup_db.py"])]'` | 2 compiled in memory | 0 |
| `bash -n scripts/backup_db.sh && bash -n scripts/restore_db.sh` | 2 wrappers parsed | 0 |
| `git diff --check` | Tracked diff clean of whitespace errors | 0 |

Counts overlap. Two additional in-memory `python3 -B -` harnesses each exited 0. The first used fresh interpreters for intact, missing, wrong and mismatched-root recovery scenarios, then changed archive bytes without changing size before pre-ID enrollment. The recorder saw no removal for either unauthenticated history or a checksum failure. The second synchronized six forked workers immediately before each real key and ID rename in separate synthetic stages. Each verified its returned key against installed state and an empty stage. No key values or IDs were printed.

## 8. Runbook accuracy

docs/RUNBOOK.md 195–219 correctly covers location, job ownership, permissions, bootstrap, trusted storage, off-host escrow, recovery, rotation limits, copied directories and indefinite preservation. Zero days disables expiry only. Root mode and mount identity are operator prerequisites. CV-03 is a procedural improvement. B423–439 checks the recorded SHA-256 and decodes the archive before fresh database creation and transactional restore. This detects archive inconsistency but cannot authenticate a jointly modified archive and checksum. Database restore does not require the retention key.

## 9. Remaining risks

Path checks and reads are separate. Revalidation and recursive deletion are separate. Concurrent readers, replacement during checks, overlapping sweepers and partial removal on I/O failure remain outside R1C. No production data, deployed root permissions, live recovery, actual deletion or interrupted machine restart was tested.

## 10. R1 acceptance

**PASS WITH CONDITIONS.** Key-loss preservation, rejection of invalid state, first initialization, interrupted retry, regression persistence and operational guidance meet R1C under the stated assumptions. Existing eligibility regressions passed. The trusted root, independent escrow, recognizable history and stable filesystem conditions remain essential.

## 11. Recommended actions

Proceed to R2 without another R1 review cycle. Apply the operational checks in CV-01 and CV-02 before deployment. Address CV-03 and CV-04 during routine documentation and test maintenance. No implementation change was made.

## 12. Overall REL-09 disposition and safety

**PARTIALLY RESOLVED.** Restore metadata validation, reader coordination and the BuildKit service discrepancy at scripts/prune_disk.sh 21–25 remain separate.

Authorized checkout /home/swordrookie/projects/api_sandbox_links/api-sandbox-links-dnsexit-work on remediation/audit-hardening at e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5. Initial Git status follows. Index empty of changes. The sole intended addition is this report.

```
## remediation/audit-hardening
 M docs/RUNBOOK.md
 M scripts/backup_db.sh
?? docs/audit/REL-09_IMPLEMENTATION_REPORT.md
?? docs/audit/REL-09_KEY_LIFECYCLE_IMPLEMENTATION_REPORT.md
?? docs/audit/REL-09_RETENTION_IMPLEMENTATION_REPORT.md
?? docs/audit/REL-09_RETENTION_REVIEW_REPORT.md
?? docs/audit/REL-09_REVIEW_REPORT.md
?? docs/audit/REMEDIATION_PLAN.md
?? scripts/postgres_backup.py
?? scripts/restore_db.sh
?? scripts/test_backup_db.py
?? traefik/dynamic.test.yml
```

Baseline SHA-256 values for protected files and previous reports

```
cb78487675d7b7ceac62e01993a714aafcb73a40a11cec4801b3d255141e484b  docs/audit/REMEDIATION_PLAN.md
8cec8ecabb69ab27170dfe8b66c8f383e5f5f790e13abfea810fea2de0e04451  docs/audit/REL-09_IMPLEMENTATION_REPORT.md
8997fc527acabf819ae991c47ed50fac296c81806597790ea0a85af443869c58  docs/audit/REL-09_KEY_LIFECYCLE_IMPLEMENTATION_REPORT.md
2a3e2e29c3bff90d2cb5072034a4f3d195900bd597560267f0b33dad0249c5fe  docs/audit/REL-09_RETENTION_IMPLEMENTATION_REPORT.md
2a22094622d5f551d1412b676d909616d85b5941234f5e0b6e85dcc2f24fd7ba  docs/audit/REL-09_RETENTION_REVIEW_REPORT.md
4fc47b25d1a9f5bb56f52a5174bf9217fa0925f886b45c11aee0bbe3144906e1  docs/audit/REL-09_REVIEW_REPORT.md
1dab268026e6f47bff2021f639d6c8561e8aa16175a448369303abe5f824ffba  traefik/dynamic.test.yml
```

The review used read-only Docker inventory queries for container IDs, states and names, volume names, network IDs and image IDs. Seven exited fixture IDs were recorded (prefixes 198c41354e4b, 515a90e8a961, 6a853c69093a, 984aa840de62, dcda6bf49c1f, ea9f730da9ed, eb3e832c9278). No Docker mutation, original checkout operation, staging, commit or push was performed.
