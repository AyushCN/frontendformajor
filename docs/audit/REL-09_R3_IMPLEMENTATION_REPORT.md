# REL-09 R3 implementation report

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


23 December 2026 · API Sandbox Links · Implementation evidence only

## 1. Executive summary

**PASS WITH CONDITIONS.** The coordinated helper protects active readers, serializes competing claims on the same bundle and preserves uncertain state for inspection. File and directory synchronization failures are reported. Process tests and live disposable recovery passed. The guarantee depends on a trusted local filesystem, working kernel locks and cooperating callers. Independent R3 verification is pending.

## 2. Original risks

The two eligibility checks at the previous scripts/postgres_backup.py lines 356–379 released no claim because none existed. The subsequent recursive removal used a pathname. A reader, another sweeper or a directory replacement could change what that path meant. Staged file sync and no-overwrite rename alone did not establish directory-entry durability. An interruption could leave an incomplete tree without an inspection workflow.

Reviewed both wrappers, helper, tests, runbook and all eight earlier REL-09 reports including R2CV. The R2C implementation and R2V review had conversational records. R1C key custody and R2C approval are prerequisites, not new trust mechanisms.

## 3. Initial operation and state-transition map

| Original operation | Shared objects and transitions | Concurrency exposure |
|---|---|---|
| Backup | URL or Compose → private .partial- directory → database.dump → key and ID installation or verification → signed metadata.json → verified stage → public directory | Multiple publishers share the root and authentication state. Expiry can discover the newly renamed directory. |
| Expiry | Root listing → unique ID and age → source, timestamps, HMAC, file layout and SHA-256 checked twice → recursive path removal | Multiple sweeps, readers and manual tools can overlap. Discovery is a snapshot. |
| Restore | Original directory and escrow key → authenticated manifest → temporary archive copy and readback → external plan and digest → cluster and fresh-name checks → creation, transactional replay and post-check | Readers share the original directory. Temporary snapshots are per process. Plan, escrow and target are independently administered. |
| Cleanup | Exception cleanup of stage, temporary file closure, possible hidden remnants after termination | No directory-sync protocol or reliable way to distinguish abandoned from live work. |

## 4. Locking architecture

**Implemented.** Linux flock on open directory descriptors. No sidecar files, lock directories, PID expiry heuristic, migration or service. Lock directories would require stale ownership decisions. A rename alone cannot exclude an already active reader. A single root-wide lock for entire restores would unnecessarily block unrelated expiry. Directory locks follow the opened inode through rename. Quarantine supplies a persistent, visible recovery state after kernel locks disappear.

Lock order is stage or bundle first, then root if required. There are no lock upgrades. Kernel ownership can be inspected with lslocks and /proc/locks. Context-manager close releases on normal and exceptional exits. Process exit releases the lock when the last reference to the open description closes. No timeout revokes another process's lock.

## 5. Reader and sweeper coordination

**Implemented and process-tested.** Restore holds a shared bundle lock before reading the escrow key or manifest through snapshot, plan validation, client calls and final verification. It checks the opened identity before and after snapshot capture. Two readers may coexist. A sweeper needs exclusive ownership before eligibility. A reader racing a rename must still pass the post-lock identity check. Publishers hold the stage exclusively and the root shared during authenticated publication. Readers and publishers have a two-second contention budget per acquisition with at most 25 ms between attempts. Sweepers skip busy entries immediately with a warning.

**Prerequisite.** Only coordinated entry points participate. Pause conflicting jobs before manual verification, copying or operator recovery. Old binaries do not acquire these locks. A subprocess using a private snapshot can outlive a killed supervisor. This is not a database cancellation protocol.

## 6. Competing sweepers

**Implemented and tested.** Discovery groups IDs, records device, inode and change time, and excludes reserved names. Old candidates must still match after acquiring the exclusive bundle lock. The two full checks must return the same signed token. An exclusive root lock protects the final duplicate scan and same-parent rename against coordinated publishers. It is released before the third full check and member deletion. Other readers and publishers can progress. Invalid, busy and changed entries produce diagnostics. Failure on one candidate does not authorize another. Removal I/O errors are aggregated after independent candidates have been considered.

## 7. TOCTOU mitigation

**Implemented.** Directory opens use O_DIRECTORY and O_NOFOLLOW. Locked validation anchors member reads through the verified Linux /proc/self/fd directory reference. The code checks private ownership, modes, link counts, regular files and expected members. The root descriptor scopes renameat2 with RENAME_NOREPLACE. After quarantine the helper compares the root and claimed inode, reauthenticates under the original name, recomputes archive integrity, checks the token and reconfirms key continuity. It checks directory modes, member names, inode, device, byte count and change time before each descriptor-relative unlink. Only database.dump and metadata.json are eligible. The empty directory is removed relative to the checked root descriptor.

**Not guaranteed.** POSIX name checks and unlink are separate calls. A malicious same-account writer with access to the private tree could still race the last check. A noncooperating swap at the instant of rename can move a replacement into quarantine. The symlink test confirmed preservation there without traversal. No claim of universal race elimination is made.

## 8. Crash recovery state machine

| State | Normal next step | Interruption rule |
|---|---|---|
| Private stage | Validate and publish | Never eligible. Clean only recognized incomplete private stage files on ordinary failure. Preserve signed or ambiguous remnants. |
| Available | Exclusive bundle lock | A subsequent sweep must discover and validate again. |
| Claimed in memory | Recheck eligibility, lock root, rename | No persistent lease. A dead owner confers no eligibility. |
| Quarantined | Verify again, remove two members, remove empty directory | Preserve the reserved .quarantine- name, original bundle name and random suffix. No automatic resume or promotion. |
| Removed | Sync root | No completion ledger. After sync failure or machine loss, reconcile observed state with trusted records. |

**Implemented and tested.** With explicit absolute BACKUP_DIR, python3 -B scripts/postgres_backup.py inspect is read-only. It returns 0 when no reserved entries are visible and 2 for pending entries. It does not infer liveness or trust incomplete metadata. It reports live stages as well. Startup warns about remnants. Repeated inspection preserves even ambiguous entries. Recovery requiring movement, deletion or reconstruction remains an operator decision. Unlinked bytes cannot be recovered by this helper.

## 9. Filesystem durability

**Implemented.** Newly created root components receive parent sync. Dump and manifest are file-synced. The signed stage and parent are synced before rename and the parent again before publication success. Key and ID installation syncs the staging and destination directories. Approval publication syncs the private staging directory and destination parent. Retention syncs the parent before and after quarantine, then syncs the emptied directory and finally the parent after rmdir. Failed-stage cleanup syncs its changes. A visible publication with a failed final parent sync returns an error and does not start expiry.

**Partially verified.** Injected file and directory errors demonstrated ordering and failure behavior. Rename is an atomic namespace operation. Another process can observe a name before persistence has been acknowledged. No power-cut, filesystem replay, disk-controller or physical-media guarantee was tested.

## 10. Backup compatibility

**Tested.** Both URL and Compose still use the same backup wrapper. The original version 1 manifest, HMAC generation, 14-day default and zero-day disable option remain. Hidden stages and quarantines never match public discovery. Quarantined manifests cannot independently enroll a pre-ID generation. No prior bundle was migrated.

## 11. Restore compatibility

**Tested.** No change to the version 2 approval schema, exact manifest and snapshot hashes, byte count, path, device, inode, source, target, TLS or production authorization requirements. The same private archive descriptor remains in use. Live dev-labelled recovery exercised both sources. The live runs used no production data. The retention race suite used real files and locks with simulated client I/O.

## 12. Test inventory and results

All final checks below exited 0. Counts overlap.

- `python3 -B scripts/test_retention_process.py -v` — 17 passed.
- `python3 -B scripts/test_backup_db.py --retention` — 19 passed.
- `python3 -B scripts/test_restore_db.py` — 15 passed.
- `python3 -B -m unittest discover -s scripts -p test_backup_db.py -k test_key_` — 10 passed.
- `python3 -B scripts/test_backup_db.py` — 19 passed plus CLI assertions.
- `python3 -B -c 'from pathlib import Path; [compile(p.read_bytes(),str(p),"exec") for p in Path("scripts").glob("*.py")]'` — all scripts/*.py compiled in memory.
- `bash -n scripts/backup_db.sh && bash -n scripts/restore_db.sh` — both wrappers parsed.
- `git diff --check` — tracked whitespace check passed.

Additional static guard, exit 0

```bash
python3 -B - <<'PY'
import ast,pathlib
tree=ast.parse(pathlib.Path("scripts/postgres_backup.py").read_text())
for node in ast.walk(tree):
    if isinstance(node,ast.Call):
        assert ast.unparse(node.func) not in {"eval","exec","os.system","os.popen","shutil.rmtree"}
        assert not any(k.arg=="shell" and ast.unparse(k.value)!="False" for k in node.keywords)
    if isinstance(node,ast.FunctionDef) and node.name=="remove_claim":
        deletes=[n for n in ast.walk(node) if isinstance(n,ast.Call) and ast.unparse(n.func) in {"os.unlink","os.rmdir"}]
        assert len(deletes)==2 and all(any(k.arg=="dir_fd" for k in n.keywords) for n in deletes)
print("AST guard checks passed")
PY
```

ShellCheck, Bandit, Ruff, Pyflakes, Pylint and Semgrep were unavailable. No dependencies were installed. Reviewed the phase diff against captured working-file contents, including the pre-existing untracked Python files and the new process suite. Checked untracked content for trailing whitespace independently of Git.

Disposable integration, exit 0

```bash
python3 -B - <<'PY'
import sys,tempfile
from pathlib import Path
sys.path.insert(0,"scripts")
import test_backup_db as t
with tempfile.TemporaryDirectory(prefix="r3-") as d:
    t.integration(Path(d),"dev")
PY
```

A new random Compose project used the cached postgres:16-alpine image, tmpfs and an ephemeral loopback port. The harness checked project absence, container labels, configuration file, service, storage, database, role and environment. Both URL and Compose restored seven ordered records, owner and hstore extension. Wrong targets, altered content, occupied names, a missing owner, failed replay and unrelated sentinel preservation were exercised. The fixture used RETENTION_DAYS=0. Final additional pre-unlink mode and key checks were tested in the synthetic suite, outside this disabled path.

## 13. Process-level concurrency evidence

**Tested on local Linux.** scripts/test_retention_process.py uses forked processes and events at real helper calls. A paused exclusive claimant forced a second sweeper to skip and a restore reader to time out. Two shared readers overlapped before snapshot and during the final cluster check, while a different old bundle expired. Killing the last reader allowed a new sweep. Other runs overlapped discovery with restore and publication, held publication immediately before rename during a sweep and published while an unrelated quarantine was being removed. Replacement, duplicate, symlink, member swap, mode change and key disappearance checks verified filesystem outcomes. Original R1 tests record calls at the retirement boundary. R3 tests perform real unlink operations only in their own synthetic temporary trees.

## 14. Crash-injection evidence

**Tested.** SIGKILL before acquisition, after exclusive acquisition and after eligibility left public candidates requiring fresh checks. Termination immediately after quarantine and before removal left both members. Termination after first unlink left metadata. Termination after rmdir but before parent sync left no entry in the running kernel. Killing a publisher on either side of rename left a stage or a valid bundle. Killing cleanup after unlink left a hidden directory. Repeated inspection and subsequent sweeps preserved ambiguous state, legacy data and unrelated controls. Tests injected EXDEV and ENOSYS, archive and manifest sync failures, stage and root sync failures, and failures after quarantine, unlink and rmdir. Process death does not simulate loss of the kernel's page cache.

## 15. Files changed

- scripts/postgres_backup.py — coordination, descriptor-based quarantine, synchronization and inspection.
- scripts/test_backup_db.py — retirement recorder and stricter disposable test identity checks.
- scripts/test_retention_process.py — new R3 tests.
- docs/RUNBOOK.md — operational protocol, inspection and recovery.
- docs/audit/REL-09_R3_IMPLEMENTATION_REPORT.md — this report, the only new audit document.

## 16. Compatibility implications

**Operational prerequisites.** Use a private canonical local root under the backup UID, mode 0700, no symlink routing, functional Linux advisory locks, /proc/self/fd, directory sync and same-filesystem no-overwrite rename. Check mount identity independently. Upgrade all cooperating jobs together. A root with unsafe permissions or unavailable semantics can now reject publication. No automatic permission changes. The inspect operation is additive.

## 17. Known limitations

Lock deadlines bound contention retries only. Kernel I/O and database commands have separate timing behavior. PID observations cannot decide safe deletion. A hung live process retains its lock. No automatic quarantine clearing, external ledger, trusted mount detection, distributed lock or hardware durability guarantee is provided. Authentication depends on the existing trusted root and key custody model.

## 18. Remaining risks

Three full digest passes on old eligible bundles increase I/O. For N names and K actual claims, repeated duplicate scans can cost O(N × K) in addition to hashing. Busy roots may delay expiry, and retained remnants consume capacity. Monitor skipped candidates and space. A partial unlink cannot be rolled back. Manual recovery needs an independent backup and trusted records. Hostile same-UID changes, network filesystems and direct administrative mutation remain outside the coordination guarantee.

## 19. Safety verification

Authorized checkout /home/swordrookie/projects/api_sandbox_links/api-sandbox-links-dnsexit-work on remediation/audit-hardening at e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5. Initial tracked modifications were docs/RUNBOOK.md and scripts/backup_db.sh. The wrapper was left untouched. The previous helper and backup suite were untracked and edited in place. The existing restore suite, wrappers, Compose definitions, prune script and eight prior reports were preserved. No staging, commits, pushes, branch changes, protected checkout operations or real retention sweeps.

Protected SHA-256 values

- docs/audit/REMEDIATION_PLAN.md — cb78487675d7b7ceac62e01993a714aafcb73a40a11cec4801b3d255141e484b
- traefik/dynamic.test.yml — 1dab268026e6f47bff2021f639d6c8561e8aa16175a448369303abe5f824ffba

Container IDs, states and names matched the starting digest 78ce66f87172d39127e7a0b37201e924e9cfb9328b7e404720386d5a3ec6c348 after excluding only the new stopped R3 fixture a978ff810dc4. All 14 pre-existing stopped REL-09 fixtures remained. Image IDs, volume names and network IDs matched. No pre-existing resource was stopped or removed. No actual backup root, production database, approval or authentication key was used.

## 20. Recommended independent verification scope

Perform a separate read-only R3 review. Prioritize cross-process lock lifetime, identity rechecks around rename and unlink, post-crash visibility, the filesystem-specific sync ordering and unchanged version 2 approval enforcement. Repeat synthetic termination and contention tests on the intended filesystem class. Do not infer power-loss resilience solely from SIGKILL. R4 and overall closure were not started.
