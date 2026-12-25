# Critical remediation report — REL-101 and SEC-101

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


## Decision

**NO-GO for production.** The two confirmed code paths have been changed and exercised offline. Independent review and disposable integration validation remain outstanding. This report supplements FULL_PROJECT_COMPLETENESS_AUDIT.md and CRITICAL_FINDINGS_VERIFICATION.md. Neither historical verdict has been edited.

## Baseline and scope

Working copy `/home/swordrookie/apps/api-sandbox-links-dnsexit-work`, branch `intelligence`, HEAD `81b1fc25eafa01ef5960d4d15ea378d55371aa3b`. The original unstaged workflow, inspect_buildkit.py and test_prune_disk.py changes and untracked full audit, critical verification and R4CE A/B/C reports remain in place. The previous reports describe a different scope from this patch. No schema migration, new service, new module dependency or workflow change is required.

## REL-101 — failed redeployment could destroy existing data

**Before.** Save, apply-environment, manual, fork and initial deployment share DeploySandbox. Its error handler ran TeardownSandbox even before replacement. The sandbox label spans generations and services. Full teardown includes persistent database volumes, sidecar metadata, encrypted variables and transient state. Early removal of the prior app also defeated rollback. Fork failure had an additional teardown call.

**After.** The following locations are relative to backend.

- internal/api/actions.go, files.go, env_vars.go, fork.go and router.go route manual, save/delete, environment and fork work to the deployment coordinator. Manual work now participates in server shutdown. Fork failure retains provisioned child data. Intentional destruction and scheduled expiry still have their own lifecycle paths.
- internal/orchestrator/deploy.go, lifecycle.go and teardown.go separate the sandbox from an attempt. DeploySandbox excludes overlapping work per sandbox in one deployer, refreshes SQL state, stages missing clones privately, and uses a fresh deployment ID for the image, app name and labels. A failed clone cleans its private staging path. An existing checkout stays in place. The application is built with the requested image identity, configured, started and probed before selection. The gateway selects the SQL runtime. Direct Traefik auto-routing is disabled on attempt containers to avoid publishing a candidate prematurely.
- internal/db/queries.go SetBuildState applies only without a current container. FinishDeployment claims the pending/building attempt and atomically writes the deployment outcome and applicable sandbox changes. Activation locks and checks the existing container, lifecycle version, subdomain and tombstone. An occupied sandbox retains its runtime on failure. Build results go to deployment history without replacing user build settings with generated telemetry. Failed edits remain saved for retry.
- Failure cleanup uses deploymentAttempt.discard with its own timeout, exact sandbox, app and attempt labels, and a non-forced attempt image removal. It cannot select sidecars or volumes. A failed activation gets a pointer readback. When neither activation nor failure can be established the candidate is preserved. Only after successful activation does retireApp inspect and retire the old app. A cleanup failure is surfaced or logged without undoing activation.
- internal/orchestrator/sidecar_database.go registers encrypted connection metadata before startup. Retry can start an owned stopped sidecar. Provisioning errors preserve volumes. Fork-specific provisioning still has separate rollback of a newly allocated copy. No migration of existing volumes is attempted.
- internal/orchestrator/stats.go guards collector identity. Redis activity refresh happens after activation and failure is logged. internal/orchestrator/docker_client.go supplies the store boundary. cmd/server/main.go orders stuck-attempt recovery before orphan reconciliation. Reconciliation checks the terminal attempt and re-reads the active pointer before retiring a superseded labelled app.

## SEC-101 — frontend checkout fallback could bypass backend authorization

**Before.** A frontend colocated with checkouts could resolve directories after a denial or transport failure. Delete operated directly. Local Git handlers could infer repository identity from filesystem layout. Authentication and filesystem visibility were insufficient evidence of permission.

**After.** frontend/lib/checkout-proxy.ts is shared by frontend/app/api/environments/[id] routes file, files, files/delete and git/{branch,branches,checkout,log,pull,status,untrack} (each route.ts). The existing sandbox rewrite reaches these handlers. They delegate to fixed backend operations with validated IDs, credentials and no caching, redirects or local retries. Upstream responses retain status, body and fork headers. Transport failures produce 502 or 504. No direct frontend checkout, archive, rename/move, upload or download fallback was retained. Sandbox rename concerns metadata. Commit already routes to Go.

- backend/internal/api/router.go, files.go, files_linux.go and files_other.go use the existing authenticated sandbox role checks. Direct ownership is derived via the repository join. Active collaboration permits viewer reads and editor copy-on-write. Delete requires mutation permission, rejects protected paths, and supports regular files and empty directories only. Save and delete acquire workspace locks and schedule redeployment. Unsupported file moves have no route.
- Checkout selection uses the server-side subdomain, a real directory under the configured root, and an identity comparison. Missing roots no longer cause read-time cloning. Editor reads reject links and special files. Linux openat2 pins path resolution beneath the root. Deletion and hardlink breaking pin the parent and unlink relative to it. Git internals are excluded. env_vars.go uses the same strict reads for template discovery. Secure reads and deletion require Linux support.
- backend/internal/api/checkout_git.go and commit_push.go authorize metadata and mutations, lock checkout work and require a local Git directory. internal/git/git_ops.go and secret_guard.go avoid ancestor discovery. Untracking updates the index without rewriting the working file. Branch operations require valid local references and clean worktrees. Forced checkout is refused. Pull has no implemented backend operation and now returns an upstream error instead of simulated success. A copy without Git metadata cannot perform Git operations.

## Regression evidence

- backend/internal/orchestrator/deploy_preservation_test.go runs the real deployer, runner and Docker SDK with a socket-free HTTP transport, a synthetic store, fixture builder and controlled readiness probe. Cases cover first build, planning, build, encrypted configuration preparation, create, start, readiness, SQL activation, failed cleanup and repeated reconciliation, save, apply, successful switch, uncertain commit, overlapping attempts, cancellation, repeated discard and explicit teardown. Assertions inspect API deletion targets, app/sidecar identities, synthetic volume contents, ciphertext and status. The explicit teardown control exercises permanent deletion in the double.
- backend/internal/api/checkout_security_test.go drives the router with encrypted synthetic cookies and real temporary checkout files. Owner, viewer, outsider and anonymous cases cover content, tree, Git metadata, branch denial, writes, deletion, path escapes, unsupported move, symlink substitution and adjacent checkout preservation. Save and environment application dispatch to a deliberately failing coordinator. Separate deployer tests cover those trigger values. TestCheckoutParentSwap races directory replacement against read and unlink. Existing editor fork and filesystem tests were retained.
- frontend/lib/__tests__/checkout-proxy.test.ts exercises eleven exported handlers with a controlled fetch boundary. It checks invalid IDs, 401/403/404/409/500, success, timeout, unavailability, single delegation, credential forwarding, no local filesystem/process imports, empty results and fork headers. These are route tests without a live Next server.

## Reproduction and results

Run in Bash from the working root with the existing dependencies and a writable temporary Go cache. The selected Go suite and frontend tests/typecheck passed before implementation (18 frontend tests). During development a fixture incorrectly marked an unrelated deployment terminal and an import guard matched the query key "path". Both test assertions were corrected and rerun. Final commands below passed with exit 0.

```bash
(
  cd backend || exit 1
  export GOCACHE="$(mktemp -d)/cache" GOPROXY=off GOTOOLCHAIN=local ASL_TEST_DATABASE_URL='' GOFLAGS=-mod=readonly GOTELEMETRY=off
  go test -race -count=1 -run 'TestDeployPreserves|TestAttemptCancellation|TestExplicitPermanent|TestCheckout' ./internal/{api,orchestrator}
  go test -count=1 -skip 'TestAnalyzer_KrishiSenseFixture|TestWaitHealthyRequiresSuccessfulHTTPResponse|TestNative|TestDeployLifecycle' ./internal/...
  go vet ./...
)
(
  cd frontend && node_modules/.bin/vitest run --no-cache && node_modules/.bin/tsc --noEmit --incremental false && node_modules/.bin/eslint lib/checkout-proxy.ts lib/__tests__/checkout-proxy.test.ts app/api/environments/\[id\]/{file,files,files/delete,git/*}/route.ts
)
gofmt -l $(git ls-files -mo --exclude-standard backend | grep '\.go$')
git diff --check
git diff --cached --exit-code
```

Focused race tests passed in both packages. The selected offline Go run passed in 10 packages with tests. Five packages had no test files. Vitest passed 30 tests in five files. TypeScript, scoped ESLint and vet passed. Formatting produced no outstanding files. The skip filter excludes an optional host checkout probe, a listener test, native compilation and database lifecycle integration cases. No claim of full system coverage is made.

## Remaining risks and release gates

1. Independently review the final diff including untracked sources. Exercise actual PostgreSQL transaction rollback, contention, lost acknowledgements and recovery with isolated Docker, Redis and gateway fixtures. Verify routing, encrypted metadata, real volume contents and expiry versus deploy. No production or live exploit tests were run.
2. Coordination assumes one active backend. A busy submission can be refused or coalesced and may need retry. Two generations can briefly consume capacity and contact the same database. Application writes and migrations cannot be rolled back by a runtime switch. No power-loss atomicity across Docker and SQL is claimed.
3. On ambiguous activation inspect the database pointer, deployment outcome and container labels before retrying. Preserve both until ownership is established. Interrupted provisioning, missing sidecars, old unlabelled apps, private clone remnants and dangling images may require operator reconciliation. Never use full teardown as a retry mechanism.
4. Keep the frontend account off checkout storage. Verify both URL namespaces in a real two-user installation. Workspace locks do not constrain arbitrary host writers. Descriptor-relative unlink protects the parent but cannot freeze the final name. Git uses path-based library operations after validation and needs a trusted checkout parent and Git metadata. Review concurrent external writers, branch metadata update failures and editor fork permissions before release. Existing copy-on-write shares repository lineage. No live cross-tenant exploitability claim is made.
5. Deploy frontend and backend together. Verify client handling of missing checkouts, unsupported pull, local-only branches, nonrecursive deletion and failures. Do not roll back to a frontend with direct filesystem access or a deployer with destructive failure cleanup.

No staging, commit, push, deployment, live database or Docker operation was performed. Existing R4CE source and workflow fingerprints matched the starting values. Historical evidence remains separate.
