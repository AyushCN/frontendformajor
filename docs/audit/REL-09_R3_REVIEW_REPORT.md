# REL-09 R3V independent verification

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


23 December 2026 · API Sandbox Links

## 1. Executive verdict

**R3 PASS WITH CONDITIONS.** Close R3 for the documented single-host, trusted Linux filesystem model. No blocking failure was reproduced between cooperating callers. The review found three operational limitations and one monitoring gap, detailed in section 15. The locks do not protect a namespace controlled by another writer. Process death and injected I/O errors do not establish power-loss durability.

The review traced scripts/postgres_backup.py (B), scripts/test_retention_process.py (P), scripts/test_backup_db.py (T), scripts/test_restore_db.py (R), both shell wrappers, docs/RUNBOOK.md and the R3 report. The R1C and R2C contracts and prior reports were checked against the current helper. All line references below refer to the reviewed working files, including untracked files.

## 2. Repository safety verification

Working directory and Git root both resolved to /home/swordrookie/projects/api_sandbox_links/api-sandbox-links-dnsexit-work. Branch remediation/audit-hardening, HEAD e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5. The index had no changes. The two tracked modifications, nine reports, remediation plan, untracked helper, restore wrapper, three test files and Traefik fixture matched the recorded baseline. The only review addition is this report. No original-repository operation, staging, branch change, commit or push was performed.

Baseline SHA-256

```
cb78487675d7b7ceac62e01993a714aafcb73a40a11cec4801b3d255141e484b  docs/audit/REMEDIATION_PLAN.md
8cec8ecabb69ab27170dfe8b66c8f383e5f5f790e13abfea810fea2de0e04451  docs/audit/REL-09_IMPLEMENTATION_REPORT.md
8997fc527acabf819ae991c47ed50fac296c81806597790ea0a85af443869c58  docs/audit/REL-09_KEY_LIFECYCLE_IMPLEMENTATION_REPORT.md
eb808429f6cbeea9302efdcdc2b007921ee0dc958d73fb0a1843cab30a1489fd  docs/audit/REL-09_KEY_LIFECYCLE_REVIEW_REPORT.md
6014542018746143f90cc4affbff597dde3ddbd78c3bf80cb3efc70fd8e004b7  docs/audit/REL-09_R2C_REVIEW_REPORT.md
4440af016e954c21a12711c2a1874bd5cc262b20bc17238b388d66f8328e6d15  docs/audit/REL-09_R2_IMPLEMENTATION_REPORT.md
c711d7184c4111fc6a113c9954a14944038895bcffccdc1056dd4d1819fb6bbf  docs/audit/REL-09_R3_IMPLEMENTATION_REPORT.md
2a3e2e29c3bff90d2cb5072034a4f3d195900bd597560267f0b33dad0249c5fe  docs/audit/REL-09_RETENTION_IMPLEMENTATION_REPORT.md
2a22094622d5f551d1412b676d909616d85b5941234f5e0b6e85dcc2f24fd7ba  docs/audit/REL-09_RETENTION_REVIEW_REPORT.md
4fc47b25d1a9f5bb56f52a5174bf9217fa0925f886b45c11aee0bbe3144906e1  docs/audit/REL-09_REVIEW_REPORT.md
1dab268026e6f47bff2021f639d6c8561e8aa16175a448369303abe5f824ffba  traefik/dynamic.test.yml
1e9011eb5ec6bc04b79baf5e51617484237786e929ea82e7ec3ad81f8752fce5  scripts/postgres_backup.py
0abd9b5c02713cfb5b263ec1893b6fc28d5b1c625fa1924e53f5832ba3187051  scripts/test_backup_db.py
53f7fd9dfd20c798394ca17675addb8be2180109834134b6e4ee7733ee4e141d  scripts/test_restore_db.py
ba361eed55882c934beba34809b75010cf456687f33d051ddd2e799ddf0de574  docs/RUNBOOK.md
06f2460e4401a986172ab71d6ce441f449f0a9de4c1e9945aff6970d6d1facb2  scripts/test_retention_process.py
```

The initial Docker inventory included 15 exited REL-09 containers. After excluding only the new stopped R3V fixture de3fd99de431, sorted ID/state/name SHA-256 remained 31cfb29fb1ee5b4aec4702ec425d780422244b181bc5e9b7a3957e7c458250f4. Volume names, network IDs, image IDs and the cached PostgreSQL image ID matched. No existing Docker resource was removed, recreated or stopped. Only generated temporary trees and a newly identified disposable database were exercised. No actual backup root, operational authentication key or development or production database was used. Verification of untouched protected resources is based on operation scope, without reading the protected checkout or real keys.

## 3. Reader and sweeper coordination

B159–204 opens a directory with O_DIRECTORY and O_NOFOLLOW, takes a nonblocking flock, and verifies device/inode, effective owner and mode 0700 after acquisition. B803–843 takes a shared lock before reading escrow and keeps it through approval, verified snapshot use, database creation, replay and final query. B527–543 takes the exclusive lock before eligibility. Reader and publisher contention has a two-second retry budget in 25 ms maximum intervals. A sweeper immediately warns and skips busy entries. Disk I/O is outside this timeout.

B396–419 acquires stage exclusively, then root shared. B497–524 acquires root exclusively after the candidate and releases the root before member removal. No inverse lock order or upgrade was found in supported command paths. Timeouts and lock errors never confer ownership. B159–166 closes in finally. Exception release was exercised by P143–153. Independent process stops showed that suspended readers retained locks and a killed last holder released them.

## 4. Lock inode and ownership

There are no lock files to create, clean or replace. The open directory inode is the lock domain. PID and inode are observable through Linux lock diagnostics. Lock lifetime follows the last reference to the open description, including a descriptor inherited across fork. No PID-age or stale-file heuristic runs.

An independent fork test held two shared locks, moved the synthetic directory temporarily and created another directory at the old name. An exclusive lock succeeded on the replacement and failed on the moved original. The two objects had distinct lock domains. This is expected inode behavior. Restoration and retirement reject stale identities and coordinated operations never manually redirect the public name while a reader holds it. A last-component symlink cannot redirect the directory open. Ancestor ownership remains an operational prerequisite.

## 5. Concurrent retention results

Using separate processes, I suspended a sweeper after both eligibility checks at B543. The peer sweep preserved the bundle. A shared acquisition timed out after the documented budget. Only the original claimant completed retirement. Two concurrent readers protected the same object even after one exited. With a restore paused at B838 immediately before simulated replay, a sweep left the full synthetic tree unchanged. In the reverse ordering a restore attempting entry during the claim timed out with zero client calls. After quarantine the old name was unavailable. P116–153 additionally verifies unrelated expiry, a killed reader and two sweepers competing for one candidate.

## 6. Backup publication races

B396–431 verifies staged content, publishes authentication state, writes the signed manifest, validates the stage through the opened descriptor, synchronizes and renames with no replacement. Hidden stages cannot pass NAME discovery. An independent child stopped at B449 allowed publication during discovery. Another stopped at B524 allowed publication during removal. Newly published controls survived. A publisher suspended at B415 held the shared root lock. Expiry skipped its claim, left the stage intact and did not delete the older candidate. T472–495 checks occupied destinations. P254–272 checks process death before and after publication rename.

## 7. Quarantine and deletion safety

B218–224 uses Linux renameat2 with RENAME_NOREPLACE. B497–524 checks device equality, rechecks duplicate IDs, parent and candidate identity and age, then renames a single basename relative to the locked root. The claimed name includes the original name and random suffix. Root and bundle inode comparisons follow the rename. The original public name supplies the expected timestamp and ID during validation. Reauthentication, digest, age, prior token and key continuity are checked. Changing the quarantined archive without changing its length before B518 preserved both files.

B468–494 restricts membership to the two private, single-link regular files. Metadata includes device, inode, size and change time. The helper compares the member set and directory ownership and permissions before each descriptor-relative unlink. It unlinks the archive first, then metadata, syncs the empty directory, rechecks the directory and removes its name relative to the root. It never recursively deletes a claimed tree. An independent parent swap after the synchronized rename preserved the displaced quarantine and the replacement parent's sentinel. P171–216 and P292–312 cover duplicate names, symlink and directory swaps, member replacement, key disappearance and mode changes.

## 8. TOCTOU assessment

Discovery records device, inode and change time. B336–394 anchors validation through a verified /proc/self/fd reference to the opened directory. File opens reject final symlinks. Discovery alone grants no deletion right. Post-rename checks protect against a stale pathname authorizing removal of a different directory. Validation and individual unlink/rmdir calls remain separate kernel operations. A noncooperating replacement can be moved to quarantine and become unavailable at its old name even if deletion is refused. The implementation cannot attest that an external writer was absent between the last check and unlink. See RV-B.

## 9. Crash recovery state machine

I used temporary synthetic bundles, os.fork, Python line tracing, SIGSTOP, waitpid and SIGKILL. No lock, rename, fsync or deletion function was replaced for these interruption probes. Line stops occur before the named line executes. These tests are separate from the implementation suite's method barriers.

| Boundary in B | State observed after termination |
|---|---|
| 537 before acquisition, 538 after acquisition, 543 after eligibility, 510 before rename under both locks | Public name present, authenticated bundle verifiable and exclusive lock reacquirable |
| 511 after rename before root sync, 513 after root sync, 524 before remove_claim, 488 before first unlink | Public name absent, one quarantine containing both original files |
| 489 after archive unlink | Quarantine containing metadata alone |
| 490 after second unlink | Empty quarantine |
| 494 after rmdir before final parent sync | No public or quarantine entry in the running kernel |
| 571 during failed-stage cleanup | Empty stage visible to inspection, preserved by subsequent expiry |

For the eleven sweep boundaries, two inspections agreed and snapshots remained unchanged. Quarantined remnants survived further synthetic sweeps. A fresh control remained authenticated and legacy bytes were intact. The cleanup probe verified the leftover stage and control. Inspection is observation only. It does not infer completion from missing locks or parse partial data as proof of eligibility. No automatic restoration of an already unlinked member is possible. There is no durable deletion ledger.

## 10. Filesystem durability

B173–179 creates missing root components and syncs parent directories. B241–258 installs fully written key state with syncs on the affected directories. B606–629 and B396–431 sync the dump, manifest, stage and parent before publication and the parent after rename. Approval staging at B673–699 also syncs. B479–524 synchronizes the parent before and after quarantine, the emptied directory before rmdir and the root afterward. B554–574 restricts failed-stage cleanup to known files in the original directory.

I injected EIO, ENOSPC, EINTR, EINVAL and EACCES separately at each of four retirement sync calls. All 20 cases propagated failure. The observed states in order were public, full quarantine, empty quarantine and absent after rmdir. Four simulated claim failures (EXDEV, EINTR, ENOSPC, EACCES) preserved the initial tree. A simulated validation PermissionError was reported on stderr but did not fail the sweep. P313–393 and T270–289 also check failed publication syncs, unsupported rename and cross-device errors. No physical disk was filled. These are fault injections, not a mount compatibility test.

Atomic rename governs namespace visibility. SIGKILL tests process-crash behavior with a live kernel. No kernel crash, machine power loss, remote filesystem, interrupted hardware flush or controller failure was tested. Unknown lock and sync semantics must be excluded operationally. The helper does not certify a filesystem merely because the calls return success.

## 11. Authentication regression results

T129–289 and T350–470 exercised missing, replaced, malformed and inaccessible keys, invalid manifests, incorrect archive length and digest, copied directories, links, duplicates and revalidation failures. The older selection tests record retire calls and compare filesystem snapshots. R3 adds actual synthetic quarantine and unlink coverage. An abandoned lock never substitutes for successful authentication. A missing key after claim left both members intact.

## 12. Restore compatibility

R96–349 covers exact approval binding, corrupted snapshot readback, approval replacement, changed original archive, changed destination, environment and authorization. My additional production-labelled offline probes rejected missing, truncated and changed cluster/database authorization values and a different target URL before any client invocation. A correct control reached the intentionally stopped archive check. No real production cluster was used.

The v1 bundle and v2 approval formats remain unchanged. Independent plan digest, key provenance, original directory, source, TLS, explicit destination, PostgreSQL 16 compatibility and fresh-database checks remain in the supported path. No new database, service, daemon or third-party dependency was introduced. Low-level helper functions alone are not a public reader protocol.

## 13. Test independence and coverage

All commands exited 0. Counts match and overlap.

- `python3 -B scripts/test_retention_process.py -v` — 17 passed.
- `python3 -B scripts/test_backup_db.py --retention` — 19 passed.
- `python3 -B scripts/test_restore_db.py` — 15 passed.
- `python3 -B -m unittest discover -s scripts -p test_backup_db.py -k test_key_` — 10 passed.
- `python3 -B scripts/test_backup_db.py` — 19 passed plus offline CLI assertions.
- `python3 -B -c 'from pathlib import Path; [compile(p.read_bytes(),str(p),"exec") for p in Path("scripts").glob("*.py")]'` — Python sources compiled in memory.
- `bash -n scripts/backup_db.sh && bash -n scripts/restore_db.sh` — both wrappers parsed.
- `git diff --check` — tracked whitespace check passed.

The AST guard against shell execution, recursive retirement and missing dir_fd arguments also exited 0. Four additional in-memory python3 -B harnesses for termination, overlap, fault injection and restore authorization each exited 0. They used temporary roots only and replaced archive decode for synthetic non-PostgreSQL bytes. The live run below exercised real clients.

P23–84 uses forked processes, bounded synchronization events and temporary fixture cleanup. P86–114 simulates database clients while executing actual approval and lock logic. P217–243 compares filesystem snapshots, although comparing two inspection counts alone would not establish the expected count. P273–291 and the independent interruption harness supplied explicit count checks. P171–216 checks stale names. The separate lock-domain probe tested actual inode divergence.

Live command entry point was `t.integration(Path(d), "dev")` in a `python3 -B` temporary-directory harness importing scripts/test_backup_db.py. I instrumented successful restore launches with a separate process attempting nonblocking exclusive flock on the source directory. Both direct URL and Compose restores refused exclusive acquisition while running and allowed it after exit. Both restored seven ordered records, ownership and hstore. T535–566 verified project absence, labels, tmpfs, loopback, database, role and cluster label before fixture writes. T620–693 exercised incorrect content and destination, an occupied database, missing owner, rollback evidence and an unrelated sentinel. The run exited 0. Expiry was disabled for the live cluster. Actual retirement ran exclusively against synthetic temporary trees. Live QA, production, remote TLS and power-failure testing were outside this verification.

## 14. Documentation assessment

docs/RUNBOOK.md 195–236 correctly describes order, deadlines, deployment compatibility, private local storage, ordinary failure versus ambiguous state and read-only inspection. stat, findmnt, lslocks, find -P and the inspect CLI do not request changes. The instructions forbid blind removal and manual promotion. Reserved names can represent live jobs. Zero pending names is not proof of a successful backup or a durable completed retirement. Monitoring should distinguish warnings from a failed job.

## 15. Remaining findings

| ID and severity | Affected file and function | Evidence and verification | Impact | Recommended action |
|---|---|---|---|---|
| RV-A Low, confirmed monitoring gap | B434–465 discover and eligible, B527–550 expire, docs/RUNBOOK.md 195 | Injected PermissionError during validation emitted a warning and preserved the candidate while expire returned normally. Inspection of the exception branches confirmed the distinction from sync errors. | Exit-code-only monitoring can miss repeated skips and storage growth. | Monitor stderr and capacity. Clarify warning-only outcomes in the runbook or add a skipped-candidate summary in routine maintenance. |
| RV-B Medium, conditional namespace risk | B189–204 locked, B479–524 remove_claim and retire | Replacement inode accepted an independent lock. Parent substitution was refused. P187–216 demonstrates an unexpected replacement can be quarantined. Static inspection shows separate member checks and unlink calls. | Uncoordinated privileged changes can redirect a name or interfere with availability. No unintended deletion was observed. | Require stable private ancestors, prohibit external mutation during operations and deploy one protocol everywhere. Do not advertise hostile-writer protection. |
| RV-C Medium, operational durability limit | B396–419 publish and B479–524 retirement | Process-kill tests retained observable partial states. Failure at final sync left a removed name with an uncertain persistence outcome. No restart of the kernel was performed. | Interrupted deletion cannot be rolled back, and the namespace alone cannot prove durable completion. | Preserve pending entries, reconcile with trusted records and maintain independent recovery copies. Qualify the deployment storage before claiming power-loss resilience. |
| RV-D Low, scale risk, not benchmarked | B454–465 eligible and B497–524 retire | Source trace shows up to three whole-archive checks and a root listing for each claim. | For N entries and K claims the duplicate scans may cost O(N × K). Heavy contention may defer expiry. | Monitor duration, free space and skipped entries. Optimize only with representative measurements while retaining final checks. |

## 16. R3 acceptance decision

**PASS WITH CONDITIONS.** R3 meets the cooperating-process and conservative recovery contract on the tested local Linux filesystem. Warn-only validation failures and external storage assumptions are explicit conditions. There is no blocking correctness finding requiring another R3 implementation cycle within this model.

## 17. Overall REL-09 disposition

**PARTIALLY RESOLVED.** The BuildKit service discrepancy in scripts/prune_disk.sh remains outside R3. No R4 or R5 work was performed.

## 18. Recommended next action

Close R3 under the documented deployment conditions. Proceed to R4 only after authorization. Retain the warning-monitoring recommendation without expanding the next implementation scope.
