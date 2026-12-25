# API Sandbox Links — Audit remediation plan

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


**Phase 1A · 22 December 2026**

**Base** `e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5`

**Branch** `remediation/audit-hardening`

## 1. Authority and phase boundaries

The supplied repository audit at this revision governs IDs, titles and severity. Its detailed entries total **25 OPEN** (1 Critical, 10 High, 13 Medium, 1 Low). Its summary reports 22 (1, 10, 10, 1). This register preserves every detailed entry. Confirmation means the finding appears in the supplied audit. Runtime impact, credential validity and performance estimates still require the stated evidence.

The [earlier remediation log](REMEDIATION_LOG.md) records a separate November review using REM and DEF identifiers. Its completion claims do not close these findings. Phase 1A covers branch preparation and this plan only. All tests, changes, releases and rollback actions below are proposals for later authorization. Do not begin Phase 1B without explicit approval. Do not use the protected original checkout or any existing development or production data as fixtures.

### Unverified identifiers

| Requested ID | Status | Evidence and disposition |
|---|---|---|
| SEC-04 | UNVERIFIED | QA_REPORT.md:178 describes state mutation guards. docs/qa/RELEASE_CHECKLIST.md:27 and docs/qa/SECURITY_TEST_PLAN.md:76 describe Git secret protection. No supplied audit entry chooses either. |
| DB-01 | UNVERIFIED | Absent from the supplied findings and searched Markdown history. FUN-06 remains independent. |
| TEST-02 | UNVERIFIED | No supplied finding or matching Markdown history. TEST-01 retains its full description. |
| ARC-01 | UNVERIFIED | Possible reference to ARCH-01. No authoritative alias was supplied. |
| ARC-02 | UNVERIFIED | Possible reference to ARCH-02. No authoritative alias was supplied. |

These five names have no assigned severity or implementation scope. Require an original finding or explicit crosswalk before scheduling them. Keep ARCH-01 and ARCH-02 unchanged.

## 2. Remediation matrix

The index links to the implementation and acceptance details below. Dependencies identify related work. Section 3 specifies sequencing so reciprocal references do not imply circular prerequisites.

| Audit ID | Severity | Original description | Status |
|---|---|---|---|
| [SEC-01](#sec-01) | Critical | Encryption-key rotation procedure is incompatible with the application | OPEN |
| [SEC-02](#sec-02) | High | Historical environment configuration contains populated credential fields | OPEN |
| [SEC-03](#sec-03) | Medium | Local environment-file permissions are inconsistent | OPEN |
| [FUN-01](#fun-01) | High | Sandbox restore reports success despite incomplete restoration | OPEN |
| [FUN-02](#fun-02) | High | Sandbox renaming disconnects stored workspace files | OPEN |
| [FUN-03](#fun-03) | Medium | Change-request functionality is a placeholder | OPEN |
| [FUN-04](#fun-04) | Medium | Expired invitation status update is rolled back | OPEN |
| [FUN-05](#fun-05) | Medium | Sidecar connection decryption failures are silently ignored | OPEN |
| [FUN-06](#fun-06) | Medium | Concurrent invitation creation can produce duplicates | OPEN |
| [ARCH-01](#arch-01) | Medium | Frontend and backend both own workspace operations | OPEN |
| [ARCH-02](#arch-02) | Medium | Lifecycle ownership is fragmented across independent modules | OPEN |
| [PERF-01](#perf-01) | Medium | Build output is buffered in memory without an effective capture limit | OPEN |
| [PERF-02](#perf-02) | Medium | Background sweeps scale with the entire active sandbox population | OPEN |
| [REL-01](#rel-01) | High | Startup reconciliation treats database errors as orphaned resources | OPEN |
| [REL-02](#rel-02) | High | Expiration validates lifecycle ownership after destructive cleanup | OPEN |
| [REL-03](#rel-03) | High | Post-expiration workspace retention cleanup is effectively unreachable | OPEN |
| [REL-04](#rel-04) | High | Maintenance script can remove the default workspace root | OPEN |
| [REL-05](#rel-05) | High | Docker pruning conflicts with hibernation | OPEN |
| [REL-06](#rel-06) | High | Account deletion omits coordinated Docker and workspace cleanup | OPEN |
| [REL-07](#rel-07) | High | Startup recovery is incompatible with multiple backend instances | OPEN |
| [REL-08](#rel-08) | Medium | Conditional lifecycle updates do not distinguish zero affected rows | OPEN |
| [REL-09](#rel-09) | Medium | Backup and maintenance scripts disagree with production service names | OPEN |
| [DEP-01](#dep-01) | Low | Deprecated terminal packages remain declared | OPEN |
| [DEP-02](#dep-02) | Medium | CI installs mutable external build tooling | OPEN |
| [TEST-01](#test-01) | Medium | Critical lifecycle guarantees are insufficiently asserted | OPEN |

### SEC-01

- **Source locations** backend/internal/config/config.go:175–180,201–215 decryptKey, backend/cmd/rekey/main.go:17–32 main, scripts/rotate_encryption_key.sh:28–40
- **Root cause** The server reads base64, the CLI accepts hex, and the wrapper prints a different setting and key material.
- **Impact** A successful conversion can leave credentials unreadable after restart or visible in logs.
- **Dependencies and related findings** REL-09, SEC-02, FUN-05
- **Regression test** Rotate synthetic tokens, env values and sidecar URLs, interrupt, restart and roll back.
- **Remediation strategy** Share one validated key contract, pause writes, verify backups and cutover, suppress key output.
- **Acceptance criteria** All three fixture classes decrypt after restart and rollback. No fixture key appears in output.
- **Regression risk** Legacy operator inputs may break or writes may straddle key versions.

### SEC-02

- **Source locations** e979a42:.env:5,8,12,20, removed in 08561a3 (configuration only)
- **Root cause** Removing the tracked file left earlier assignments in history. Validity is unknown.
- **Impact** If genuine and distributed, credentials may need replacement.
- **Dependencies and related findings** SEC-01, SEC-03
- **Regression test** Exercise history scanning against a synthetic committed and deleted fixture. Review redacted provider records.
- **Remediation strategy** Inventory each field privately, replace operational credentials, coordinate data-key rotation and add preventive checks.
- **Acceptance criteria** Each field has a documented disposition. Any replacement has provider confirmation and the fixture is detected.
- **Regression risk** Premature revocation may interrupt service or recovery.

### SEC-03

- **Source locations** .env, frontend/.env.local, backend/.env (file modes), systemd/api-sandbox-backend.service:9–13
- **Root cause** The first two local files are 0644 and the third is 0600. Effective visibility depends on host controls.
- **Impact** Private settings may be readable by unintended local users.
- **Dependencies and related findings** SEC-02
- **Regression test** Check synthetic file access under service and unrelated identities.
- **Remediation strategy** Set restrictive ownership and permissions for private settings at provisioning. Separate public settings.
- **Acceptance criteria** Intended service loads successfully and unrelated users cannot read private fixtures.
- **Regression risk** Over-restriction may prevent service startup.

### FUN-01

- **Source locations** backend/internal/api/actions.go:629–689 handleRestoreExpiredSandbox, backend/internal/db/queries.go:178–183 CreateSandbox and 259 CreateSandboxWithProject, backend/internal/api/sandboxes.go:207,240–258
- **Root cause** Restore discards copy errors, inserts a queued row and omits ordinary project creation and dispatch steps.
- **Impact** Partial copies can receive 201 and leave disconnected queued records.
- **Dependencies and related findings** FUN-02, REL-03, REL-07
- **Regression test** Inject partial copy, full disk and duplicate requests. Check quotas, membership and launch.
- **Remediation strategy** Stage and verify files, use normal project and capacity checks, durably schedule deployment and compensate failures.
- **Acceptance criteria** Failed copies yield no success or orphan. A retried successful operation creates one linked sandbox and one deployment.
- **Regression risk** Retries may duplicate jobs or erase the preserved source.

### FUN-02

- **Source locations** backend/internal/db/queries.go:434–514 RenameSandbox, backend/internal/api/files.go:392–410 sandboxRoot, backend/internal/api/commit_push.go:80,152, backend/internal/orchestrator/deploy.go:282–303 DeploySandbox
- **Root cause** Paths derive from a mutable subdomain. Rename changes routing metadata without moving the directory.
- **Impact** Reopening may clone fresh files and hide unpublished edits.
- **Dependencies and related findings** ARCH-01, REL-04
- **Regression test** Rename twice with unpublished edits, restart, reopen, commit and delete.
- **Remediation strategy** Resolve storage by immutable identity, with a reversible mapping for existing directories. Preserve routing aliases.
- **Acceptance criteria** The same file hashes and Git state survive both renames and restart. Only the intended directory is retired.
- **Regression risk** Legacy directories may be misassociated during migration.

### FUN-03

- **Source locations** frontend/app/api/projects/[id]/change-requests/route.ts:3–5 GET, frontend/app/(main)/projects/[id]/page.tsx:195,238,343
- **Root cause** The tab fetches a constant empty array.
- **Impact** Users see an empty result without any source of truth.
- **Dependencies and related findings** TEST-01
- **Regression test** Render enabled, unavailable and genuinely empty states. Count requests.
- **Remediation strategy** Hide the tab and disable polling until a supported backend contract exists, or implement that contract separately.
- **Acceptance criteria** Unavailable functionality never appears as an empty live list. Hidden UI generates zero polls.
- **Regression risk** Navigation and deep links may change.

### FUN-04

- **Source locations** backend/internal/db/queries.go:1697–1715 ListUserInvitations and ListPendingProjectInvitations, 1719–1737 AcceptInvitation
- **Root cause** The transaction writes the expired state then returns an error, rolling back that write.
- **Impact** Persisted status can disagree with expiry despite acceptance being rejected.
- **Dependencies and related findings** FUN-06
- **Regression test** Reject an expired invitation and read it through a second PostgreSQL connection.
- **Remediation strategy** Commit the expiry transition before returning the business rejection. Propagate write failures.
- **Acceptance criteria** Expired status persists, acceptance fails and membership is unchanged.
- **Regression risk** Separating the result from commit may accidentally report success.

### FUN-05

- **Source locations** backend/internal/orchestrator/deploy.go:583–618 buildEnv
- **Root cause** The sidecar decryption branch continues while ordinary variable errors abort.
- **Impact** A deployment may start without its required database configuration.
- **Dependencies and related findings** SEC-01
- **Regression test** Supply unreadable synthetic connection data and a valid control.
- **Remediation strategy** Return a sanitized configuration error for an unreadable required sidecar before activation.
- **Acceptance criteria** Bad data prevents activation with no connection value logged. Valid control starts.
- **Regression risk** Optional database configurations may be blocked.

### FUN-06

- **Source locations** backend/internal/db/queries.go:1627–1669 CreateInvitation, backend/migrations/0006_projects_collaboration.up.sql:47–62
- **Root cause** The pending lookup precedes insertion and the listed indexes do not enforce a single outstanding invitation.
- **Impact** Concurrent submissions can create duplicate invitations and notifications.
- **Dependencies and related findings** FUN-04
- **Regression test** Synchronize two creates, then expire and reinvite.
- **Remediation strategy** Reconcile existing duplicates, transition stale pending records and enforce one pending row per pair transactionally.
- **Acceptance criteria** Exactly one invitation is pending after concurrent requests. Reinvitation after expiry succeeds.
- **Regression risk** A new constraint may reject legacy duplicates or valid renewals.

### ARCH-01

- **Source locations** frontend/app/api/environments/[id]/file/route.ts:6,39,93 resolveWorkDir, GET, PUT, frontend/app/api/environments/[id]/files/route.ts:5,57–62 GET, frontend/app/api/environments/[id]/files/delete/route.ts:5,29 resolveWorkDir, POST, backend/internal/api/files.go:392–410 sandboxRoot
- **Root cause** Local Next.js filesystem discovery coexists with Go workspace resolution.
- **Impact** Different mounts can yield inconsistent files and behavior.
- **Dependencies and related findings** FUN-02, TEST-01
- **Regression test** Run editor operations with no frontend workspace mount and compare responses by role.
- **Remediation strategy** Move individual routes to the Go workspace API behind contract tests. Retain frontend response compatibility.
- **Acceptance criteria** Read, save, list and delete work without frontend storage. Denials preserve files.
- **Regression risk** Existing clients may depend on fallback response formats.

### ARCH-02

- **Source locations** backend/internal/reaper/idle_reaper.go:107–130 tick, backend/internal/reaper/expiry_reaper.go:59–114 tick, backend/internal/proxy/wake_middleware.go:349–373 executeWake, backend/internal/orchestrator/teardown.go:59–140 TeardownSandbox
- **Root cause** Multiple callers coordinate state and external effects in different orders.
- **Impact** Interruptions can leave Docker and PostgreSQL inconsistent.
- **Dependencies and related findings** REL-02, REL-08, REL-07
- **Regression test** Interrupt each transition between claim, external operation and finalization, then restart.
- **Remediation strategy** Share small conditional transition helpers and retry rules inside the existing service.
- **Acceptance criteria** One owner per transition and convergence after each injected interruption, with no repeated destructive effect.
- **Regression risk** Changing several callers together may introduce deadlocks or incompatible states.

### PERF-01

- **Source locations** backend/internal/orchestrator/deploy.go:355–386,491 DeploySandbox, backend/internal/orchestrator/builder_railpack.go:188–209 BuildImageWithConfig
- **Root cause** The full stream is buffered twice before excerpt truncation.
- **Impact** Retained memory grows with concurrent log volume.
- **Dependencies and related findings** PERF-02, TEST-01
- **Regression test** Generate concurrent short and large synthetic logs. Check memory, tail and cache detection.
- **Remediation strategy** Bound capture at the writer, remove redundant buffering and stream detection metadata.
- **Acceptance criteria** Each retained buffer stays within its declared byte cap. Truncation is explicit and cache fixtures still classify correctly.
- **Regression risk** Early diagnostics or cache markers may disappear.

### PERF-02

- **Source locations** backend/internal/db/queries.go:581–586 ListActiveSandboxes, backend/internal/orchestrator/stats.go:418–457 flushAll, backend/internal/reaper/warnings.go:85–115 tick
- **Root cause** Workers materialize active rows and issue per-item Redis or database operations.
- **Impact** Slow sweeps may overrun their interval as population grows. No benchmark yet.
- **Dependencies and related findings** PERF-01, REL-07
- **Regression test** Measure queries, round trips, memory and duration across empty, boundary and multi-batch fixtures.
- **Remediation strategy** Page by stable keys, narrow projections and pipeline cache reads. Batch eligible warning lookups.
- **Acceptance criteria** No batch exceeds the configured size. Cache requests scale by batch and results match the reference dataset.
- **Regression risk** Concurrent changes can cause skipped records or repeated warnings.

### REL-01

- **Source locations** backend/internal/orchestrator/teardown.go:179–214 ReconcileOrphanContainers, backend/internal/db/queries.go:383–388 GetSandbox, backend/cmd/server/main.go:76–80
- **Root cause** All lookup errors imply orphan status and removal attempts advance success counts even on failure.
- **Impact** Transient outages can cause valid containers to be removed.
- **Dependencies and related findings** REL-02, REL-06
- **Regression test** Inject timeout, confirmed absence, live row and Docker removal failure.
- **Remediation strategy** Require authoritative absence or terminal state. Defer unknowns and count verified successes only.
- **Acceptance criteria** Zero removals on uncertain or live lookups. Only successful cleanup increments the count.
- **Regression risk** Conservative deferral may accumulate genuine orphans.

### REL-02

- **Source locations** backend/internal/reaper/expiry_reaper.go:59–90 tick, backend/internal/orchestrator/teardown.go:59–140 TeardownSandbox, backend/internal/db/queries.go:640–656 ExpireHibernatedSandbox
- **Root cause** Teardown at line 71 precedes the conditional update at 81.
- **Impact** A stale job can remove persistent resources before its final update fails.
- **Dependencies and related findings** REL-08, ARCH-02, TEST-01
- **Regression test** Pause after selection, wake the sandbox, resume expiry and record all external calls. Interrupt a valid cleanup.
- **Remediation strategy** Claim the due version atomically before cleanup, exclude competing wake and retry incomplete work before finalization.
- **Acceptance criteria** Stale jobs perform zero teardown calls. A valid interrupted claim resumes and finalizes once after required cleanup.
- **Regression risk** Abandoned claims could block wake indefinitely.

### REL-03

- **Source locations** backend/internal/db/queries.go:592–600 ListDuedExpiredSandboxes and 640–652 ExpireHibernatedSandbox, backend/internal/reaper/expiry_reaper.go:93–104 tick
- **Root cause** Selection excludes destroyed rows while deletion requires a populated destruction time on the previously loaded object.
- **Impact** Retained workspace files can persist beyond policy.
- **Dependencies and related findings** REL-02, FUN-01, FUN-02, REL-04
- **Regression test** Advance a fake clock before and beyond retention, restart and inject failed removal plus active restore.
- **Remediation strategy** Select due tombstones separately, protect in-progress restores and persist cleanup completion.
- **Acceptance criteria** No early deletion. Eligible fixtures disappear by the next successful sweep and failed removals remain retryable.
- **Regression risk** A backlog sweep could delete still-needed data.

### REL-04

- **Source locations** scripts/prune_disk.sh:27–31 scratch cleanup, backend/internal/config/config.go:126 workspace default
- **Root cause** The age-based top-level temporary-directory pattern includes the default workspace parent.
- **Impact** A scheduled cleanup could remove active unpublished work.
- **Dependencies and related findings** FUN-02, REL-03, REL-05
- **Regression test** Evaluate selection in an isolated scratch tree with aged parents, live workspaces and unrelated directories.
- **Remediation strategy** Limit cleanup to explicit owned scratch entries. Exclude workspace roots and their ancestors, with a dry run.
- **Acceptance criteria** Only eligible scratch fixtures are selected. All protected subtree hashes remain unchanged.
- **Regression risk** Scratch accumulation if ownership metadata is absent.

### REL-05

- **Source locations** scripts/prune_disk.sh:9–15, backend/internal/reaper/idle_reaper.go:107–124 tick, backend/internal/orchestrator/lifecycle.go:385–395 StopContainer, backend/internal/proxy/wake_middleware.go:349–366 executeWake
- **Root cause** The script prunes eligible stopped containers while wake expects the original ID.
- **Impact** A retained sandbox may fail to wake and unrelated containers can be affected.
- **Dependencies and related findings** REL-04, REL-01
- **Regression test** On a dedicated disposable daemon, hibernate, run scoped maintenance and wake alongside unrelated controls.
- **Remediation strategy** Remove host-wide pruning from platform maintenance. Require ownership and terminal eligibility.
- **Acceptance criteria** Hibernated ID wakes with original state. Unrelated resources survive and only eligible retired resources disappear.
- **Regression risk** Disk use may grow if retired objects are missed.

### REL-06

- **Source locations** backend/internal/api/auth.go:275–307 handleDeleteMe, backend/internal/db/queries.go:99–104 DeleteUser, backend/migrations/0001_init.up.sql:18,28,70,80
- **Root cause** Cascading metadata deletion can precede cleanup of external resources.
- **Impact** Containers, volumes and workspaces can remain without ownership records.
- **Dependencies and related findings** REL-01, REL-02, REL-03
- **Regression test** Delete a synthetic account with mixed lifecycle states, interrupt and repeat with a second account as control.
- **Remediation strategy** Persist a deletion inventory, prevent new work, reconcile owned resources and then finalize metadata deletion.
- **Acceptance criteria** No targeted resources remain after completion. Repeated execution is safe and control account resources survive.
- **Regression risk** Shared resources could be retired or cleanup could stall.

### REL-07

- **Source locations** backend/cmd/server/main.go:82–87, backend/internal/orchestrator/deploy.go:113–126 RecoverStuckBuilds, backend/internal/db/queries.go:1016–1050 RecoverStuckDeployments
- **Root cause** A zero-age recovery sweep has no worker predicate and updates related tables separately.
- **Impact** An overlapping restart can fail another worker’s valid build or split related states.
- **Dependencies and related findings** ARCH-02, REL-08
- **Regression test** Start two workers against synthetic jobs, then terminate the owner and interrupt recovery.
- **Remediation strategy** Enforce single ownership first. Require expiring job ownership and atomic paired updates before multi-worker support.
- **Acceptance criteria** A live job is never failed by a peer. An abandoned job is recovered once and both records agree.
- **Regression risk** Lease timing may delay recovery or preempt slow builds.

### REL-08

- **Source locations** backend/internal/db/queries.go:606–635 TransitionToHibernated and TransitionToRunning, backend/internal/reaper/idle_reaper.go:124–130 tick, backend/internal/proxy/wake_middleware.go:365–373 executeWake
- **Root cause** Callers treat error-free SQL as a transition even when no row matched. Idle logging can follow failure.
- **Impact** Success reports can diverge from persisted and runtime state.
- **Dependencies and related findings** ARCH-02, REL-02
- **Regression test** Return zero rows, one row and a database error. Race wake with retirement.
- **Remediation strategy** Return explicit applied, conflict and error outcomes. Reconcile external effects and log only verified success.
- **Acceptance criteria** Only one matching row yields success. Conflict and error produce no success event.
- **Regression risk** Existing retries may misinterpret conflicts.

### REL-09

- **Source locations** scripts/backup_db.sh:16–31, scripts/prune_disk.sh:21–25, docker-compose.prod.yml:16–17,81–82
- **Root cause** Fallback service names differ from Compose container names. Archive checks cover compression only.
- **Impact** Scheduled backups or cache maintenance may be skipped and restorability is unknown.
- **Dependencies and related findings** SEC-01, REL-04
- **Regression test** Test both backup modes with synthetic rows, restore to an empty instance and check service selection.
- **Remediation strategy** Resolve the intended Compose project and service explicitly. Verify restoration and report missed operations.
- **Acceptance criteria** Both modes restore matching row counts and content hashes. Missing services produce visible failure.
- **Regression risk** Incorrect project selection may target the wrong service.

### DEP-01

- **Source locations** frontend/package.json:23–24 and frontend/package-lock.json:8396–8407 dependency entries
- **Root cause** Both terminal package names carry deprecation notices in the lockfile.
- **Impact** Future compatibility and support become harder. No advisory is asserted.
- **Dependencies and related findings** TEST-01
- **Regression test** Check actual imports and exercise terminal render, fitting, streaming and disposal where used.
- **Remediation strategy** Remove unused entries or migrate used imports to the maintained scoped packages.
- **Acceptance criteria** Both deprecated direct entries are absent and clean build and applicable terminal tests pass.
- **Regression risk** Bundling, CSS or resize behavior may change.

### DEP-02

- **Source locations** .github/workflows/ci.yml:57–68 builder installation steps
- **Root cause** A remote installer and latest-release lookup vary independently of the commit.
- **Impact** Identical commits may run different builders.
- **Dependencies and related findings** TEST-01, DEP-01
- **Regression test** Repeat two fresh CI jobs and reject a synthetic digest mismatch before execution.
- **Remediation strategy** Pin reviewed versions and verify artifacts against trusted digests. Record update procedures.
- **Acceptance criteria** Both jobs resolve identical versions and digests. A mismatch stops before installation.
- **Regression risk** Pinned artifacts may disappear or miss later fixes.

### TEST-01

- **Source locations** backend/internal/reaper/expiry_reaper_test.go:126–149 TestExpiryReaper_VersionMismatchAbortsStaleJob, backend/internal/reaper/expiry_reaper.go:65–90 tick, .github/workflows/ci.yml:177–202 and frontend/package.json:5–10
- **Root cause** The stale-job test checks a call count without excluding teardown. The frontend CI job omits Vitest.
- **Impact** Lifecycle and frontend regressions can escape CI.
- **Dependencies and related findings** REL-02, FUN-01, FUN-06, DEP-02
- **Regression test** Record teardown effects under stale state and exercise a deliberately failing test in a disposable CI rehearsal.
- **Remediation strategy** Assert external outcomes and persisted state. Require frontend tests and explicit integration skip reporting.
- **Acceptance criteria** The stale scenario detects premature teardown and a failing frontend fixture blocks the rehearsal. Required suites report execution.
- **Regression risk** Poorly isolated fixtures can make CI flaky.

## 3. Implementation dependencies

Group numbers identify responsibilities. Execute in the following order after authorization.

1. Start G8 with failing regression cases before each change. First isolate maintenance selection (G3 REL-04 and REL-05), correct uncertain startup cleanup (G4 REL-01), and demonstrate backup recovery (G4 REL-09). Keep a single backend owner while recovery is unsafe. Begin private credential disposition review immediately.
2. Follow G1 with verified backups before changing encryption. In parallel, define the minimal G5 lifecycle contract and implement G2 conditional outcomes before expiry claims. Resolve invitation expiry before pending uniqueness.
3. Establish G2 stable workspace identity before restore and G5 editor delegation. Prove G4 job ownership before enabling overlapping workers. Finish G4 retention after restore coordination, then G3 account cleanup after resource ownership is durable.
4. Run G6 on stable lifecycle behavior. G7 tooling pins can precede smoke tests independently. Keep terminal and product changes separate. Finish G8 against the combined candidate.

## 4. Validation by remediation group

Use only newly provisioned synthetic fixtures in disposable workspaces, PostgreSQL, Redis and a dedicated disposable Docker daemon. Verify endpoint identities before starting tests. Reject inherited development or production endpoints and credentials. Use stub providers. Discard only resources created by the test run. Never run maintenance on a shared host.

| Group and primary findings | Unit | Database integration | Docker integration | Concurrency |
|---|---|---|---|---|
| G1 Security and authentication · SEC-01–03, FUN-05 | Key parsing, masking, sidecar errors | Rotate and reverse three record classes | Restart with synthetic secrets | Race writes against rotation pause |
| G2 Database integrity and lifecycle correctness · FUN-01,02,04,06 and REL-02,08 | Copy errors, invitation outcomes, transition counts | Upgrade duplicate fixtures, check separate connections and restore association | Restore, rename and wake retained container | Duplicate invites, restore retries and wake versus expiry |
| G3 Runtime and resource enforcement · REL-04–06 | Scratch selection and ownership | Check deletion inventory and cascades | Hibernate, maintain, wake and delete with unrelated controls | Account deletion versus new work |
| G4 Reliability and background workers · REL-01,03,07,09 | Clock, lookup errors and recovery ownership | Restore backup, interrupt paired updates | Restart workers and simulate failed removal | Two workers, retention versus restore |
| G5 Architecture and modularity · ARCH-01,02 | Workspace and transition contracts | Verify shared state after conflicts | Frontend without host mount | Save versus rename and wake versus idle |
| G6 Performance and scalability · PERF-01,02 | Buffer cap and batch boundaries | Count queries and compare snapshots | Concurrent verbose builds and Redis batches | Overlapping samples and slow readers |
| G7 Frontend and dependency maintenance · FUN-03, DEP-01,02 | Tab states and digest verification | Confirm no state changes from disabled UI | Build with both pinned builders | Repeated navigation and parallel CI jobs |
| G8 Regression testing and release verification · TEST-01 | Confirm stale teardown assertions detect failure | Run lifecycle fixtures with skips audited | Run both tagged smoke paths | Repeat barrier tests under Go race detector |

| Group | Security checks | Frontend tests | Build verification | Rollback requirement |
|---|---|---|---|---|
| G1 | No fixture secret in output, check service access | Login and masked environment views | Server and rekey CLI | Pause writes, restore matched key and backup, verify decryption before reopening |
| G2 | Owner, editor and viewer checks across restore | Invitations, rename and restore states | Server and migration CLI | Preserve path mapping, prior records and compatible schema. Rehearse reverse mapping before cutover |
| G3 | Verify unrelated resources untouched | Account deletion and wake feedback | Shell syntax, Compose and server | Disable cleanup, preserve inventory, recover disposable snapshots before resuming |
| G4 | Backup output access and redaction | Recovery and failed-job status | Server and maintenance scripts | Suspend workers, return to one compatible owner, reconcile pending claims |
| G5 | Consistent role decisions across routes | Editor and lifecycle contract suite | Server and Next.js | Revert one adapter at a time while preserving stable storage identifiers |
| G6 | Log masking and sample isolation | Log truncation and stats continuity | Builder and server | Return to last bounded settings and verify no duplicate writes |
| G7 | Reject wrong digest, verify project visibility | Tabs, terminal and navigation | Clean Node 22 Next.js build and pinned smoke tools | Restore reviewed lockfile and tool pins together, leave unsupported UI disabled |
| G8 | Run redaction and role regression suites | Vitest, type check and browser smoke | Clean backend binaries, frontend and image builds | Withhold release, restore compatible artifacts and verify fixture checksums |

## 5. Release evidence and rollback

Phase 0 passed Go packages across the initial run and an orchestrator retry, Go vet, TypeScript and 18 Vitest tests. The production frontend build and live database and Docker integration suites remain unverified. A prior pass cannot close an entry.

For each authorized change, capture a failing regression first, then the passing result, revision, tool versions, exit codes, skip reasons and sanitized fixture evidence. In disposable CI run Go tests, vet and affected race suites, then frontend type checking, Vitest and a clean production build. Exercise both builder smoke jobs with fresh endpoints. A skipped required suite blocks release. Record performance budgets before measurements.

Stop rollout on any failed criterion, unmatched resource inventory, secret disclosure or unrecoverable migration. Pause affected writers or workers and retain evidence. Rehearse the group rollback against synthetic data and verify row counts, workspace hashes, ownership and readiness before resuming. A code rollback cannot recover deleted data. Require separately verified backups before irreversible steps. Keep every entry OPEN until a later authorized review accepts its evidence.
