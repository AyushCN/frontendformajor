# REL-09 R2CV independent restore approval review

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


23 December 2026 · API Sandbox Links

## 1. Executive verdict

**R2C PASS WITH CONDITIONS. R2V-01 resolved. Close R2 and proceed to R3 when authorized.** A valid second signature no longer permits different content under the original approval. This conclusion assumes an independently trusted approval digest, trusted signing generation, trusted job and tools, a stable target endpoint and an original version 1 bundle. Approval publication alone does not establish restorability.

Reviewed scripts/postgres_backup.py (B), scripts/restore_db.sh, scripts/test_backup_db.py (T), scripts/test_restore_db.py (R), docs/RUNBOOK.md and all seven earlier REL-09 reports. R2V and R2C had conversational results only. The older R2 implementation report describes the superseded plan. No new implementation was made.

### Findings

| ID and severity | Affected location | Evidence and verification method | Impact | Recommended action |
|---|---|---|---|---|
| R2CV-01 Low, confirmed publication validation gap | B448–492 parse_approval and publish_restore_plan, B507–519 restore_plan | Published a private synthetic plan with an unsupported sslmode. Publication succeeded. Even with its correct digest, restore rejected it with zero client calls. | An unusable approval can occupy its no-overwrite path and delay recovery. No restore bypass observed. | In routine maintenance, share static target syntax and TLS checks with publication. Until then, check the reviewed target fields before publishing. |
| R2CV-02 Medium, operational trust condition | B495–524 restore_plan, docs/RUNBOOK.md 235–259 | Replaced a synthetic plan and matched the URL. The original digest rejected it. Supplying the replacement digest as well allowed that new destination with mocked clients. | A party controlling plan and job inputs can redefine approval for an authenticated artifact. A digest alone cannot prove human authorization. | Protect the approval record and execution environment independently of plan storage. Verify the source of the digest and restrict who can change job inputs. |
| R2CV-03 Low, confirmed metadata exposure | B520–522, 644–647 CLI, docs/RUNBOOK.md 257 | Traced production authorization through argv. It includes the cluster ID, target database, bundle basename and plan digest. | Process listings and shell history can reveal operational identifiers. This argument contains no signing key or database password and is reusable. | Restrict job logs and process visibility. Treat the argument as explicit intent, never as a secret authorization credential. |
| R2CV-04 Medium, residual operational risk | B527–557 snapshot_archive, B598–631 restore | Descriptor inspection confirmed a private open writable snapshot. Cluster checks and replay use different connections. No file seals or session-wide target lock were observed. | A compromised execution account or changing endpoint lies outside the verified guarantee. No wrong-target replay or snapshot substitution was observed. | Keep the account and binaries trusted, prevent concurrent administrative changes, and require a stable, directly addressed primary throughout recovery. |

## 2. R2V-01 resolution

The root cause was approval by name and source without independent content commitments. I generated two signed alternatives with different bytes under the same synthetic signing key, ID, name, path, device, inode and source. One preserved the original length. Both passed validate_bundle. Both then failed with the approved-artifact mismatch before any PostgreSQL command. The live fixture also passed full manifest verification on the replacement dump before the CLI rejected it. Positive controls restored the approved direct and Compose artifacts.

## 3. Approval contract

B265–311 validates version 1, the exact two members, private files, UTC and ID, source structure, tool and format, sizes, digest encoding and directory-bound HMAC. The restore branch validates the captured source structure first. Independent equality with the plan follows at B505–506.

B448–475 requires an exact version 2 top-level set and mode-specific source and target sets. The ID matches the basename suffix. B501–506 compares the actual basename, manifest ID, resolved absolute directory string, device, inode, exact manifest digest, snapshot digest and byte count. Version, device, inode and size reject booleans. The two content digests require 64 lowercase hex digits. B507–524 compares approved host, explicit port, role, database and effective sslmode. Non-loopback requires verify-full. Source and target environment must agree. The live cluster query checks PostgreSQL 16, cluster_name, system_identifier, database, effective role and primary status. Production alone requires the exact system ID/database/basename/plan digest argument. Both CLI forms call the same restore function.

The plan and manifest are hashed as literal bytes. JSON uses UTF-8 with duplicate-key rejection at every level. Even trailing whitespace changes approval. HMAC uses the separate existing normalized manifest representation. Missing, extra and malformed fields cannot be silently filled from another source. URL spellings resolving to the same approved values are equivalent, including omitted sslmode and explicit prefer. Credentials are outside artifact identity.

## 4. Independent digest trust

B496–499 reads RESTORE_PLAN_SHA256 from the process environment only. No sidecar lookup or automatic recomputation of an expected value exists. Missing, blank and stale values failed. DATABASE_URL and ambient PG variables did not substitute for approval. The helper computes the observed digest and compares against the supplied value. It cannot attest how the operator acquired it. The signing key beside the external plan authenticates the publisher. The digest binds plan bytes. The independent approval process authorizes the operation. These are distinct guarantees. The fixture generator intentionally derives expectations from synthetic files and is unsuitable as an operational approval authority.

## 5. Exact archive binding

B527–557 captures metadata once, verifies its HMAC, streams the regular dump through SHA-256, rejects short or extra bytes and rereads the entire private snapshot. The plan comparison uses the readback hash and byte count. The manifest digest includes the signature and original formatting. The approved path and inode prevent silent movement even if all file bytes survive. A new location needs review and may invalidate the original HMAC.

## 6. Snapshot and timing

At B605–628 a single TemporaryFile survives listing, full offline decode and replay. In an instrumented run all three client boundaries received the same object with matching digest, effective UID ownership, mode 0600 and zero links. It was closed on return. The pathname is never reopened for replay. A synchronized writer changed the unread part of a two MiB synthetic dump after the first block and capture rejected it. A manifest changed after capture did not redirect the current approval. The next attempt rejected the new bytes. R141–175 and R335–348 cover snapshot write corruption, post-validation plan replacement and original dump replacement.

These tests establish snapshot consistency under ordinary pathname changes. They do not establish immutable storage, complete race protection or uninterrupted access during retention.

## 7. Atomic approval publication

B150–158 and B479–492 stage privately under the destination parent, create exclusively, enforce 0600, flush and fsync, then use Linux renameat2 with RENAME_NOREPLACE. R200–231 forces four threads to meet at rename and injects an interrupted file sync. My additional six-process barrier produced one matching winner and five FileExistsError exits. No staging entries remained. A subsequent collision and symlink destination left the winner intact. Unsupported rename cannot fall back to replacement. Power failure and forced termination were not simulated. Directory durability is not guaranteed.

## 8. Reuse and replay

An approval can be reused for the same approved bytes, logical and physical identity, destination and policy. R96–111 verified two successful mocked runs. Actual occupied names were rejected. The catalog check and createdb prevent an ordinary second creation. The approval has no nonce, expiration, consumption ledger or binding to a future database instance. Reuse can become possible again if the approved database name becomes free. Production confirmation is bound to the digest but is not single-use.

## 9. Filesystem safety

B142–147 and B432–445 enforce private regular files, one link, same owner, bounds, no-follow opens, descriptor/path agreement and stable change time for the plan, key and manifest. B598–605 requires resolved absolute paths and an external plan. B531–546 also checks archive descriptor type, size and identity. R177–199 exercises unsafe approval modes, symlinks, hard links, FIFO, duplicates and truncation. R255–271 exercises invalid keys and unsafe archive members. Trusted ancestor directories and mount stability remain necessary. No actual backup or key was inspected.

## 10. Regression and integration evidence

All commands below exited 0. Counts overlap.

- `python3 -B scripts/test_restore_db.py` — 15 passed.
- `python3 -B -m unittest discover -s scripts -p test_backup_db.py -k test_key_` — 10 passed.
- `python3 -B scripts/test_backup_db.py --retention` — 19 passed.
- `python3 -B scripts/test_backup_db.py` — 19 passed plus offline CLI assertions.
- `bash -n scripts/restore_db.sh && bash -n scripts/backup_db.sh` — both wrappers parsed.
- `git diff --check` — tracked whitespace check passed.

The disposable integration command also exited 0.

```bash
python3 -B - <<'PY'
import sys,tempfile
from pathlib import Path
sys.path.insert(0,"scripts")
import test_backup_db as t
with tempfile.TemporaryDirectory(prefix="r2cv-") as d:
    t.integration(Path(d),"dev")
PY
```

T506–678 used a random new project, temporary definitions, loopback ephemeral port, PostgreSQL 16 Alpine clients and tmpfs data. Both URL and Compose restored seven ordered rows, owner and hstore extension. The substituted dump, wrong source, wrong cluster, malformed metadata, incompatible signed major and changed archive left no named target in the catalog. Repeated occupied names failed and the unrelated sentinel remained 42. The intentionally missing owner case was a post-authorization replay failure with a new database and no restored records table. No live production or QA cluster was accessed. QA and prod policy checks here were synthetic offline tests.

R66–90 records commands, limits preflight rejects to inspection and read-only SQL, and checks the archive bytes. Some negatives accept broad exception types. A changed manifest can trigger digest rejection before the specific source check. Separate probes independently pinned changed source fields and observed source mismatch. The live test checks catalog effects rather than tracing every process. I supplemented it with recorded client boundaries and specific expected error reasons.

Three additional in-memory Python -B harnesses exited 0. They covered 57 independently pinned malformed or mismatched plans with zero client calls (all missing and null direct-plan fields, nested duplicates, wrong path and identifiers, invalid digests and types), six-process publication, snapshot descriptors, original approval substitution, independent source and digest controls, runbook parsing and controlled mid-capture changes. Only synthetic temporary data was used.

## 11. Documentation

docs/RUNBOOK.md 211–263 explains migration, exact hashing, external escrow, generation checks, independent digest supply, directory restrictions, production argument, reuse and recovery. The JSON example passed parse_approval. The approval command outputs a digest for separate recording. The restore block assumes secure environment provisioning. The job must retain trusted publication-time file identities and hashes separately. No automatic independent inventory was verified. Formatting or location changes require review. Never refresh an expected digest from rejected input.

## 12. Remaining risks

The findings above are nonblocking under the documented trust model. Live remote TLS, cloned clusters, crash durability and hostile same-account processes were not tested. The archive must come from a trusted publisher. Successful validation alone does not guarantee SQL replay or application readiness.

## 13. R2C acceptance and safety

**PASS WITH CONDITIONS.** The original defect is resolved, unsafe plans fail closed at restore, the checked snapshot is reused and both supported modes passed live disposable recovery. No additional R2 correction is required to establish exact binding. The small publication validation improvement can be handled separately.

Authorized root /home/swordrookie/projects/api_sandbox_links/api-sandbox-links-dnsexit-work, branch remediation/audit-hardening, HEAD e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5. The initial two tracked modifications and existing untracked files were preserved. This report is the only review addition. No staging, commits, pushes, protected checkout access or operations on existing databases, approvals, bundles or keys.

Protected SHA-256 values

- docs/audit/REMEDIATION_PLAN.md — cb78487675d7b7ceac62e01993a714aafcb73a40a11cec4801b3d255141e484b
- traefik/dynamic.test.yml — 1dab268026e6f47bff2021f639d6c8561e8aa16175a448369303abe5f824ffba

The original Docker container ID/state/name inventory matched after excluding the new stopped fixture 50df4abb3cf2. The 13 earlier stopped REL-09 fixtures were preserved. Volume names, network IDs and image IDs matched the start of this review. No existing resources were removed.

## 14. Overall REL-09 disposition

**PARTIALLY RESOLVED.** Close R2 and proceed to R3 under separate authorization. Retention coordination and the BuildKit maintenance service discrepancy remain outstanding. Neither phase was started.
