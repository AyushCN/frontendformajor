# Critical findings verification

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


**Deployment decision — NO-GO for shared or persistent workloads.** Both original findings are confirmed by static control-flow analysis. No live incident, successful attack, or observed data destruction is asserted. No additional independent critical issue was established within these two paths.

| Original finding | Verdict | What the evidence establishes |
|---|---|---|
| REL-101 · CRITICAL | CONFIRMED | An ordinary failed redeploy reaches explicit deletion of the existing sidecar's named volume, even before app replacement. |
| SEC-101 · CRITICAL | CONFIRMED | Next.js can read and write through a failed Go authorization response and can delete without consulting Go. Cross-user impact requires a reachable handler and service-account access to the selected checkout. |

## Scope and baseline

Repository and Git root `/home/swordrookie/apps/api-sandbox-links-dnsexit-work`, branch `intelligence`, HEAD `81b1fc25eafa01ef5960d4d15ea378d55371aa3b`. Reviewed the working tree, including the original findings in docs/audit/FULL_PROJECT_COMPLETENESS_AUDIT.md:86,100. Existing unstaged files were .github/workflows/ci.yml, scripts/inspect_buildkit.py and scripts/test_prune_disk.py. Existing untracked files in docs/audit were FULL_PROJECT_COMPLETENESS_AUDIT.md, REL-09_R4CE_A_PREPARATION_REPORT.md, REL-09_R4CE_B_IMPLEMENTATION_REPORT.md and REL-09_R4CE_C_IMPLEMENTATION_REPORT.md. No staged files.

Method: read callers, branches, resource selectors, filesystem operations, persistence methods and test fixtures. Compared the normal path with failed, interrupted and concurrent paths. No test execution, exploit requests, application startup, database access, Docker operations or inspection of user checkouts. The regression cases below are proposals only. For compact references, **B** means `backend/internal`, **O** means `backend/internal/orchestrator`, **E** means `frontend/app/api/environments/[id]`, and **UI** means `frontend/app/(main)/sandboxes/[id]/page.tsx`.

## 1. REL-101 — Failed redeployment can destroy persistent data

**CONFIRMED · Critical · high confidence · deployment blocker even on a single host.**

### Call chain and resource ownership

1. UI:1168–1194, handleRestart, checks local state, asks for restart confirmation and posts with cookies. frontend/next.config.ts:62–67 maps restart and deploy to the Go sandbox deploy endpoint. This is a fresh build, with no consent to discard persistent data.
2. B/api/router.go:235,278–287 → B/api/auth.go:338–350 requireUser → B/api/actions.go:140–158 handleRedeploy → B/api/sandboxes.go:433–478 requireSandboxRoleForMutation. Direct owners act on their sandbox. A permitted non-direct collaborator takes the copy-on-write path. Viewers are denied. A destroyed row is rejected. A live row can be redeployed. The handler launches a timed goroutine and returns HTTP 202 before the outcome is known.
3. Other callers share the risk. B/api/files.go:315–348 handleSaveFile releases its write lock and schedules TriggerSaveRedeploy, with save-specific deduplication. B/api/env_vars.go:391–429 handleApplyEnvToRuntime checks secret-management permission and running state, then starts a manual deploy with a three-minute timeout. An ordinary authorized save or configuration change can therefore encounter the same failure handler.
4. backend/cmd/server/main.go:70–83,128 wires O/docker_client.go:63–73 with a non-nil Docker client and runner. O/deploy.go:157–191 DeploySandbox registers cancellation, reloads state, rejects an existing tombstone and creates a pending deployment. Lines 260–308 mark queued, acquire a build slot, mark building, reuse or clone the checkout, and call maybeProvisionDatabase. Lines 535–564 reuse an existing sidecar when a database is requested. A skipped provisioning phase does not exempt an existing sidecar from teardown.
5. O/sidecar_database.go:78–181 ProvisionDatabase derives a named volume from the database row UUID. O/lifecycle.go:195–200 volumeName uses the first eight characters. O/docker_client.go:120–126 volumeCreate labels it with the full sandbox ID. The PostgreSQL and MySQL data mounts point to /var/lib/postgresql/data and /var/lib/mysql respectively. The database container and app carry the same sandbox label, with distinct service labels (sidecar_database.go:148–155, lifecycle.go:239–263, B/runtime/docker/docker_runner.go:36–41).
6. **Normal replacement is narrower.** O/deploy.go:323–374 resolves and builds the image. Only after build success do lines 388–398 and 673–682 replaceAppContainer remove the prior app by container ID. O/lifecycle.go:398–406 and B/runtime/docker/docker_runner.go:126–137 use RemoveVolumes=false. The new app is created, started, checked for a listening port and activated at O/deploy.go:406–475 and O/lifecycle.go:289–301. The old app is already gone if startup fails.
7. **Failure cleanup is broader.** O/deploy.go:192–257 markFailed records failure best-effort, creates a fresh 30-second background cleanup context, and calls TeardownSandbox whenever the orchestrator and Docker client exist. No trigger, deployment ID, prior activation or ownership-of-new-resources check restricts it. The later destroyed-state check guards a status write, not cleanup.
8. O/teardown.go:59–104 → O/lifecycle.go:529–544 FindContainersBySandbox selects all containers, including stopped ones, by sandbox label, stops collectors and attempts stop/removal. O/teardown.go:81–101,146–161 FindVolumesBySandbox selects matching volumes and separately derives names from ListSandboxDatabases rows. Both loops call O/lifecycle.go:409–415 RemoveVolume → Docker VolumeRemove with force requested. The second loop is not conditional on an empty first result. This separate API call is why RemoveVolumes=false does not preserve the sidecar.
9. O/teardown.go:102–140 also attempts network and image removal, sidecar row deletion, resource history deletion, encrypted environment deletion and Redis activity/latest-stat clearing. B/db/queries.go:835–841,907–913,951–957 delete by sandbox ID. O/deploy.go:242–257 generally retains a live checkout and sets failed status. Neither retained Git files nor a control-plane row restores sidecar contents.

### Preconditions, impact and failure verification

A previously deployed sandbox has a persistent sidecar or settings, the server has Docker access, a failure reaches markFailed, and resource removal succeeds. No concurrent request, compromised account or malicious code is required. For example, an owner redeploys a working app after a dependency change. The build returns an error at O/deploy.go:373–374. The old application has not yet been replaced, but the shared cleanup routine can remove it, detach its sidecar and delete that sidecar's volume. Recovery may require an independent tenant-data backup. This is not evidence of deletion of the platform PostgreSQL volume, every Docker volume, the remote Git repository or all local source files.

| Failure or interleaving | Static result and limits |
|---|---|
| Early state check or DB failure | O/deploy.go:164–169,182–190,263–265 returns directly on reload, deployment insert or initial queued update error. These paths do not call markFailed. A pending attempt can remain. |
| Cancellation or timeout | O/deploy.go:266–279 routes slot acquisition failure and building-state persistence failures into markFailed, potentially before any new resources exist. A cancelled build returning an error also reaches it. The fresh cleanup context can outlive cancellation. |
| Builder, configuration or database preparation failure | O/deploy.go:283–334,366–374 enters full cleanup. A sidecar created by a previous deployment is indistinguishable to the sandbox-wide selector. |
| Docker replacement, startup or readiness failure | O/deploy.go:388–426 calls the same handler after remove, environment assembly, RunSandbox or DiscoverPort failure. There is no old-app rollback. A failed Docker list may abort teardown. Individual failures may only warn, so partial cleanup and lost references are possible. Force does not guarantee successful removal of attached storage. |
| Database activation or transaction failure | B/db/queries.go:343–380 MarkSandboxActive uses conditional updates. Ordinary activation errors reach markFailed at O/deploy.go:473–475. A tombstone takes its own intentional cleanup branch at 447–472. Later deployment finalization errors at 506–527 can be logged or ignored instead. No transaction rolls back prior Docker actions. |
| Overlapping redeploys | O/deploy.go:53–110 limits aggregate work, with a single cancellation entry per sandbox. Manual requests do not share the save-only deduplication gate. A later registration can replace an earlier one, and a stale failure can select another attempt's resources. This is a feasible interleaving, not an observed race. |
| Process death and restart | A hard stop does not run error handlers automatically. backend/cmd/server/main.go:76–83,118 invokes reconciliation and recovery. O/deploy.go:111–126 and B/db/queries.go:1016–1053 mark outstanding work failed. O/teardown.go:179–212 removes suspected orphan containers, even on lookup errors. These routines do not reconstruct removed volumes or reinstate the last healthy deployment. |

### Correction and regression requirements

Restrict deployment failure cleanup to resources positively created by that attempt. Keep permanent sandbox teardown behind explicit retirement with current-state checks. Preserve prior database, configuration and live app until replacement succeeds, scope cancellation and activation to the attempt, and retain retryable state on partial failure. A status-only patch or changing the container removal flag would leave explicit volume deletion reachable.

O/deploy_lifecycle_test.go:22–37,81–90,216–269 uses a database-gated fixture and an orchestrator without its Docker client. TestDeployLifecycleFailedBuildIsRecorded uses TriggerInitial, verifies failed rows, output and a retained file. The nil client skips the critical branch. Cancellation, recovery and delete-race tests at 216–244,270–390 do not establish sidecar survival. backend/test/e2e/smoke_test.go:283 onward exercises the normal smoke deployment.

Require tests with an already active app, seeded PostgreSQL and MySQL sidecars, encrypted settings, a second unrelated sandbox and a recording runtime. Cover manual, save and apply triggers, failed build, slot cancellation, startup/port failures, SQL faults and Docker partial failure. Assert **zero destructive calls against prior resources**, unchanged durable records and readable sentinel data, a failed attempt record and healthy prior routing. Add barrier-controlled overlapping attempts and restart recovery. Separately prove intentional deletion still works. Confirm persistence on disposable infrastructure in a later authorized phase.

## 2. SEC-101 — Frontend checkout access can bypass backend authorization

**CONFIRMED · Critical when checkouts are shared · high confidence in the control flow · blocks multi-user deployment.**

### Request and authorization chain

UI:721,854–863,878–896,923–934,959–975 requests the tree, content, save/create and delete operations. Credentials are included on the file requests. frontend/next.config.ts:16–34 also rewrites sandbox paths to the environments namespace before filesystem routing. The fallback mappings at 38–44 do not remove the local handlers. No tracked frontend middleware or proxy enforcing per-sandbox authorization was found. traefik/dynamic.test.yml:9–24 routes dashboard HTTP to Next with a separate WebSocket rule. Whether a particular deployment externally blocks access is unverified.

The intended Go chain is B/api/router.go:235,311–315 → B/api/auth.go:338–386 requireUser/sessionUser → B/api/files.go:47–72,110–171,220–257. The authenticated cookie resolves a user. B/db/queries.go:690–700 OwnsSandbox joins the sandbox to its repository owner. GetSandboxRole at 1440 onward checks active membership. B/api/projects.go:747–787 authorizeSandboxAccessWithRole and B/api/sandboxes.go:406–478 enforce viewer reads and mutation permissions. Direct owners write their own checkout. Eligible non-direct mutations use a fork. Ordinary viewers cannot write. The detail endpoint at B/api/sandboxes.go:262–268 requires owner status, which is stricter than file reading.

B/api/files.go:143–171,242–257,279–337,358–480 masks protected environment contents, rejects Git-internal edits, checks secret-management rights, validates relative paths, opens a rooted checkout, tracks edits and coordinates writes. sandboxRoot resolves the stored subdomain under the configured work root. openSandboxRoot checks the directory and rejects a symlink root. These checks are valuable only while the Go decision controls the operation.

### Frontend filesystem inventory

The following eight route files were identified by scanning frontend source for filesystem imports, checkout paths and child processes. Paths below are relative to E. The presence of Git execution alone is not proof of an authorization bypass.

| File and symbol | Verification and outcome |
|---|---|
| file/route.ts:6–37,39–91 GET | Forwards cookie and authorization when present. Only a successful upstream response with usable JSON returns immediately. A denial, other non-success or exception proceeds to resolveWorkDir, local stat and readFileSync. No second permission check. A read can even create a directory on a miss. |
| file/route.ts:94–149 PUT | Same response handling on save. The fallback creates directories, writes with writeFileSync and returns success with redeploying false. Go denials, protected-file rules, copy-on-write and edit accounting do not bind the local write. A successful upstream save returns a fresh JSON response, losing fork headers expected by frontend/lib/api-client.ts:393–402. |
| files/route.ts:5–53,54–110,111–142 GET | Tries details and tree with forwarded identity. Only a nonempty successful tree terminates the search. Otherwise locates a directory and lists it, or creates sample files. A valid empty response and an authorization denial can both reach local behavior. Directory listing filters some names, without enforcing ownership. |
| files/delete/route.ts:5–61 resolveWorkDir and POST | No session or backend authorization call. Selects a filesystem candidate, rejects a few invalid names and applies recursive rmSync. A browser confirmation is not an access check. This is a direct mutation path within SEC-101, independent of upstream errors. |
| git/status/route.ts:9–103 GET | After failed detail resolution, uses local matching or the only directory. Git status exposes branch and dirty state. Error defaults can return a misleading clean state. |
| git/log/route.ts:9–94 GET | Similar lookup after denial or missing directory. Git log can return recent commit metadata from the wrong repository. No proof of authorization from directory count. |
| git/branches/route.ts:9–51 GET | Requires a subdomain from successful metadata lookup before local Git enumeration. No equivalent denied-response disk lookup identified here. |
| git/branch/route.ts:9–54 and git/checkout/route.ts:9–100 POST | Both require a returned subdomain to operate on local Git. The latter can discard changes under its force option. Local changes precede the separate backend branch update. Metadata access is not an atomic permission and mutation decision. No equivalent denial-to-local-write path established in these two handlers. |

Adjacent git/pull/route.ts and git/untrack/route.ts do not introduce local filesystem execution. Go registers file reads and saves, with no matching authorized recursive delete in B/api/router.go:311–316.

### What is confirmed and what depends on deployment

- **Confirmed control-flow defect.** The frontend forwards credentials but discards the authority of a negative response. An authenticated non-owner denied by Go can still receive another user's checkout contents or modify them when the local resolver selects that checkout and the frontend OS account has access. No forged cookie or Go permission failure is required. The local delete handler has no equivalent credential prerequisite in its own code.
- **Concrete conditional failure scenario.** Two users share a host with Next and Go able to see the same checkout tree. The caller lacks permission for the selected repository. The backend refuses access. The frontend can nevertheless resolve an existing directory and read or overwrite the file as its own OS user. A viewer denied write access faces the same problem. Git history can be misattributed even without a matching checkout when only one directory exists. No real files were accessed to demonstrate this.
- **Important limit.** B/config/config.go:126 and O/deploy.go:130–133,283–303 place checkouts under a configured root by subdomain. B/api/sandboxes.go:178–199,644–660 normally uses a slug and short suffix. The file and delete resolvers use the unverified route identifier and first existing exact or substring candidate in two fixed roots. A normal full UUID does not necessarily match the real checkout. A miss may produce a shadow directory or a 404. This limits reliability of cross-user access, but does not make an existing match authorized. A private mount namespace, systemd/api-sandbox-backend.service PrivateTmp, separate host or filesystem permissions may prevent access to real backend files. None was established for a live installation.
- **Defense in depth and unverified extent.** Node lexical normalization and stripping leading parent components are not descriptor-based confinement. Exists/stat checks followed by path-based operations allow namespace changes and do not exclude symlinked ancestors. The tree walk uses directory entries and also stats paths. Removing a final symlink is distinct from following an intermediate one. No arbitrary host-file escape, remote code execution or traversal exploit was demonstrated. The authorization failure does not depend on any of them.

### Correction and regression requirements

Make the backend the sole checkout authority. Propagate authorization and upstream errors, preserve legitimate empty trees and copy-on-write headers, remove directory guessing and sample seeding, and keep the frontend account away from checkout storage. Move needed file deletion and Git operations behind the same access, path, lifecycle and locking policies. Until authorized deletion exists, refuse it. UI role checks and additional string normalization alone are insufficient.

B/api/files_test.go:29–527,630–823,1127 onward covers Go helpers, traversal, symlinks, races and lifecycle restrictions. B/api/cow_test.go:67,175 tests editor forks and direct owner behavior. These do not run Next handlers. The frontend test inventory contains api-client, auth, naming and env-parser suites. No Next route-level denial and unchanged-filesystem assertion was located.

Require isolated two-user fixtures and actual route-handler tests. Exercise unauthorized, forbidden, missing, conflict, server error, malformed response, timeout and empty success. Assert the expected status, no disclosed bytes or metadata, zero local Git/filesystem actions and identical fixture hashes. Cover owner, editor fork, viewer, outsider and anonymous requests, both route namespaces, ambiguous and single-directory layouts, protected files, symlinked roots and parents, and deletion without permission. Verify authorized saves change only the intended checkout and propagate fork identity.

## 3. Interaction and release decision

The failures are independent. REL-101 applies permanent sandbox ownership to a single failed attempt. SEC-101 substitutes filesystem visibility for an access grant. Both lose the scope of authority before a side effect. A changed shared checkout can be reused by a later authorized build, and that build may fail into destructive cleanup. The direct Next write itself reports no redeployment. No automatic cross-user teardown chain is claimed.

**Release gate:** address both independently. Demonstrate prior-data survival across failed redeployments and denial preservation across every frontend file path before shared use. No newly established third critical finding is needed to justify the block. The direct deletion path and additional deployment triggers expand the reach of the original two findings.

## 4. Preservation record

Baseline SHA-256 of the ordered checksum list for tracked and non-ignored untracked files, excluding only this report, was `0d81fc46731525db4cf9fa9e310e018b79f860b29c188e8a65ec5ea9e129cb7d`. The corresponding docs/audit Markdown, scripts Python and CI subset was `85002e85a0e293462a0955cdd623028aabf63f20296049ed2ea4e881ee1167ce`. The original full audit was `f1977bab294ee79dcf5ce21081eb7ca0ee4a91a119e598b18ea4acae6ea45b68`. These compare repository contents, not ignored runtime state. The sole new file is docs/audit/CRITICAL_FINDINGS_VERIFICATION.md. No changes to implementation, tests, old reports, Git index, history or external resources were performed.
