# API Reference — Control Plane & BFF

> Related reading includes the [documentation index](README.md) and [project guide](PROJECT_GUIDE.md).


The platform exposes two coordinated API layers:
1. **Control Plane (`http://localhost:8080`)**: Core Go backend handling sandbox orchestration, Docker lifecycle, database sidecars, and live WebSockets.
2. **Frontend BFF (`http://localhost:3000/api`)**: Next.js App Router handlers providing Workspace Project scoping, team member management, and local Git operations.

---

## 1. Authentication & Session Conventions

- **Session Cookie (`asl_session`)**: Contains an AES-256-GCM encrypted token of the authenticated user's ID (`SECRETS_ENCRYPTION_KEY`). Set via `httpOnly` cookie.
Development login uses `/api/auth/dev-login` to establish a session when development authentication is enabled. Production requires GitHub OAuth.
- **Standard Error Format**: Errors return JSON with `{ "error": "<detailed message>" }` and appropriate HTTP status codes.

---

## 2. Core Sandboxes API (`:8080`)

### The Sandbox Object
Returned by all sandbox endpoints (`sandboxJSON`):

```jsonc
{
  "id": "6a90fec3-8aad-4024-b83e-1cb76d867c9f",
  "subdomain": "node-js-sample-7e9fd5",
  "url": "http://node-js-sample-7e9fd5.sandbox.localhost",
  "status": "running",                  // queued | building | running | hibernated | failed | expired | deleted
  "branch": "master",
  "parent_sandbox_id": null,            // UUID if cloned/forked
  "container_id": "8c2f10b...",
  "internal_port": 3000,
  "idle_timeout_seconds": 900,
  "last_request_at": "2026-11-15T06:20:00Z",
  "lifetime_seconds": 86400,
  "activated_at": "2026-11-15T06:24:50Z", // Lifetime countdown begins when status reaches running
  "expires_at": "2026-11-16T06:24:50Z",
  "destroyed_at": null,
  "destruction_reason": null,           // lifetime_expired | user_requested
  "detected_language": "nodejs",
  "build_config": {
    "builder": "railpack",
    "provider": "node",
    "port": 3000,
    "start": "npm start"
  },
  "created_at": "2026-11-15T06:22:00Z",
  "updated_at": "2026-11-15T06:24:50Z"
}
```

### Sandbox Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Health check: `{"status":"ok","time":"...","dev_auth":true}` (Public) |
| `GET` | `/api/me` | Current authenticated user profile |
| `POST`| `/api/auth/logout` | Clears `asl_session` cookie (Public, idempotent) |
| `GET` | `/api/sandboxes/` | List all sandboxes for the authenticated user |
| `POST`| `/api/sandboxes/` | Create & queue a new sandbox deployment (Body below) |
| `GET` | `/api/sandboxes/{id}` | Retrieve sandbox status and metadata |
| `GET` | `/api/sandboxes/{id}/lifecycle/status` | Real-time idle TTL, warning flag, grace period, active operation, and retention deadline |
| `POST`| `/api/sandboxes/{id}/activity` | Authenticated presence touch; resets idle timer and clears warning/grace flags |
| `POST`| `/api/sandboxes/{id}/operations/start` | Register bounded operation (`BUILD`, `DEPENDENCY_INSTALL`, `GIT_PULL`, `GIT_COMMIT`, `UPLOAD`, `MIGRATION`) to defer hibernation |
| `POST`| `/api/sandboxes/{id}/operations/end` | Terminate active operation protection |
| `POST`| `/api/sandboxes/{id}/restore` | Create a new sandbox instance from preserved workspace files without reviving expired runtime |
| `POST`| `/api/sandboxes/{id}/actions/extend` | Extend sandbox lifetime (`additional_seconds`) |
| `POST`| `/api/sandboxes/{id}/actions/destroy`| Permanently destroy sandbox and tear down sidecars |
| `POST`| `/api/sandboxes/{id}/fork` | Clone sandbox working tree into a new sibling sandbox |
| `POST`| `/api/sandboxes/{id}/deploy` | Trigger a manual redeployment from current working tree |
| `GET` | `/api/sandboxes/{id}/deployments` | List historical deployments and build logs |
| `GET` | `/api/sandboxes/{id}/warnings` | Check remaining lifetime and expiration warnings |
| `GET` | `/api/analytics` | [Scoped metrics, trends and anomaly events](analytics/RESOURCE_ANALYTICS_AND_ANOMALY_DETECTION.md#protected-api) |
| `PATCH` | `/api/analytics/{id}/{event}` | Acknowledge or resolve an anomaly with editor or owner access |
| `GET` | `/api/sandboxes/{id}/stats/history` | Historical metrics (`?range=1h\|6h\|24h\|7d`) |

### Create Sandbox — `POST /api/sandboxes/`
```jsonc
{
  "repo_url": "https://github.com/heroku/node-js-sample", // Required (GitHub repository URL)
  "branch": "master",                                     // Optional (defaults to repo default)
  "lifetime_seconds": 86400,                              // Optional (300 to 604800, default 86400)
  "idle_timeout_seconds": 900,                            // Optional (default 900)
  "database": "auto",                                     // "auto" | "postgres" | "mysql" | "none"
  "env_vars": { "API_KEY": "sandbox_secret_key" },        // Encrypted with AES-256-GCM at rest
  "build_config": {
    "runtime_version": "python:3.11"                      // Optional explicit runtime selection
  }
}
```

### The Deployment Object — `GET /api/sandboxes/{id}/deployments`
Returns chronological deployments with runtime telemetry:

```jsonc
[
  {
    "id": "e4f8841c-80a5-4e31-8ca6-b82531a7b458",
    "sandbox_id": "6a90fec3-8aad-4024-b83e-1cb76d867c9f",
    "trigger": "initial",                                 // "initial" | "save_redeploy" | "github_push"
    "status": "success",                                  // "building" | "success" | "failed"
    "requested_runtime": "python:3.11",                   // Requested runtime constraint
    "resolved_runtime": "python 3.11.9",                  // Canonical exact resolved runtime
    "runtime_artifact_id": "asl-runtime-python-3.11.9-amd64-7e2f10b0", // Immutable cache key
    "provisioning_status": "VERSION_SUPPORTED",           // VERSION_SUPPORTED | VERSION_PROVISIONING_REQUIRED | ...
    "build_failure_reason": null,                         // Categorized failure reason on error
    "build_duration_ms": 1420,
    "image_size_bytes": 145892340,
    "log_excerpt": "=> [1/4] FROM ghcr.io/railpack-runtime...",
    "created_at": "2026-11-15T06:22:05Z",
    "updated_at": "2026-11-15T06:22:19Z"
  }
]
```

---

## 3. In-Browser Cloud IDE Endpoints (`:8080`)

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/sandboxes/{id}/files` | List working-tree file tree (`.git` excluded) |
| `GET` | `/api/sandboxes/{id}/file?path=<rel>` | Retrieve file contents (supports text and base64 binaries) |
| `PUT` | `/api/sandboxes/{id}/file` | Save file content and automatically enqueue a save-redeploy |
| `POST`| `/api/sandboxes/{id}/commit` | Commit working tree and push to a remote GitHub branch |

### Save File — `PUT /api/sandboxes/{id}/file`
```jsonc
{
  "path": "server.js",
  "content": "const express = require('express');\nconst app = express();\n...",
  "is_base64": false
}
```

### Commit & Push — `POST /api/sandboxes/{id}/commit`

The editor defaults to a separate branch per sandbox. **Commit Only** sends `commit_only: true` to save the commit locally without contacting GitHub. **Commit & Push** stages eligible files, runs secret protection and sends the commit to the displayed branch. A successful push returns `pushed: true`, the commit hash and branch.

If GitHub rejects a push, the response includes the saved commit, branch and a `reconnect` flag. Reauthorize with the same account through `/api/auth/github` when requested. The editor reads `pending_commit` from `GET /api/sandboxes/{id}/git/status`. **Push saved commit** submits `{"push_commit":"<full hash>"}` to the commit endpoint. A changed HEAD or dirty tree returns 409. Local commits remain subject to workspace retention.

Forks of a Git checkout use the parent’s origin tracking reference as a shallow baseline. The fork has its own index and configuration. Edits from the copied files remain visible for review. A missing origin tracking reference prevents Git initialization and leaves the sandbox files available.


```jsonc
{
  "message": "Update database connection string",
  "branch": "sandbox-edits-node-js-sample", // Defaults to sandbox-edits-<subdomain>
  "direct_to_original": false,              // Set true to push directly to original branch
  "force": false
}
```

---

## 4. Workspace Projects API (`:3000/api/projects`)

Workspace projects provide team-based organization, repository grouping, and environment scoping.

### The Project Object
```jsonc
{
  "id": "proj-microservices",
  "name": "Payment Microservices",
  "description": "Internal payment APIs and webhook testing",
  "owner": "AyushCN",
  "collaborators": [
    {
      "id": "collab-1",
      "userId": "AyushCN",
      "username": "AyushCN",
      "email": "ayush@example.com",
      "role": "OWNER"                       // OWNER | EDITOR | VIEWER
    }
  ],
  "repositories": [
    {
      "id": "repo-1",
      "name": "payment-api",
      "url": "https://github.com/org/payment-api",
      "defaultBranch": "main"
    }
  ],
  "sandboxIds": ["0d9a52df-fe54-45dc-8b73-d4b936f2e55b"],
  "createdAt": "2026-11-15T06:00:00.000Z"
}
```

### Project Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/projects` | List all workspace projects |
| `POST`| `/api/projects` | Create a new workspace project |
| `GET` | `/api/projects/{id}` | Get project details, members, and scoped sandboxes |
| `POST`| `/api/projects/{id}/edit` | Update project name and description |
| `GET` | `/api/projects/{id}/members` | List project collaborators and their roles |
| `POST`| `/api/projects/{id}/invite` | Invite a collaborator (`username`, `email`, `role`) |
| `DELETE`| `/api/projects/{id}/collaborators/{userId}` | Remove a collaborator from the project |
| `GET` | `/api/projects/{id}/repositories` | List repositories associated with this project |
| `POST`| `/api/projects/{id}/repositories` | Associate a new repository with this project |
| `GET` | `/api/projects/{id}/workspaces` | List sandboxes scoped exclusively to this project |
| `POST`| `/api/projects/{id}/link` | Link an existing sandbox ID to this project |
| `GET` | `/api/projects/{id}/change-requests` | List change requests in this project |
| `GET` | `/api/invitations` | List pending collaboration invitations for authenticated user |
| `POST`| `/api/invitations/{id}/accept` | Accept an invitation to join a shared project |
| `POST`| `/api/invitations/{id}/reject` | Decline an invitation to join a shared project |

### Spaces Policy & Constraints
- **Default Project (Personal Space)**: ID `default-project`. Automatically created for each user, owned exclusively by that user. Private to that user; cannot be shared or invited to (`403 Forbidden` if invite is attempted). Sharing controls do not appear.
- **Shareable Projects**: Explicitly created for collaboration. Supports role-based access control (`OWNER`, `EDITOR`, `VIEWER`), invitations, member role updates, and shared container access.

---

## 5. Environments & Git Management API (`:3000/api/environments`)

Provides project-scoped sandbox filtering and local Git branch controls:

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/environments?projectId={id}` | List sandboxes scoped strictly to the specified project |
| `GET` | `/api/environments/{id}` | Get full environment state (subdomain, sidecar DB, ports) |
| `GET` | `/api/environments/{id}/git/branches` | List local and remote Git branches in worktree |
| `POST`| `/api/environments/{id}/git/checkout` | Switch branch (`{ "branch": "feat-ui" }`) |
| `POST`| `/api/environments/{id}/git/branch` | Create new branch (`{ "branch": "new-feature" }`) |
| `POST`| `/api/environments/{id}/git/pull` | Pull latest changes from remote |
| `GET` | `/api/environments/{id}/git/status` | Current modified files and unstaged changes |
| `GET` | `/api/environments/{id}/git/log` | Recent commit history |
| `GET` | `/api/environments/{id}/docker-logs` | Live stream of container runtime logs |

---

## 6. Real-Time WebSocket Streams (`:8080`)

All WebSocket endpoints authenticate via the `asl_session` cookie prior to protocol upgrade.

### Live Container Logs — `GET /api/sandboxes/{id}/logs/ws`
Streams container `stdout` and `stderr` line-by-line using demultiplexed Docker framing:

```jsonc
// Log line frame
{
  "type": "log",
  "stream": "stdout",                           // "stdout" | "stderr"
  "timestamp": "2026-11-15T06:24:50.123Z",
  "line": "[INFO] Listening at: http://0.0.0.0:5000"
}

// Inactive container frame
{
  "type": "unavailable",
  "reason": "Container is hibernated due to inactivity. Click Restart to wake it."
}

// Termination frame
{
  "type": "closed",
  "reason": "Container process exited cleanly."
}
```

### Real-Time Resource Metrics — `GET /api/sandboxes/{id}/stats/ws`
Emits normalized container metrics approximately once per second:

```jsonc
{
  "type": "stats",
  "cpu_percent": 3.42,
  "memory_used_bytes": 48234496,
  "memory_limit_bytes": 536870912,
  "network_rx_bytes": 10240,
  "network_tx_bytes": 8192,
  "recorded_at": "2026-11-15T06:25:01Z"
}
```

### WebSocket Close Codes & Reconnection Contract

| Code | Meaning | Client Behavior |
|---|---|---|
| `1000` | Normal termination with explanatory `closed`/`unavailable` frame. | Closes cleanly; displays server reason. |
| `1008` | Policy violation (unauthorized / not sandbox owner). | Stops retrying; displays authorization alert. |
| `1006` | Abnormal closure (backend unreachable or network drop). | Exponential backoff (1s, 2s, 4s, 8s, up to 15s; max 5 attempts). |
| `1011` | Unexpected internal server error. | Reconnects with exponential backoff. |

---

## 4. Environment Variables & Secret Security Endpoints

### Upload Environment Variables — `POST /api/sandboxes/{id}/env/upload`
Uploads raw `.env` contents with merge or replace semantics:
- **Request Body:**
  ```json
  {
    "content": "PORT=8080\nAPI_KEY=sk-test-12345",
    "strategy": "merge" // "merge" (default) or "replace"
  }
  ```
- **Response (`200 OK`):**
  ```json
  {
    "message": "Environment variables updated successfully (2 variables processed)"
  }
  ```

### Detect Required Environment Variables — `GET /api/sandboxes/{id}/env/requirements`
Inspects workspace template files (`.env.example`, `.env.sample`, `.env.template`) and source code for required variables:
- **Response (`200 OK`):**
  ```json
  {
    "required": [
      {
        "key": "DATABASE_URL",
        "example": "postgres://user:pass@localhost:5432/db",
        "description": "PostgreSQL connection string",
        "is_configured": true
      },
      {
        "key": "SECRET_KEY",
        "example": "",
        "description": "Application session secret",
        "is_configured": false
      }
    ],
    "missing": 1
  }
  ```

---

## 5. Sandbox Project Management & Git Shield Endpoints

### Rename Sandbox — `POST /api/sandboxes/{id}/rename`
Updates canonical display name and syncs URL-safe slug:
- **Request Body:** `{ "name": "Weather API Prod Testing" }`
- **Response (`200 OK`):** `{ "message": "Sandbox renamed successfully", "sandbox": { ... } }`

### Transfer Sandbox to Project — `POST /api/sandboxes/{id}/transfer`
Atomically moves sandbox ownership and links repository to the destination project:
- **Request Body:** `{ "project_id": "c1f7b820-21a4-4f9e-a890-..." }`
- **Response (`200 OK`):** `{ "message": "Sandbox transferred successfully", "project_id": "..." }`

### Untrack Sensitive File from Git — `POST /api/sandboxes/{id}/git/untrack`
Safely removes file from the Git index, appends it to `.gitignore`, and preserves the local file on disk:
- **Request Body:** `{ "path": ".env" }`
- **Response (`200 OK`):** `{ "message": ".env untracked from Git and added to .gitignore" }`

## Registered Go endpoints

The management listener registers these methods. Each protected handler performs its resource-specific checks. Next.js also provides browser-facing adapters under `frontend/app/api`.

| Method | Path | Access |
| --- | --- | --- |
| GET | `/api/health` | Public entry point |
| GET | `/api/ready` | Public entry point |
| GET | `/api/auth/github` | Public entry point |
| GET | `/api/auth/github/callback` | Public entry point |
| POST | `/api/auth/dev-login` | Public entry point |
| GET | `/api/auth/dev-login` | Public entry point |
| POST | `/api/auth/logout` | Public entry point |
| GET | `/api/me` | Authenticated |
| GET | `/api/analytics` | Authenticated |
| PATCH | `/api/analytics/{id}/{event}` | Authenticated |
| PUT | `/api/me` | Authenticated |
| PATCH | `/api/me` | Authenticated |
| DELETE | `/api/me` | Authenticated |
| GET | `/api/users/search` | Authenticated |
| GET | `/api/projects/` | Authenticated |
| POST | `/api/projects/` | Authenticated |
| GET | `/api/projects/{id}` | Authenticated |
| PUT | `/api/projects/{id}` | Authenticated |
| PATCH | `/api/projects/{id}` | Authenticated |
| DELETE | `/api/projects/{id}` | Authenticated |
| POST | `/api/projects/{id}/transfer` | Authenticated |
| GET | `/api/projects/{id}/members` | Authenticated |
| PATCH | `/api/projects/{id}/members/{userId}` | Authenticated |
| DELETE | `/api/projects/{id}/members/{userId}` | Authenticated |
| GET | `/api/projects/{id}/invitations` | Authenticated |
| POST | `/api/projects/{id}/invitations` | Authenticated |
| GET | `/api/projects/{id}/repositories` | Authenticated |
| POST | `/api/projects/{id}/repositories` | Authenticated |
| DELETE | `/api/projects/{id}/repositories/{repoId}` | Authenticated |
| GET | `/api/projects/{id}/sandboxes` | Authenticated |
| POST | `/api/projects/{id}/sandboxes` | Authenticated |
| DELETE | `/api/projects/{id}/sandboxes/{sandboxId}` | Authenticated |
| GET | `/api/projects/{id}/activity` | Authenticated |
| GET | `/api/invitations/` | Authenticated |
| PATCH | `/api/invitations/{id}` | Authenticated |
| DELETE | `/api/invitations/{id}` | Authenticated |
| POST | `/api/invitations/{id}/accept` | Authenticated |
| POST | `/api/invitations/{id}/reject` | Authenticated |
| POST | `/api/invitations/{id}/revoke` | Authenticated |
| POST | `/api/invitations/{id}/resend` | Authenticated |
| GET | `/api/sandboxes/` | Authenticated |
| POST | `/api/sandboxes/` | Authenticated |
| GET | `/api/sandboxes/{id}` | Authenticated |
| DELETE | `/api/sandboxes/{id}` | Authenticated |
| GET | `/api/sandboxes/{id}/logs` | Authenticated |
| POST | `/api/sandboxes/{id}/actions/extend` | Authenticated |
| POST | `/api/sandboxes/{id}/actions/destroy` | Authenticated |
| POST | `/api/sandboxes/{id}/fork` | Authenticated |
| GET | `/api/sandboxes/{id}/deployments` | Authenticated |
| POST | `/api/sandboxes/{id}/restart` | Authenticated |
| POST | `/api/sandboxes/{id}/deploy` | Authenticated |
| POST | `/api/sandboxes/{id}/branch` | Authenticated |
| GET | `/api/sandboxes/{id}/warnings` | Authenticated |
| GET | `/api/sandboxes/{id}/stats/history` | Authenticated |
| POST | `/api/sandboxes/{id}/activity` | Authenticated |
| GET | `/api/sandboxes/{id}/lifecycle/status` | Authenticated |
| POST | `/api/sandboxes/{id}/operations/start` | Authenticated |
| POST | `/api/sandboxes/{id}/operations/end` | Authenticated |
| POST | `/api/sandboxes/{id}/restore` | Authenticated |
| PUT | `/api/sandboxes/{id}/settings` | Authenticated |
| PATCH | `/api/sandboxes/{id}/settings` | Authenticated |
| POST | `/api/sandboxes/{id}/transfer` | Authenticated |
| POST | `/api/sandboxes/{id}/rename` | Authenticated |
| PATCH | `/api/sandboxes/{id}/rename` | Authenticated |
| GET | `/api/sandboxes/{id}/env` | Authenticated |
| POST | `/api/sandboxes/{id}/env` | Authenticated |
| DELETE | `/api/sandboxes/{id}/env/{key}` | Authenticated |
| POST | `/api/sandboxes/{id}/env/upload` | Authenticated |
| GET | `/api/sandboxes/{id}/env/requirements` | Authenticated |
| POST | `/api/sandboxes/{id}/env/apply` | Authenticated |
| GET | `/api/sandboxes/{id}/files` | Authenticated |
| POST | `/api/sandboxes/{id}/files/delete` | Authenticated |
| GET | `/api/sandboxes/{id}/git/status` | Authenticated |
| GET | `/api/sandboxes/{id}/git/branches` | Authenticated |
| GET | `/api/sandboxes/{id}/git/log` | Authenticated |
| POST | `/api/sandboxes/{id}/git/branch` | Authenticated |
| POST | `/api/sandboxes/{id}/git/checkout` | Authenticated |
| GET | `/api/sandboxes/{id}/file` | Authenticated |
| PUT | `/api/sandboxes/{id}/file` | Authenticated |
| POST | `/api/sandboxes/{id}/file` | Authenticated |
| POST | `/api/sandboxes/{id}/commit` | Authenticated |
| POST | `/api/sandboxes/{id}/git/untrack` | Authenticated |
| GET | `/api/sandboxes/{id}/logs/ws` | Authenticated |
| GET | `/api/sandboxes/{id}/stats/ws` | Authenticated |
