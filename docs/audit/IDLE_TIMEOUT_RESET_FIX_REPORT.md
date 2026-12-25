# Idle inactivity and hibernated expiration reset

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


## Result

Implemented and verified offline on intelligence at 81b1fc25eafa01ef5960d4d15ea378d55371aa3b, with the existing uncommitted remediation work retained. No migration, new infrastructure, deployment, commit or push. Live multi-instance integration remains unverified.

## Root cause and previous flow

EnvironmentSettings sent the complete form through the Next.js settings PUT proxy to handleUpdateSettings. Owner authorization was followed by UpdateLifecycleConfig. The database idle duration changed but IdleReaper and the lifecycle status endpoint used the old Redis TTL. Per-user activity keys could also carry a longer old duration. Hibernated expiration was calculated from the original hibernated_at even on unrelated saves. The expiration worker performed teardown before checking the SQL lifecycle version. IdleReaper stopped a container before confirming current state. Both workers poll rather than registering per-sandbox timers. The UI polls lifecycle status through SWR. Log WebSockets do not own either countdown.

## Changes and files

All backend paths below are relative to backend/internal.

- api/actions.go and api/store.go validate settings and return the committed sandbox plus idle time remaining. Manual deletion rejects updates. The existing separate name change remains outside the lifecycle transaction. Timeout values must be integer seconds of at least 60, within PostgreSQL integer and Go duration bounds respectively. The form's existing choices are unchanged.
- db/queries.go and db/lifecycle.go replace the previous separate read and unconditional update with WithLifecycleLock, LifecycleSettings.Apply and explicit transition methods. The transaction reads the current row FOR UPDATE. The reference time is sampled after acquiring that lock, just before writing. A version-qualified update persists changed columns together. A failed write, lost version check or commit error prevents a success response.
- RUNNING plus changed idle timeout records last_request_at and increments lifecycle_version. Both the status endpoint and worker compute the deadline as the later of the saved reference and the latest Redis activity timestamp, plus the current idle duration. The original Redis expiration time has no authority over that calculation. Every per-user touch writes the aggregate marker. Subsequent genuine traffic can extend the window.
- HIBERNATED plus changed expiration records hibernated_at at save time and expires_at at that time plus the new duration, with a version increment. Changing idle alone leaves these fields unchanged. In RUNNING the expiration setting stays dormant until hibernation. EXPIRED, BUILDING and FAILED accept configuration without starting either countdown. Identical saves and workspace retention edits do not advance either timer. When both durations change in one save only the relevant countdown starts.
- cache/redis.go and reaper/idle_reaper.go use the activity timestamp, check active-operation protection, and validate the current generation and container under lock before stopping. Older grace markers cannot override a reset. Grace is measured from its start for 60 seconds, instead of treating an existing marker as proof that grace elapsed. Poll cadence, grace, activity and protected operations can delay hibernation beyond the inactivity deadline.
- reaper/expiry_reaper.go rechecks version, state and the persisted deadline before any teardown. proxy/wake_middleware.go serializes wake and readiness with these operations. Successful wake clears hibernation and expiration and starts a new idle window. A later hibernation starts a fresh expiration window.
- frontend/components/EnvironmentSettings.tsx separates draft selections from confirmed values. Only edited durations are submitted. The component publishes the confirmed response to the shared lifecycle cache, then revalidates. Errors leave the draft available for retry. Workspace retention remains a distinct policy.

## Consistency and recovery

PostgreSQL stores the reset reference and configuration in the same transaction. Redis is transient. Warning and grace cleanup after commit is best effort. A failed cleanup cannot shorten the persisted window. IdleReaper defers stopping if Redis activity or operation status cannot be established. Status can fall back to the persisted reference during an outage and may then lack later activity. Expiration uses PostgreSQL independently. No new queue or timer service is required.

Workers hold the row lock across runtime actions to prevent stale destructive callbacks. A concurrent save that wins the lock supersedes the selected worker generation. If a worker wins first, the save applies to its resulting state. All backend instances must use the updated protocol. This requires synchronized host clocks and sufficient SQL connection capacity during slow runtime calls. SQL rollback cannot undo Docker actions after a process crash or commit failure. External runtime recovery in this window remains an operational risk. An active timer reset increments the lifecycle version, so an in-flight deployment using the existing version guard may need a retry.

## Regression evidence

- api/mock_store_test.go and api/timeout_settings_test.go exercise authenticated settings requests, all six requested states, invalid durations, failed persistence, unchanged saves and unrelated changes.
- reaper/timeout_reset_test.go exercises the production decisions with deterministic clocks and controlled storage, activity and runtime boundaries. After 12 minutes of a 15-minute window, saving 30 gave 30 fresh minutes. After 20 of 30, saving 5 gave 5 fresh minutes. After 90 minutes of 2 hours, saving 4 hours gave 4 fresh hours. After 3 of 4 hours, saving 1 hour gave 1 fresh hour. Tests reject stale callbacks, check the new deadline, reconstruct from serialized fields, simulate an unavailable cache, race two saves with each worker, cover worker-first ordering, wake and re-hibernation.
- reaper/expiry_reaper_test.go now checks stale jobs make zero teardown calls. proxy/wake_middleware_test.go adapts the gateway fixture to the locked interface. cache/timeout_test.go tests stale grace replacement and the grace boundary through a Redis command hook.
- db/lifecycle_test.go captures production GORM PostgreSQL-dialect updates without connecting to a server. A separate temporary SQLite exercise executed both generated statements, committed, closed and reopened the databases. From 17:46:40 UTC the calculated idle deadline was 18:16:40 and persisted expiration was 21:46:40. A replay with the old version matched zero rows.

## Validation

These commands exited 0 using cached dependencies and an empty ASL_TEST_DATABASE_URL.

```bash
# backend
go test -race -count=1 -run 'TestLifecycle|TestTimeout|TestReset|TestExpiryReaper|TestManualDeletion|TestDeployPreserves|TestCheckout' ./internal/{api,cache,db,orchestrator,proxy,reaper}
go test -count=1 -skip 'TestAnalyzer_KrishiSenseFixture|TestWaitHealthyRequiresSuccessfulHTTPResponse|TestNative|TestDeployLifecycle' ./internal/...
go vet ./...
go test -v -run 'TestLifecycleTimerSQL|TestResetRejectsStaleGrace' ./internal/{db,cache}
# frontend
node_modules/.bin/eslint components/EnvironmentSettings.tsx
node_modules/.bin/tsc --noEmit --incremental false
node_modules/.bin/vitest run --no-cache
# repository root
git diff --check
git diff --cached --exit-code
```

Six packages passed the focused race checks. Twelve packages with tests passed the selected offline Go suite. The filter omits the host checkout probe, local HTTP listener, native compilation and database-dependent deployment lifecycle tests. Vitest passed 32 tests in six files. The initial component lint identified unused bindings, explicit any types and an impure render-time clock initializer. The final scoped lint and type check passed. Changed Go files were formatted and gofmt -l reported no files.

No live PostgreSQL lock contention, Redis failover, actual Docker stop/wake/teardown or end-to-end browser settings interaction was tested. The PostgreSQL server and Redis server executables were unavailable locally. SQLite and controlled test doubles do not verify PostgreSQL locking or recovery across infrastructure failures. Independent integration validation remains recommended.
