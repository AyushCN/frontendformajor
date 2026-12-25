# REL-09 independent retention review

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


**Phase 1B.1-R1V · 22 December 2026**

## 1. Executive verdict

**R1 — PASS WITH CONDITIONS. Overall REL-09 — PARTIALLY RESOLVED.**

The original manual-copy selection and malformed-manifest interruption cases are addressed. With a stable, privately controlled Linux backup root, trusted publisher tools, a protected local key and no concurrent mutation, the reviewed code rejected the invalid samples and selected eligible controls. This establishes retention eligibility at check time. It does not certify crash durability, successful PostgreSQL recovery, safety against a writer controlling the root, or exclusive access during deletion.

**Scope and evidence.** B denotes `scripts/postgres_backup.py` and T denotes `scripts/test_backup_db.py`. Reviewed both entry scripts, the three prior REL-09 reports, the runbook, the rotation caller, relevant Compose definitions and the BuildKit lookup. No live backup, restore, database, service or application operation was performed. All dynamic checks used temporary synthetic fixtures, an alternate synthetic key filename, a mocked archive verifier and a deletion recorder where retention was exercised. No actual retention key was read or changed. The only new repository file is this report.

## 2. Findings and severity

Severity describes consequences under the stated conditions. These review labels do not renumber or close the original Medium finding.

| Item | Severity | Assessment and evidence |
|---|---|---|
| Trust in the destination is an operational prerequisite | High if the root is untrusted | B:141–186,338–342. The resolved root and its ancestors are trusted. A matching file mode and UID do not establish a trusted path. No actual deployment permissions were inspected. |
| Validation and removal are separate operations | High potential consequence, deferred | B:272–306. Path checks, reads and recursive removal do not share an exclusive claim. No unintended removal was executed or observed. |
| Missing key can silently start another key generation | Medium | B:159–176,258,285–296. Existing signatures cease to qualify. A later publisher can initialize a new key with no explicit rotation record. Preservation is safe for deletion but can lead to unbounded storage growth. |
| Operator instructions omit R1 prerequisites | Medium | docs/RUNBOOK.md:195 versus B:124–176,201–246. The runbook still describes age, two members and source matching without the key, inode binding, second timestamp or Linux no-replace requirement. |
| Some regression claims are stronger than the assertions | Low | T:178–210,248–298. Several changed fixtures have stale signatures, so rejection alone cannot isolate the validation rule. First-key contention and wrong-key coverage were supplied by this review, not the persistent suite. |

## 3. Manifest validation

- **Discovery and identity.** B:124–129,201–218,272–282,340–342. Publication uses 16 random bytes encoded as 32 lowercase hex digits. A full name match requires the exact UTC stamp and ID. Both must agree with the manifest. Calendar parsing, UTC assignment, round-trip formatting and exclusion of future timestamps are present. Duplicate IDs among canonical names suppress the whole group, including otherwise valid members. This is per-scan ambiguity handling, not a global uniqueness registry.
- **Schema.** B:189–246. Metadata is positive length, at most 16 KiB at initial stat, strict UTF-8, one object, exactly the twelve declared keys, and duplicate keys rejected through the JSON object hook. Version is integer 1. Size and PostgreSQL major exclude booleans. The major must match the positive major parsed from pg_dump output. This is tool consistency, not an allowlist of supported server releases. Revision is null or 40/64 lowercase hex digits.
- **Source.** B:219–234,309–331. Full equality with the configured job precedes mode-specific checks. URL mode checks environment, database, host and port 1–65535. Compose mode checks project, declared environment and its service. These identify the configured source, not an immutable database cluster. A direct environment string is an operator label. The same Compose project on two daemon contexts is not distinguished by the manifest.
- **Filesystem.** B:141–146,205–215,235–245. The effective UID must own a real 0700 directory and single-link 0600 regular members. Exactly metadata.json and database.dump are permitted. Extra members, symlinks, hard-linked files, directories and FIFOs fail the static checks. The fixed archive path comes from code. The manifest cannot direct reads to another filename. No claim is made about concurrent path changes.
- **Integrity.** B:107–119,179–186,240–268. Size must equal the positive on-disk size. Digest and tag must each be 64 lowercase hex digits. A constant-time tag comparison covers the normalized manifest except the tag, plus device and directory inode. SHA-256 is recomputed from the archive. Retention relies on the publisher's earlier decode and the authenticated digest. It does not rerun the decode or independently establish logical restorability. A copied directory on a new inode failed the fixture test.
- **Limits.** The ID and timestamp establish consistency, not independent origin. The MAC covers parsed values rather than byte-for-byte JSON formatting. No incomplete or fabricated sample reached the deletion recorder under the tested assumptions. That observation is not proof against a compromised publisher, key compromise, inode reuse or races.

## 4. HMAC key lifecycle

| Question | Review result |
|---|---|
| Initialization and atomicity | B:159–172. An absent key is generated only with a staging argument, using 32 random bytes, exclusive creation in the private stage, flush, file fsync and atomic no-replace rename. A collision loser discards its private candidate and reads the installed winner. The existence check alone is not the guarantee. |
| Multiple publishers | Four eight-thread trials and one six-process trial synchronized initial absence decisions. Every participant in each trial read the same installed synthetic key. This tests one local filesystem under stable ownership, not distributed filesystems or later replacement. |
| File checks | B:141–146,173–176,379–383. The CLI uses umask 077. Both new and existing keys must pass regular-file, link count, UID, 0600 mode and 32-byte checks. Synthetic symlink, hard link, short and 0644 keys all preserved the candidate. Other-UID behavior was inspected only. |
| Redirection and replacement | B:162–175,338. Stable key symlinks are rejected. The configured root is resolved through symlinks. Stat and read are separate pathname operations. No root ownership, ancestor trust or independent key identity is pinned. |
| Loss and rotation | Retention alone did not recreate a missing synthetic key. A different valid-length key caused zero selection. Initialization after loss produced a different synthetic key and preserved the earlier fixture. The R1 implementation report documents loss consequences, but there is no formal rotation procedure, generation identifier or overlapping verification window. |
| Archives and diagnostics | B:258–269,291–296,344–356. The installed key lives outside the two-member bundle. A temporary candidate may exist in the private stage before installation. No key bytes enter the manifest, pg_dump arguments or normal diagnostics. Protect the local key and avoid exporting the entire backup root as a bundle. No real archive or deployment logs were inspected. |

**Actual boundary.** The key provides local authentication against changes by parties unable to sign or control the publisher's trusted state. An actor controlling both the root and key can replace authentication state and manifests. A writer with only a different UID may fail the ownership checks, but directory write control alone can still disrupt availability. Do not rely on the MAC as an independent authority for a root writable by untrusted parties. The file checks cannot establish whether a valid-length key was originally generated by this installation.

## 5. Atomic publication

B:149–156,249–269,338–352 uses a private stage beneath the final parent, exclusive dump and manifest creation, file fsync, archive decode, staged validation, then libc renameat2 with AT_FDCWD and RENAME_NOREPLACE. The destination is never intentionally replaced, including an empty directory. Normal CLI construction provides same-parent paths. The helper checks parent equality and stage prefix. Filesystem enforcement remains necessary.

The real local collision tests preserved an occupied bundle and an empty destination. In a separate mocked libc check, EXDEV, EINVAL, EOPNOTSUPP and ENOSYS all propagated as failures, with no fallback move. Unsupported storage and actual cross-mount behavior were not physically tested. A missing libc symbol reaches the CLI error handler. See [Linux rename semantics](https://man7.org/linux/man-pages/man2/rename.2.html).

Hidden stages cannot match discovery. Because the signature is generated before the final rename, it attests publisher-prepared contents and directory identity, not an independent ledger of successful publication. Quarantine interrupted stages and do not manually promote them. Ordinary exceptions reach the stage cleanup in the CLI. Forced termination can leave a hidden stage or a newly installed key. A post-rename interruption may leave a published bundle without a success message.

**Durability.** File fsync is present for key, archive and manifest. The staging and destination directories are not synced. The documented guarantee of atomic namespace visibility does not require a power-loss guarantee. For durable acknowledgement, establish and test a directory-sync protocol for key installation, staged entries and final rename, including the parent of a newly created root when applicable. File fsync alone does not establish persistence of directory entries. See [Linux fsync semantics](https://man7.org/linux/man-pages/man2/fsync.2.html). No crash test was run.

## 6. Retention deletion safety

B:272–306 separates canonical discovery from per-candidate validation. The default remains 14 days at B:312. Zero disables expiry. Both directory mtime and authenticated creation time must be strictly older than the cutoff. Fresh candidates skip early. Legacy SQL gzip files, old bundle names and hidden stages are excluded. Unversioned metadata under a canonical name fails schema validation.

The second eligibility call repeats key, filesystem, source, timestamp, tag, size and digest checks and must return the first token. Injected failures at either check preserved the affected fixture, while an independent good fixture still qualified. A simulated changed second token produced no removal request. The recorder replaced recursive removal throughout the sweeps.

Per-candidate filesystem and parsing exceptions at B:292 yield a bounded name and fixed reason or exception class. Malformed JSON did not stop the valid control. Unreadable root enumeration or a removal failure can terminate the overall sweep. B:353–356 reports a retention failure after publication. A real recursive removal is not transactional. Partial deletion on actual I/O failure remains possible and was not exercised.

## 7. Test quality and independent checks

**Executed with exit 0.** Bash syntax for both wrappers, in-memory Python compilation and git diff --check. A Python -B harness ran eight of nine RetentionTests with subprocess execution blocked, the key filename redirected to a synthetic name and the existing recorder retained. All eight passed. Temporary test data alone was used. No real archive or backup destination was opened. The CLI test was inspected, not run, because it calls the backup entry point. No Docker integration, live backup, restore, pruning or real retention removal was run.

| Evidence | What it proves and what it does not |
|---|---|
| T:72–116,156–177 | Exact multiset of recorder arguments and before/after snapshots are strong assertions. Snapshot includes inode, mode, mtime, symlink target or file digest. Valid controls prevent an always-skip implementation from passing. Archive decode is mocked. |
| T:178–210 | Missing fields, bad JSON, versions, times, source changes and tag edits are rejected alongside a good control. A stale tag alone could explain many rejections. The duplicate-key sample also lacks required fields. The test does not isolate every rule. |
| T:212–277 | Exercises missing and special files, permissions, same-length corruption, manual names, copied directories, recomputed checksums with unchanged tag and duplicate IDs. The staging-only test uses a renamed directory. It does not simulate sudden termination. |
| T:279–298 | Explicit first- and second-call exceptions test revalidation and isolation. Missing key is covered. No valid but incorrect key, actual directory replacement or simultaneous reader is used in this test. |
| T:300–319 | Real name collisions and injected validation failure. Checks existing snapshots and absence of the failed final target. Direct helper calls do not verify CLI finally cleanup. |
| T:124–154,403–405 | The stub CLI test checks bad key permissions and unchanged files. Its retention path is disabled in the child. The optional Docker test launches concurrent jobs but does not force a first-key race or assert all tags use the installed key. Neither was executed in this review. |

Additional review-only probes passed for wrong and missing key, replacement generation after loss, key links and modes, changed second validation token, four synchronized thread races, one six-process race and four injected rename failures. These probes are not committed regression tests. No key values were printed.

## 8. Remaining TOCTOU limitations

Discovery is a point-in-time grouping. Duplicate membership is not recalculated on the second check. Files are reopened by path between checks. The second validation and recursive removal do not form a transaction. A reader can still lose access, a new member may appear, or another sweeper can retire the same directory. Treat the root as exclusive to trusted operators and avoid overlapping retention and recovery until coordination is separately addressed. No locking change was made.

## 9. Compatibility

The shell entry points continue to delegate to Python. B:360–376 still uses the recorded SHA-256 during restore without enforcing R1 provenance. That separate work remains pending. Legacy bundles are preserved, not automatically upgraded. Changed device, inode, UID, permissions or unavailable key can indefinitely prevent expiry. Linux libc, suitable filesystem semantics and stable mount identity are operational requirements.

Dev and production still select postgres, QA selects qa_postgres. The rotation caller at scripts/rotate_encryption_key.sh:18–29 still depends on an exported connection setting. No new conclusion about live PostgreSQL compatibility follows from the fixture tests. The original implementation report's restoration evidence predates this manifest change.

## 10. BuildKit discrepancy

scripts/prune_disk.sh:21–25 still looks for a literal buildkit container and suppresses failure. docker-compose.dev.yml:80–82 and docker-compose.prod.yml:80–82 specify sandbox-platform-buildkit. docker-compose.qa.yml:103–105 specifies api-sandbox-qa-buildkit with service qa_buildkit. Keep this outstanding under REL-09 for separately authorized work.

## 11. Recommended actions

1. Verify destination ownership, trustworthy ancestors, effective UID, stable device/inode behavior and no-replace support before enabling expiry on each deployment.
2. Document local key custody, loss detection, generation transitions and treatment of preserved copies. Alert on unexpected key initialization and repeated skipped candidates without logging secrets.
3. Preserve the additional synthetic probes as future regression tests. Isolate each schema rule with otherwise valid fixtures, independently check signature serialization and verify staged interruption and CLI cleanup.
4. Keep restore provenance, reader coordination and BuildKit discovery in their separate scopes. Require a dedicated durability test only if a power-loss guarantee is added.

## 12. R1 acceptance and disposition

| Criterion | Assessment |
|---|---|
| Ordinary fabricated, incomplete, corrupted, copied and ambiguous candidates | PASS in synthetic tests within the stated trust boundary |
| Staging and legacy preservation, valid aged selection, malformed isolation | PASS |
| Fresh key initialization and concurrent winner agreement | PASS on the tested local filesystem |
| No-overwrite atomic publication | PASS WITH CONDITIONS for supported Linux filesystems |
| No invalid deletion requests | PASS for recorded scenarios. No assertion of race freedom |
| Live recovery, independent provenance and power-loss durability | Not tested or claimed in R1 |
| R1 recommendation | **PASS WITH CONDITIONS** |
| Original REL-09 recommendation | **PARTIALLY RESOLVED**. Keep the original register entry open pending the outstanding work |

## 13. Repository and Docker safety

Authorized directory and Git root `/home/swordrookie/projects/api_sandbox_links/api-sandbox-links-dnsexit-work`. Branch `remediation/audit-hardening`, HEAD `e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5`. Initial changes matched R1. Existing tracked changes are docs/RUNBOOK.md and scripts/backup_db.sh. The only R1V addition is this unstaged report. No staging, commits, pushes, branch changes or protected-original operations.

| Unchanged file | SHA-256 |
|---|---|
| docs/audit/REMEDIATION_PLAN.md | cb78487675d7b7ceac62e01993a714aafcb73a40a11cec4801b3d255141e484b |
| docs/audit/REL-09_REVIEW_REPORT.md | 4fc47b25d1a9f5bb56f52a5174bf9217fa0925f886b45c11aee0bbe3144906e1 |
| docs/audit/REL-09_IMPLEMENTATION_REPORT.md | 8cec8ecabb69ab27170dfe8b66c8f383e5f5f790e13abfea810fea2de0e04451 |
| traefik/dynamic.test.yml | 1dab268026e6f47bff2021f639d6c8561e8aa16175a448369303abe5f824ffba |
| scripts/postgres_backup.py | 975eb9a0c0b5056d02c7514c486795df96638eac70d5784967de3a65e7e2cc6e |
| scripts/test_backup_db.py | a97faced2b14b84e77661be367992e160cbaf68f75071e6754fce6a6cc7323f6 |
| docs/audit/REL-09_RETENTION_IMPLEMENTATION_REPORT.md | 2a3e2e29c3bff90d2cb5072034a4f3d195900bd597560267f0b33dad0249c5fe |

Read-only inventories before and after investigation matched for container IDs and states, image IDs and tags, volume names and network IDs. All seven REL-09 fixture IDs remained exited. These snapshots establish observed inventory equality, not continuous daemon monitoring. No Docker resources were changed. The protected original was not inspected.
