# API Sandbox Links Project Guide

> Related reading includes the [documentation index](README.md).


This document explains the architecture, data flow, development workflow, security model, operations, testing, and main limitations of API Sandbox Links.

## 1. What the project does

API Sandbox Links is a self-hosted developer platform. A user authenticates with GitHub, selects a repository, creates an isolated sandbox, and receives a browser-accessible preview.

The core relationship is:

```text
User -> Repository -> Sandbox -> Deployment -> Docker container -> Preview
```

The platform itself manages users, projects, memberships, repositories, sandboxes, deployments, files, environment variables, lifecycle state, resource telemetry, and audit information. Code running inside a preview belongs to the repository application and is separate from the platform control plane.

## 2. Main architecture

```mermaid
flowchart LR
  Browser --> Next[Next.js frontend]
  Next --> Go[Go API and gateway]
  Go --> PG[(PostgreSQL)]
  Go --> Redis[(Redis)]
  Go --> Docker[Docker Engine]
  Go --> GitHub[GitHub OAuth and API]
  Docker --> App[Sandbox application]
  Go --> Build[Railpack, Nixpacks, Dockerfile, BuildKit]
  Docker --> Stats[Container statistics]
  Stats --> Redis
  Redis --> Analytics[Telemetry flush and anomaly workers]
  Analytics --> PG
  Browser -->|preview URL| Go
  Go --> App
```

The Go process owns authorization, lifecycle management, deployments, Docker orchestration, preview routing, WebSockets, and persistent state. Next.js owns the user interface and same-origin API adapters. PostgreSQL is the durable source for platform data. Redis is used for short-lived coordination, activity, session revocation, latest statistics, and temporary operation markers. Docker runs application and optional database containers.

## 3. Repository map

| Path | Purpose |
| --- | --- |
| `frontend/app` | Next.js App Router pages and route handlers |
| `frontend/components` | Shared UI such as avatars, logo, project members, settings, analytics, and editor views |
| `frontend/lib` | Authenticated fetch, theme, profile, project state, analytics, and checkout proxy helpers |
| `backend/cmd/server` | Backend entry point and worker startup |
| `backend/cmd/migrate` | Explicit database migration command |
| `backend/cmd/rekey` | Encryption-key rotation utility |
| `backend/internal/api` | HTTP handlers, authorization, sessions, WebSockets, and JSON responses |
| `backend/internal/db` | Models, queries, transactions, lifecycle, memberships, analytics, and migrations |
| `backend/internal/orchestrator` | Repository analysis, build planning, Docker execution, deployment, and telemetry |
| `backend/internal/proxy` | Preview gateway, wake-on-request, and rate limiting |
| `backend/internal/reaper` | Idle, expiry, warning, and telemetry-retention workers |
| `backend/internal/git` | GitHub URL parsing, cloning, editing, committing, pushing, and secret checks |
| `backend/internal/security` | Environment-file protection and secret scanning |
| `backend/migrations` | Embedded PostgreSQL schema migrations |
| `scripts` | Backups, restore, disk/build checks, cleanup, and maintenance tests |
| `docker-compose*.yml` | Development, QA, and production infrastructure examples |
| `traefik` | Edge and preview routing configuration |
| `.github/workflows` | CI, unit tests, smoke checks, and frontend build checks |

## 4. Frontend

The frontend uses Next.js 16.2.11, React 19.2.4, TypeScript 5, Tailwind CSS 4, SWR, Framer Motion, Lucide React, React Hook Form, Zod, react-hot-toast, date-fns, xterm, and xterm-addon-fit.

Important routes include:

| Browser path | Function |
| --- | --- |
| `/` | Public landing page |
| `/login` | Authentication entry |
| `/dashboard`, `/sandboxes` | Sandbox management view |
| `/sandboxes/[id]` | Sandbox workspace, editor, logs, settings, and analytics |
| `/upload` | Repository-backed sandbox creation |
| `/projects` | Project list |
| `/projects/[id]` | Project details, members, repositories, and sandboxes |
| `/profile` | Account details and invitations |
| `/environments/[id]` | Compatibility redirect to the sandbox page |

The `(main)` route group shares authenticated navigation without appearing in URLs. `/sandboxes` reuses the dashboard management page. The theme is stored in browser storage under `asl_theme` and falls back to system preference. `UserAvatar` and `Avatar` accept backend avatar data. The navigation shows initials for a missing URL and hides an image that fails to load. `Logo` renders `frontend/app/icon.svg`.

Next rewrites forward API requests to `BACKEND_URL`, defaulting to `http://localhost:8080`. Sandbox API paths are compatibility aliases for environment paths. Checkout operations use a dedicated proxy so Go remains responsible for path validation, locking, and authorization.

## 5. Authentication and identity

GitHub OAuth requests the `read:user`, `user:email`, and `repo` scopes. The callback validates a ten-minute CSRF state cookie before exchanging the code. User identity, email, GitHub ID, and avatar metadata are upserted in PostgreSQL. The GitHub credential is encrypted at rest and is never returned to the browser.

The `asl_session` HttpOnly cookie contains an encrypted GitHub ID, issue timestamp, and random nonce. Sessions last 30 days. Redis stores revocation markers. Development login is available only outside production when enabled by configuration.

## 6. Projects and permissions

Projects are the collaboration boundary. Membership roles are OWNER, EDITOR, and VIEWER. Pending invitations are separate from active membership.

| Capability | Owner | Editor | Viewer |
| --- | --- | --- | --- |
| View authorized resources | Yes | Yes | Yes |
| View members, logs, and previews | Yes | Yes | Yes |
| Create or modify writable resources | Yes | Yes | No |
| Invite, remove, or change members | Yes | No | No |
| Manage project settings | Yes | Limited by endpoint | No |
| Transfer ownership | Yes | No | No |
| Write checkout files through authorized mutation handlers | Yes | Yes | No |

Backend checks are authoritative. UI hiding is only a usability feature. The project creator receives an ACTIVE OWNER membership. Migration 0015 repairs inconsistent memberships, enforces one active owner, and uses a deferred owner foreign key so ownership transfers remain atomic. Invitations prevent self-invites and duplicate pending records, expire after seven days by default, use single-use tokens, and enforce resend and project rate limits.

## 7. Sandbox lifecycle

Typical states are QUEUED, BUILDING, RUNNING, HIBERNATED, FAILED, EXPIRED, and DELETED.

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> building
  building --> running
  building --> failed
  running --> hibernated
  hibernated --> running
  hibernated --> expired
  running --> deleted
  hibernated --> deleted
```

Creation defaults to a 24-hour lifetime and a 15-minute idle timeout. Idle warnings run every minute, idle checks run every 30 seconds, and hibernated expiration defaults to two hours. Preserved workspace data defaults to seven days. A running sandbox can be woken through the gateway when the requester is authenticated and authorized. Expired resources may be restored only when the retained checkout still exists and the caller satisfies the endpoint's ownership requirements.

## 8. Builds and execution

Builder precedence is explicit Dockerfile, detected Dockerfile, legacy runtime strategy, and Railpack automatic selection. Railpack is the normal default. Nixpacks remains selectable as a deprecated explicit option. Builder configuration can specify root directory, runtime, install command, build command, start command, port, health checks, and environment values.

The orchestrator analyzes manifests and source files, resolves language and runtime, creates a build plan, stages a context, invokes the selected builder, starts the container, probes readiness, and records deployment telemetry. The default container limits are 512 MiB memory, 0.75 CPU, and 256 PIDs. Logs use rotating JSON files with 10 MiB segments and three files. Deployments have a 20-minute timeout.

Optional sidecar databases support PostgreSQL 16, MySQL 8, and file-based SQLite workflows. The platform PostgreSQL database is separate from application sidecars. The deployer can provide common `DATABASE_URL`, `PG*`, `MYSQL_*`, and `DB_*` variables, but an application may require additional names.

## 9. Editing, Git, and secrets

The editor changes a backend checkout. Saving a file is separate from committing it. The commit endpoint stages and commits locally, and pushing is a separate remote operation. The normal push target is a new branch. Direct updates to the original branch require explicit opt-in and remain subject to GitHub permissions and branch protection.

Environment values are encrypted at rest, masked by default, and protected by role checks. Upload supports merge, upsert, and replace behavior. Protected environment files are not treated as ordinary editable files. Secret scanning runs during relevant Git operations. If a secret is published, rotate it and inspect Git history.

## 10. Resource analytics

Telemetry uses Docker stats streams and gateway-forward counters. The collector calculates CPU from container and system CPU deltas, memory from cgroup usage with reclaimable cache handling, network from RX/TX counter deltas, workspace disk from logical checkout file sizes, request activity from gateway forward attempts, and uptime from the current Docker start time.

Snapshots are persisted in PostgreSQL at a configurable interval, normally 30 seconds. Redis holds the latest frame briefly. Five-minute rollups use duration-weighted gauge averages. Missing data is represented as unavailable, while a measured zero remains zero. Hibernation and expiration retain history during the configured retention period. Deleted resources lose normal listing access.

## 11. Anomaly detection

The detector uses deterministic robust-v1 rules. It uses medians, MAD, configurable safety thresholds, sustained-evidence requirements, deployment history, and Docker restart evidence. It detects memory spikes, CPU spikes, sustained CPU usage, restart frequency, repeated build failures, network changes, and HTTP forward-count changes.

Cold-start sandboxes are explicitly marked as lacking sufficient history. Duplicate unresolved episodes are suppressed. Anomaly records explain the metric, baseline, observed value, expected range, severity, method, model version, and status. Acknowledging or resolving an anomaly changes its report status only. No anomaly path restarts, deletes, hibernates, or mutates a sandbox. Isolation Forest is not currently trained or invoked.

## 12. Database

The schema is PostgreSQL and migrations are embedded into the Go binary. Key tables include users, repositories, sandboxes, deployments, sandbox environment variables, sandbox databases, projects, project members, project invitations, project repositories, project sandboxes, audit events, resource snapshots, resource rollups, sandbox baselines, and sandbox anomalies.

Migrations 0001 through 0015 establish the initial schema, lifecycle corrections, collaboration, profile fields, telemetry, analytics, and membership integrity. PostgreSQL 14 or newer is needed for analytics date bucketing. Schema version and dirty state should be checked before diagnosing migration failures.

## 13. Configuration

Required platform values are `DATABASE_URL`, `REDIS_URL`, and `SECRETS_ENCRYPTION_KEY`. Production also requires GitHub client credentials and the OAuth callback URL.

Important settings include:

| Variable | Default |
| --- | --- |
| `BACKEND_PORT` | 8080 |
| `GATEWAY_PORT` | 8090 |
| `FRONTEND_URL` | http://localhost:3000 |
| `SANDBOX_BASE_DOMAIN` | sandbox.localhost |
| `BUILDER` | railpack |
| `MAX_LIFETIME_SECONDS` | 604800 |
| `MAX_ACTIVE_SANDBOXES_PER_USER` | 3 |
| `MAX_RUNNING_SANDBOXES` | 6 |
| `BUILD_CONCURRENCY` | 2 |
| `STATS_INTERVAL_SECONDS` | 30 |
| `STATS_RETENTION_DAYS` | 7 |
| `ANOMALY_WINDOW_MINUTES` | 60 |

Configuration is loaded from the process environment and local dotenv files. Keep credentials, encryption keys, OAuth secrets, and database URLs out of source control and client-side variables.

## 14. Local development

The development Compose file provides PostgreSQL 16, Redis 7, Traefik, and rootless BuildKit. Published ports are PostgreSQL 5434, Redis 6380, BuildKit 1234, Traefik HTTP 80, and Traefik dashboard 8081. QA uses 5433, 6381, 1235, and 8091/8092. Production values are defined by the production Compose and Traefik files.

```bash
docker compose -f docker-compose.dev.yml up -d
cd backend
go run ./cmd/server
```

In a second terminal:

```bash
cd frontend
npm ci
BACKEND_URL=http://localhost:8080 npm run dev
```

Health checks are `GET /api/health` and `GET /api/ready`. Readiness checks PostgreSQL, Redis, and Docker. It does not prove GitHub OAuth, BuildKit, preview routing, or application readiness.

## 15. Operations and recovery

The server starts workers for warnings, idle checks, expiry, telemetry flushing, anomaly evaluation, and retention cleanup. It recovers stuck deployments and reconciles orphaned Docker containers on startup. SIGINT and SIGTERM trigger bounded shutdown.

Use the scripts in `scripts/` for PostgreSQL backup and restore, key rotation, BuildKit inspection, disk maintenance, orphan-network cleanup, and smoke verification. A database backup alone does not include encryption keys, checkout files, sidecar volumes, GitHub configuration, or Traefik configuration. Test recovery on an isolated copy.

## 16. Testing

Routine checks are:

```bash
(cd backend && go mod verify && go vet ./... && go test -count=1 ./...)
(cd backend && go build ./cmd/...)
(cd frontend && npx tsc --noEmit && npm run lint && npm test && npm run build)
git diff --check
```

Optional end-to-end suites use the `smoke` and `analytics_integration` Go build tags. Some tests can launch Playwright Chromium when `ANALYTICS_BROWSER=1` or `MEMBERS_BROWSER=1`. These tests require Docker, disposable databases, a builder, and appropriate local dependencies.

## 17. API overview

The protected Go API includes:

- Authentication: `/api/auth/github`, callback, development login, logout, and `/api/me`.
- Projects: CRUD, ownership transfer, members, invitations, repositories, sandboxes, and activity.
- Invitations: list, accept, reject, revoke, resend, and management.
- Sandboxes: CRUD, logs, restart, deploy, branch, lifecycle, restore, settings, environment variables, files, Git metadata, commit, and WebSockets.
- Analytics: aggregate reports and anomaly acknowledgement/resolution.

The complete route definitions are in `backend/internal/api/router.go`. Frontend route handlers in `frontend/app/api` adapt some requests to the Go API.

## 18. Troubleshooting principles

First identify which layer returned the response: browser, Next.js, Go API, gateway, or the sandbox application. Check the request method, URL, status, redirect location, service working directory, branch, build timestamp, and sanitized logs.

Common distinctions:

- A platform dashboard 404 is different from an application route 404.
- A successful local commit does not prove a GitHub push.
- A running container does not prove application readiness.
- An empty analytics result is different from unavailable telemetry.
- A pending invitation is not an active member.
- A sandbox URL is not the same as the platform workspace URL.
- A restart of an expired sandbox creates a new child record.

Do not expose session cookies, OAuth tokens, encryption keys, database URLs, environment values, Docker socket details, or private build logs while debugging.

## 19. Known limitations

The analytics detector is statistical and deterministic. It has no deployed machine-learning model. HTTP analytics see gateway-forwarded requests only. Disk analytics measure logical checkout files, not Docker image layers or sidecar volumes. Restart observations can miss very short-lived containers. Multiple backend instances require additional coordination for process-local rate limits, build slots, locks, and checkout access.

The optional Gemini client is server-side and gracefully disabled without an API key. Its presence does not mean that the product has a general autonomous AI development feature. Some frontend compatibility handlers exist for older routes, so always trace the active Next rewrite and Go route before adding a new API.

## 20. Useful references

- [Project README](../README.md)
- [Setup guide](SETUP.md)
- [Architecture](ARCHITECTURE.md)
- [API notes](API.md)
- [Database notes](DATABASE.md)
- [Security](SECURITY.md)
- [Lifecycle specification](LIFECYCLE.md)
- [Runbook](RUNBOOK.md)
- [Analytics and anomaly detection](analytics/RESOURCE_ANALYTICS_AND_ANOMALY_DETECTION.md)
- [Backend router](../backend/internal/api/router.go)
- [Frontend package manifest](../frontend/package.json)
- [Backend module manifest](../backend/go.mod)
