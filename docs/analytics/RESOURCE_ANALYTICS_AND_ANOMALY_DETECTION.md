# Resource analytics and anomaly detection

> Related reading includes the [documentation index](../README.md) and [project guide](../PROJECT_GUIDE.md).


## Where to find it

The Next.js routes `/sandboxes` and `/dashboard` share the management list. Expand **Trends & anomalies** for the analytics filters and charts. The sandbox selector works for shared projects too. List search only filters the management cards. The **Analytics** tab at `/sandboxes/[id]?tab=analytics` scopes the same report to a single sandbox. Existing detail-page permissions still apply.

## Data flow

1. The orchestrator reuses its Docker Stats stream per running application container. Deploy and wake can start streams. The flush worker reconciles the running set after a server restart. Stream closure, cancellation and container replacement retire old readers. The worker excludes destroyed, failed, expired and hibernated targets.
2. The collector feeds the existing live WebSocket and writes a latest frame to Redis with a 10-second TTL. The gateway counts requests about to be forwarded with an in-process counter. Neither browser refreshes nor the reporting API call Docker. Docker inspection at stream startup and approximately once per minute supplies start time, configured memory and restart count.
3. The Go flush worker validates sandbox, container, stream and freshness. It differences counters against the last successfully stored frame. It writes PostgreSQL snapshots and recomputes only affected five-minute rollups in one transaction. The first frame supplies gauges. Rates and traffic require a preceding frame. A reset, generation change or excessive gap starts a new series. Redis outages leave gaps.
4. A separate Go worker reads PostgreSQL telemetry and deployment history. It writes only baseline metadata and anomaly episodes. It has no sandbox control interface. The analytics API reads scoped aggregates and accepts status annotations. Errors are isolated from the management page and lifecycle.
5. The shared React component refreshes every 30 seconds using SWR. SVG charts keep empty time buckets visible. A dash represents missing data. A measured zero is numeric.

## Measurements

| Field | Definition and coverage |
| --- | --- |
| CPU | 100 × change in container CPU time × online CPUs / change in system CPU time. Per-CPU array length is the fallback. Missing CPU counts, invalid predecessors and nonpositive system deltas yield no reading. One fully used core is 100%. |
| Memory | Container cgroup usage less reclaimable memory using total_inactive_file, inactive_file or legacy cache, in that order. Invalid subtraction falls back to usage. The limit comes from Docker HostConfig.Memory. Unlimited containers have no reported limit or percentage. |
| Memory percentage | 100 × sum of usage / sum of configured limits for observations with both values. |
| Workspace disk | Logical byte lengths of regular files in the configured sandbox checkout, including checkout metadata. A rooted walk skips symlinks, refuses invalid subdirectories and discards incomplete scans. Results are cached for a minute. This excludes image and writable layers, database volumes, host free space and allocation overhead. Sparse files and hard links can differ from physical disk use. |
| Network | Changes in cumulative RX and TX bytes summed across application container interfaces. Charts show bytes per bucket. Detection divides the combined change by observed seconds. Interface changes can interrupt counter continuity. |
| HTTP | Gateway forward attempts observed during complete intervals. Includes requests whose upstream later fails. Direct traffic, requests served before forwarding, and unobserved intervals are excluded. HTTP detection uses this counter exclusively. |
| Uptime | Report end minus Docker State.StartedAt for a current container. The displayed value can lag a restart until inspection. |
| Lifecycle | Existing sandbox status determines current eligibility and filtering. Retained resource rows describe running intervals. There is no synthetic idle load or separate reconstruction of historical state transitions. |

## PostgreSQL and aggregation

Migration `0014_resource_analytics` uses the embedded migration runner. PostgreSQL 14 or newer is needed for date_bin. Apply this migration before running the new workers. The down migration drops analytics tables and discards incomplete rows that the old non-null columns cannot represent.

- `resource_snapshots` keeps its unique sandbox/time key. Measurements are nullable. New fields store duration, container ID and start, runtime, workspace bytes, request count and restart delta. Container IDs stay internal. Older rows with unknown sampling duration remain available to the original history endpoint and are excluded from the new aggregates.
- `resource_rollups` stores per-sandbox, UTC bucket and runtime weighted sums, denominators, peaks and traffic totals. Upserts make retries idempotent.
- `sandbox_baselines` stores last evaluation time, contiguous sample count and readiness. The detector recomputes its baseline from observations.
- `sandbox_anomalies` stores episode UUID, sandbox, type, severity, first detection, last observation, metric, observed value, baseline, expected bounds, method, model version, explanation and status. A partial unique index allows one unresolved episode per sandbox and type. Timestamp and deployment indexes support sweeps and history reads.

Time ranges use observation end timestamps in UTC. One-hour reports use raw points. Longer reports combine the first partial five-minute bucket from raw data with precomputed buckets, including the open bucket. Each gauge average is the sum of value × measured seconds divided by that metric's measured sandbox-seconds. Peaks are the maximum individual samples. RX, TX and requests are sums of valid interval deltas. Intervals crossing a boundary belong to the bucket containing their end. Traffic totals can undercount during gaps. Current sums use each reporting running container's latest matching sample within two intervals plus ten seconds. The overview reports the number of running sandboxes with each measurement. A partial sum covers only those reporting. For example, if one sandbox reports memory without a limit, it contributes to the byte total but is excluded from the percentage. The API exposes these denominators in `current.running`, `cpu_count`, `memory_count`, `disk_count`, `limit_count` and `paired_count` (usable memory and limit pairs). Runtime and state selectors scope sandboxes by current metadata. Historical grouping uses the recorded runtime.

## Settings

Integer environment settings are clamped to these ranges.

| Setting | Default | Range |
| --- | ---: | ---: |
| STATS_INTERVAL_SECONDS | 30 | 10–120 |
| STATS_RETENTION_DAYS | 7 | 7–90 |
| ANOMALY_WINDOW_MINUTES | 60 | 10–1440 |
| ANOMALY_MIN_SAMPLES | 20 | 8–120 |
| ANOMALY_MAD_THRESHOLD | 4 | 3–12 |
| ANOMALY_RESTART_COUNT | 4 | 2–100 |
| ANOMALY_FAILURE_COUNT | 3 | 2–100 |
| ANOMALY_COLD_CPU | 95 | 50–10000 |
| ANOMALY_COLD_MEMORY | 95 | 75–100 |

The interval controls persistence and evaluation. Docker still emits the existing live feed roughly once per second. The hourly snapshot reaper removes old raw points, rollups, baseline metadata and episodes by last observation. Expiry and hibernation retain history. Manual deletion immediately removes listing access. Hard deletion cascades. The public API exposes at most seven days even with longer retention.

## Detector version robust-v1

Resource rules use up to 240 recent consecutive intervals for the same runtime and container start. Three newest intervals are held out. For each signal, valid older points must meet the minimum sample count. Choose a window long enough for that count plus three. A sandbox is marked ready only when all signals have enough history and a current measurement.

- The baseline is the median. The margin is the maximum of the configured multiplier × 1.4826 × median absolute deviation, 25% of the median, and a noise floor. Floors are 15 CPU percentage points, 10 memory percentage points, 1024 bytes/s and 0.2 forwarded requests/s. The lower bound is clamped at zero.
- A high observation triggers a warning. Three consecutive high readings distinguish sustained CPU consumption. Critical severity requires three high intervals and current CPU ≥90%, memory ≥95% or traffic above three times the upper bound. Three consecutive unusually low traffic intervals yield INFO. Missing observations cannot establish a sustained excursion.
- During cold start only three consecutive readings above the configured CPU or memory safety threshold produce warnings. Traffic rules wait for history. An empty alert list does not establish normality.
- Frequency rules examine up to 200 recent completed attempts in the configured window. Successful manual, save and GitHub redeployments count alongside observed Docker restart-count increases for the same container. Initial creations, forks and uptime changes alone do not count. Unobserved restart counters can miss short-lived containers. Build-failure events cover failed deployment attempts, including configuration, build, provisioning and startup failures. The explanation includes the latest available stage, builder and runtime from a fixed vocabulary. A threshold crossing is a warning and twice the threshold is critical.
- Repeated evidence updates an open episode. Acknowledgement keeps it open. Resolution closes it, and a replay of the same evidence cannot reopen it. A CPU spike that becomes sustained keeps its event ID and acknowledgement. After three quiet sampling intervals, frequency alerts can close when the count falls below threshold. Resource alerts require three consecutive in-band observations of the affected metric. Missing measurements, including gaps after hibernation, cannot establish recovery. Traffic recovery requires a historical baseline. Resolution records detector or operator status and makes no change to the sandbox.

Isolation Forest was considered for multivariate behaviour. Short container lifetimes, changing generations and missing counters make a representative training set and false-positive calibration necessary first. No ML model is trained, shipped or invoked. Evaluate any future model on held-out workloads against the existing rules before enabling it.

## Protected API

`GET /api/analytics` accepts optional query fields.

| Field | Allowed values |
| --- | --- |
| range | 1h (default), 6h, 24h, 7d with 1, 5, 15 and 120 minute buckets respectively |
| sandbox | Sandbox UUID |
| runtime | Lowercase runtime label, up to 48 allowed characters |
| state | queued, building, running, failed, hibernated, expired |
| severity | INFO, WARNING, CRITICAL |
| type | cpu_spike, cpu_sustained, memory_spike, network, http, restarts, build_failures |
| page | 1–500, 20 episodes per page |

The response contains `since`, `until`, `step_seconds`, `interval_seconds` and `report`. The report includes `current`, `summary`, `series`, `runtimes`, `counts`, `events` and `can_manage`. Severity and type affect event counts and pages only. Events are filtered by last observation. Critical and warning counts include open episodes only.

`PATCH /api/analytics/{sandboxUUID}/{anomalyUUID}` accepts a JSON object with a single status of `acknowledged` or `resolved`. Success returns the status object. Invalid filters or bodies return 400. Authentication is required. An inaccessible individual report returns 404. Authorization failures prevent updates. Unavailable reporting returns 503.

All reads reuse the sandbox listing predicate in a repeatable-read transaction. Project creators and active members see project sandboxes. Unlinked sandboxes require direct repository ownership. Event changes require editor or owner rights and recheck visibility and role in the update. No global admin bypass is added. The API excludes secrets, file contents, raw build errors, logs and Docker identifiers. Reports use private no-store caching.

## Capacity and verification

At 30 seconds a continuously running sandbox generates about 2,880 raw rows and 288 rollups per day. The orchestrator caps simultaneous streams at 64. Excess targets remain unmonitored until capacity opens. Four workers process Redis and disk reads with a three-second context per target. Inserts use batches of 200. Target lookups and snapshot writes each have a five-second timeout. Each detection sweep uses a fixed UTC cutoff for both operational events and resource samples. Detector scans use keyset pages of 64 with a four-second target timeout. Report queries have a five-second deadline. The design assumes a single orchestrator and gateway per Docker host. Multiple independent writers would require coordinated stream ownership and distributed request counts.

Run the following from the repository root.

```sh
(cd backend && go test ./...)
(cd frontend && npm test)
(cd backend && go test -tags analytics_integration -run '^TestAnalyticsStack$' -count=1 -timeout 150s ./test/e2e)
```

The integration test needs a local Docker socket and cached postgres:16-alpine, redis:7-alpine and node:20-alpine images. It creates disposable containers and a temporary checkout. It exercises real Docker samples and a burst of gateway requests after an idle baseline, plus isolated fixtures for weighting, authorization and failure history. Set ANALYTICS_BROWSER=1 with Playwright available to Node, CHROME_BIN pointing to Chrome and frontend dependencies installed to include the browser flow. It runs a temporary Next.js copy against the test API. The test never targets a deployed application.
