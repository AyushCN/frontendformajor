# REL-09 independent implementation review

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


**Phase 1B.1-R · 22 December 2026 · OPEN**

**Original finding (Medium)** — Backup and maintenance scripts disagree with production service names.

Both backup paths have credible evidence of successful recovery in the synthetic tests. The implementation still permits an unrelated manually retained copy to qualify for automatic deletion, and restore does not verify the claimed source against the archive. The original BuildKit discrepancy is also outstanding. The database scope needs additional work before PARTIALLY RESOLVED is justified.

## 1. Review scope

Reviewed scripts/backup_db.sh, scripts/restore_db.sh, scripts/postgres_backup.py (B below), scripts/test_backup_db.py (T), docs/RUNBOOK.md:170–205, docs/audit/REL-09_IMPLEMENTATION_REPORT.md, docs/audit/REMEDIATION_PLAN.md:54,290–298, all three Compose configurations and the affected maintenance lookup. The earlier implementation report records a run, not an independently retained set of archives.

Performed Git and checksum comparisons, Bash syntax checks, in-memory Python compilation, Compose service listing, read-only Docker inspection, deterministic result reconstruction and in-memory tests of selection and validation. No real backup, restore, container launch, data query, deletion or cleanup. The test entry point creates and cleans fixtures even in offline mode, so it was inspected rather than invoked. No claim of a new end-to-end run.

## 2. Repository identity

- Authorized physical directory and Git root both `/home/swordrookie/projects/api_sandbox_links/api-sandbox-links-dnsexit-work`
- Branch `remediation/audit-hardening`
- Initial and final HEAD `e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5`
- The implementation is unstaged and partly untracked. HEAD alone cannot reproduce it. The protected original was not accessed.
- Reviewed B SHA-256 `113320a55562d5eb47c25c88f82c1a1aa3e4f58220ae25c7c608cc2f182e0ff5`
- Reviewed T SHA-256 `e9dc4096ba0315d70f366760c48cdb6dd9eb1fb0ff0b8ecb60da2a4b15a68bb2`

## 3. Independent findings on database identity

**Direct URL (B:37–62,133–155,207–220).** One TCP endpoint, user and explicit database are required. Database names are restricted before use. The parser rejects multiple hosts, fragments and query options other than a single supported sslmode. It clears inherited PG settings. Synthetic parser checks rejected additional host and port options, a host list and an invalid SSL mode. A synthetic explicit host and database without a port resolved to 5432 despite inherited PG settings. Empty DATABASE_URL and URL plus project fail. There is no retry against another service.

BACKUP_ENV is only a label in URL mode. A dev label with an omitted loopback port can point at production's 5432 instead of dev's 5434 if credentials permit. The mode does not recognize that operator error. A valid URL is the authority, not an independent environment check. Record the endpoint separately and require an expected identity for jobs that need a deployment guarantee.

**Compose (B:16–17,74–100,145–152).** The script chooses the file and expected service, validates the rendered database and role, requires exactly one running ID, checks project, service and absolute config-file labels, then pins commands to that ID. It compares the live container environment and uses the local socket, port 5432 and explicit role and database. A missing project or service and a cross-file mismatch fail. Dev and prod share a service and default database but have separate file labels. QA uses qa_postgres. This establishes the intended single-file Compose association. It does not attest the Docker daemon, cluster, volume identity or complete configuration contents. The same project and paths on different Docker contexts can yield identical source metadata.

## 4. Security review

- Both shell wrappers (lines 1–4) exec Python with the operation and positional arguments. Documented invocations use environment-provided URLs. The dump and replay command arguments contain no URL password. Configuration and error paths at B:27–34,54–60,80–85,210–222 suppress raw child errors, remove URL variables before child execution and use fixed messages. No live credentials were printed.
- PGPASSWORD goes to connection subprocesses if supplied. Other non-PG variables are copied. Docker and Git commands can inherit unrelated exported settings. Full Compose JSON in process memory can contain interpolated private values. Restrict the job environment and process visibility. Prefer an isolated service account and protected default password file. [PostgreSQL environment guidance](https://www.postgresql.org/docs/16/libpq-envars.html).
- Metadata contains endpoint or project, database, label, time, format, tool, revision and digest. No password serialization was found. Database contents can themselves be confidential. Do not treat compression as encryption.
- T:16,22–28,40–57,145–152 tests for the exact generated credential in captured output and metadata, including an intentionally noisy failure stub. It does not inspect all process arguments, transformed values, daemon logs, arbitrary exceptions or archived database contents. Only field presence was inspected in Docker. All seven stopped containers retain a password environment field for synthetic tests. Restrict inventory access and do not publish raw inspect output.

## 5. Archive integrity

B:103–115,162–180,208. A 077 mask and mkdtemp give private staging (normally 0700, files 0600). Existing parent permissions are not tightened. The dump uses exclusive creation, custom compression level 6 and fsync. pg_restore decodes to a discard sink before SHA-256 is computed and the metadata is written. The nonempty bundle is published by same-parent rename. Distinct staging names and nonempty destination directories protect completed bundles against ordinary simultaneous writers. Fresh and hidden staging paths cannot qualify under normal positive retention. Metadata and parent directory sync are absent, so power-loss durability is not proven by atomic visibility.

A damaged archive with an unchanged digest is rejected. Decode is useful structural validation but cannot establish source completeness or all SQL replay semantics. The hash covers the dump bytes only. B:193–201 reads only the digest from metadata and reopens the path for verification and replay. A fully mocked restore with a matching digest result and only an unrelated source claim reached the simulated create and replay calls. No external command ran. There is no mandatory manifest schema, archive database-name comparison, independent source assertion or stable open file across those checks. Test an altered source field with unchanged valid dump bytes. Require rejection before creation. Use trusted storage and authenticated manifests when provenance is required.

## 6. Restore safety

B:188–204 checks the target URI and restricted database name, checks digest and client major, decodes the archive and requires successful createdb from template0 before invoking pg_restore with single transaction and exit on error. There is no drop, clean or overwrite option. With a stable endpoint and name, an existing application database causes creation to fail and replay is not entered. The target is operator-selected. Creation and replay use separate connections, so stable routing and exclusive administration of the destination are assumptions. No existing-database overwrite was observed or established.

Creation is outside the restore transaction. A replay failure can leave a new empty database. The test checks absence of one table after failure, not every object. Archive owner and ACL statements are enabled. Existing roles, extension packages and privileges are prerequisites. The database creator owns the database itself. The test checks one table owner and extension presence, not database ownership, grants, schema owner or extension version. See [createdb](https://www.postgresql.org/docs/16/app-createdb.html) and [pg_restore](https://www.postgresql.org/docs/16/app-pgrestore.html).

## 7. Retention review

B:118–130,162–184. Zero days disables expiry. Positive retention uses directory mtime. Regular legacy SQL gzip archives, extra files and static symlinks at the candidate or member level are skipped. The configured root is resolved, including symlinks, so it must be a private, trusted destination.

In-memory simulation used fake paths and replaced the removal function with a call recorder. **No filesystem deletion was invoked.**

| Synthetic candidate | Selections |
|---|---:|
| Old manually named db_backup_manual_copy, two regular members, matching source only, no timestamp, format or digest | 1 |
| Bundle symlink | 0 |
| Dump symlink | 0 |
| Different source | 0 |
| Fresh directory | 0 |

A directory prefix, the two filenames and one source field are insufficient evidence that a bundle is managed by this job. An operator's aged manual copy can be selected. The code does not verify a complete generated name, manifest or archive checksum before retirement. It also does not coordinate concurrent sweeps with each other or with a reader of an older bundle. A retention run can remove an old bundle between the restore helper's separate opens. Concurrent sweepers can also report an error after successful publication. These interleavings are code-path risks, not observed data loss. Static symlink checks do not prove stability under concurrent changes. No symlink traversal was demonstrated.

## 8. Compatibility

| File and lines | Service | Container | Loopback port |
|---|---|---|---:|
| docker-compose.dev.yml:16–27 | postgres | sandbox-platform-db | 5434 |
| docker-compose.prod.yml:15–28 | postgres | sandbox-platform-db | 5432 |
| docker-compose.qa.yml:34–51 | qa_postgres | api-sandbox-qa-postgres | 5433 |

All three compose config --services queries confirmed the keys. QA still warns about its obsolete version field. The runbook accurately distinguishes the URL invocation from explicit project-based discovery and documents single-file constraints. Neither the former automatic daemon-wide fallback nor the old SQL gzip restore format is supported by the helper. Previous archives require a separate SQL restore procedure. The old rotation wrapper at scripts/rotate_encryption_key.sh:18–29 sources an environment file. An unexported shell assignment alone will not reach the backup child. Verify caller export behavior separately without running rotation.

The local pg_dump and pg_restore versions are 18.6. B:65–71,153–155,196–198 checks the URL dump tool against the source server and restore tool against the target maintenance server. It does not require version 16 universally or compare the archived tool version against the destination. Compose uses the in-container clients. The existing PostgreSQL 16 test uses matching container clients, not these installed 18.6 tools. Provide a matched tool set before operational use.

## 9. Test quality and independent evidence

T:61–89 verifies repository service keys and images, then substitutes a one-service synthetic configuration. T:91–141 uses a loopback fixture, schema, table, owner, hstore and a control database. It checks malformed and missing configuration, absent service, mismatched dev/prod file label, changed database and missing URL database. It does not boot a real stack or exercise every production setting, multiple running instances, daemon changes or wrong-project scenarios.

T:142–161 launches three concurrent jobs (URL, Compose, URL), checks distinct paths and the complete output directory set, recomputes each archive digest, then restores the first two bundles to different fresh names. T:189–191 repeats for dev, prod and QA. These are six independent target databases on three source clusters, not six clean-room clusters. Shared roles and extension packages simplify the restore. Ordered rows, count, owner and extension are directly compared. I reconstructed the exact query output independently from the seven generated rows and compared SHA-256 to the recorded report at lines 60–62.

| Stage | Reconstructed SHA-256 | Report |
|---|---|---|
| dev | `ee111eba141da41af9c690ef0096c9e5cd5e030d1a9c61a764afeca454706eeb` | Match |
| prod | `292c5e9a80beaa5a587ac7e8f59a779fb8d20221015c0fd77f0ff963a7dd191e` | Match |
| qa | `d0969c268b4df35a7270150cbfee6497bddf4a2058fc38df785db1e9ff2c4a89` | Match |

These deterministic hashes corroborate the expected data and earlier captured output. They do not independently prove which archive was used. T:162–176 checks limited-role failure, table rollback, a truncated file against its old digest, refusal of an existing database, sentinel preservation and source equivalence. The stub tests at T:32–57 exercise failed and invalid dumps. They do not test changed metadata alone, complete grant or index equivalence, occupied-name routing changes, concurrent retention, physical permissions, forced crashes or recovery onto an independently provisioned cluster. The implementation report's separate mocked expiry check is not in the current test script. The temporary test directories and stopped tmpfs data cannot provide fresh archive evidence.

## 10. Docker fixture inventory

Read-only docker ps and formatted docker inspect queries on 22 December 2026 found exactly seven matching containers. Each was exited with code 0. This is the server process exit status, not a test verdict. Stage was checked against the synthetic database marker and Compose configuration-file label. The last three by creation form a dev, prod, QA sequence. Earlier dev fixtures are consistent with the reported retries.

| Full container ID | Name | Stage | Created–finished UTC |
|---|---|---|---|
| `ea9f730da9ed0cc70efe29b51f01b7600f1a1efda3cab89f1c1e87e190668449` | `rel09_de00367486076727-qa_postgres-1` | qa | 09:10:37–09:10:55 |
| `eb3e832c9278a1327d476bc21ad868065b2301c3a3f9d8272e7c8e2678cbf731` | `rel09_a6f06c506baa3a09-postgres-1` | prod | 09:10:15–09:10:35 |
| `515a90e8a961e9197f0b5eb3f829fa3ef1a0ffbadf99f88bc7ea23b12b8b48df` | `rel09_388d10c230dbd310-postgres-1` | dev | 09:09:54–09:10:13 |
| `6a853c69093ace424b3b57e73f90c421f84023f68b3b2b7830817f2b2138183c` | `rel09_ce409881e529396a-postgres-1` | dev | 09:08:56–09:09:15 |
| `198c41354e4b5bdaee6c1a624c08cddf8ca5af4ea9d3eb65feddfe16499efd98` | `rel09_76a7b0e78977b70d-postgres-1` | dev | 09:08:29–09:08:34 |
| `984aa840de626a917fac3c922f7317eb18228148b5efdf81498560eca2efa555` | `rel09_f07893ad5e2b7eb7-postgres-1` | dev | 09:07:37–09:07:42 |
| `dcda6bf49c1f56d0fedd845127caed83eceead6a852a393a93ee746a6b639b9f` | `rel09_bd84beb242bacdc2-postgres-1` | dev | 09:06:47–09:06:53 |

All seven reference `postgres:16-alpine`, image ID `sha256:cf78e76683b9ca8c5733cbbdce6c9262b45b6767934dd0a95e671f9a0fc20685`. Each project is the rel09_ prefix and hexadecimal suffix before the first hyphen in the container name. Service labels are postgres for dev and prod and qa_postgres for QA.

- Each HostConfig.Tmpfs maps /var/lib/postgresql/data to default tmpfs options. Mounts was empty, HostConfig.Binds and HostConfig.Mounts were null. No persistent or anonymous database volume was attached. [Docker tmpfs](https://docs.docker.com/engine/storage/tmpfs/) is memory-backed and not retained after stop. This does not exclude swap, logs or Docker metadata.
- Every server used the existing bridge network `1dc18ca13abd0ccb1c94f4c44d3caab203c86b328abf727d96dfd9b53d3fdad1`, created before these runs. No volume or network was found by rel09_ name or by any of the seven Compose project labels. T:127–132 creates temporary clients using host networking and automatic removal. There is no evidence of a dedicated network or volume for the fixtures. Current inventory cannot prove absence of every past transient object.
- **Cleanup requires separate authorization.** Recheck these exact IDs, their labels, stopped state and absence of attached persistent storage. Retain necessary redacted evidence first. If approved, remove only those confirmed stopped containers. Do not restart them for recovery, remove the image or shared bridge, prune the daemon or select resources by prefix alone. No resource was changed.

## 11. Outstanding REL-09 subfinding — BuildKit maintenance

scripts/prune_disk.sh:21–25 searches for the literal container buildkit and suppresses command errors. docker-compose.dev.yml:80–82 and docker-compose.prod.yml:80–82 use service buildkit with container sandbox-platform-buildkit. docker-compose.qa.yml:103–105 uses qa_buildkit with api-sandbox-qa-buildkit. This remains **OPEN** under the original Medium finding.

Scope a separate maintenance change to verify project, configuration, expected service and single running identity, provide selection-only diagnostics and surface missing targets and failures. Test with a recording stub and disposable resources under separate authorization. Do not change pruning policy as part of backup review.

## 12. Confirmed defects and severity

Review priorities below describe individual consequences. The original finding remains Medium.

| Review item | Severity | Evidence and consequence |
|---|---|---|
| Retention eligibility is too broad | High | B:122–130. Mocked selection included a manually named, incomplete bundle. Potential irreversible loss of a retained copy. |
| Restore does not verify source metadata | Medium | B:193–201. An unchanged digest does not detect a different source label or missing manifest fields. Recovery provenance is unreliable. |
| No coordination of retirement with readers or peers | Medium | B:118–130,181–203. No shared claim or lock. Interruption or duplicate retirement is possible, with no observed incident. |
| BuildKit service lookup remains inconsistent | Medium | Section 11. Intended maintenance can be skipped silently. |

## 13. Recommended corrective actions

1. Before relying on automatic expiry, define a strict generated-bundle identity, require complete matching metadata, isolate manually retained copies and skip suspicious candidates with an explicit diagnostic. Test selection with a recorder, including aged manual copies and symlinks.
2. Coordinate retention with restores and parallel sweeps. Keep the verified archive stable through replay. Add barrier-controlled reader and sweeper tests including failure after publication.
3. Validate source fields against the archive and a separately specified expected recovery source. Keep destination name changes permissible. Add mislabeled manifest, environment mix-up, mixed-client and independent-cluster tests.
4. Preserve redacted run evidence, per-archive digests and assertion results before fixture disposal. Address the independent BuildKit subfinding in its own authorized change.

## 14. Final disposition

**OPEN.** Successful synthetic backup and fresh-database recovery are supported by the earlier run and current code. The remaining database retention and provenance issues prevent accepting the entire database path. BuildKit remains outstanding independently. No finding was closed and the plan was not modified.

## 15. Git safety and checksums

Initial and final protected SHA-256 values are identical.

| File | Before and after |
|---|---|
| docs/audit/REMEDIATION_PLAN.md | `cb78487675d7b7ceac62e01993a714aafcb73a40a11cec4801b3d255141e484b` |
| traefik/dynamic.test.yml | `1dab268026e6f47bff2021f639d6c8561e8aa16175a448369303abe5f824ffba` |

Final short status, with no staged changes. The review report is the only addition during this phase.

```text
## remediation/audit-hardening
 M docs/RUNBOOK.md
 M scripts/backup_db.sh
?? docs/audit/REL-09_IMPLEMENTATION_REPORT.md
?? docs/audit/REL-09_REVIEW_REPORT.md
?? docs/audit/REMEDIATION_PLAN.md
?? scripts/postgres_backup.py
?? scripts/restore_db.sh
?? scripts/test_backup_db.py
?? traefik/dynamic.test.yml
```
