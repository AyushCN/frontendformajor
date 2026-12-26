# Production Operations Runbook

> Related reading includes the [documentation index](README.md) and [project guide](PROJECT_GUIDE.md).


This runbook covers operational deployment, infrastructure provisioning, disaster recovery, and troubleshooting procedures for running **API Sandbox Links** in production.

---

## 1. System Architecture & Port Allocations

API Sandbox Links operates as a coordinated single-host control plane and edge proxy managing isolated Docker containers for application sandboxes and database sidecars.

```
       Internet / Clients
               │
               ▼
┌──────────────────────────────┐
│  Traefik Edge Reverse Proxy  │  Ports 80 / 443 (Wildcard TLS: *.sandbox.domain.com)
└──────────────┬───────────────┘
               │
       ┌───────┴────────────────────────┐
       │ (app traffic)                  │ (API traffic)
       ▼                                ▼
┌──────────────────────┐      ┌─────────────────────────────┐
│ Sandbox Wake Gateway │      │ Backend Control Plane (Chi) │
│ Port 8090 (Internal) │      │ Port 8080 (Internal)        │
└──────────┬───────────┘      └──────────────┬──────────────┘
           │                                 │
           ▼                                 ▼
┌──────────────────────┐      ┌─────────────────────────────┐
│ App Sandboxes        │      │ PostgreSQL 16 (State)       │
│ sandbox_<subdomain>  │      │ Redis 7 (AOF - Idle TTLs)   │
│ Sidecar DBs (pg/my)  │      │ BuildKit Daemon (:1234)     │
└──────────────────────┘      └─────────────────────────────┘
```

### Port Allocation Reference

| Service | Dev Port | Prod Port | Host Binding | Purpose |
|---|---|---|---|---|
| **Traefik HTTP** | `80` | `80` | `0.0.0.0` | HTTP traffic (redirects to HTTPS in production) |
| **Traefik HTTPS** | - | `443` | `0.0.0.0` | Wildcard TLS entrypoint (`*.sandbox.domain.com`) |
| **Traefik Dashboard** | `8081` | `8082` | `127.0.0.1` | Internal routing & metrics dashboard |
| **Frontend Console** | `3000` | `3000` | `127.0.0.1` | Next.js 16 Web IDE & management dashboard |
| **Backend API** | `8080` | `8080` | `127.0.0.1` | REST endpoints and WebSocket telemetry |
| **Sandbox Gateway** | `8090` | `8090` | `127.0.0.1` | Single-flight wake-on-request reverse proxy |
| **PostgreSQL** | `5434` | `5432` | `127.0.0.1` (or network) | Primary persistent data store |
| **Redis** | `6380` | `6379` | `127.0.0.1` (or network) | Ephemeral idle TTL markers & live stats cache |
| **BuildKit Daemon** | `1234` | `1234` | `127.0.0.1` (or network) | TCP build daemon for Railpack image builds |

---

## 2. Server Prerequisites & Base System Setup

### Recommended Server Specifications
- **Operating System**: Ubuntu 22.04 LTS, Ubuntu 24.04 LTS, or Debian 12.
- **CPU**: 4+ vCPUs.
- **Memory**: 8GB+ RAM (16GB+ recommended for concurrent Railpack builds).
- **Disk**: 100GB+ NVMe SSD (fast I/O for Docker layers and Git checkouts).

### Base System Packages & Docker Installation

```bash
sudo apt update && sudo apt install -y \
  ca-certificates curl gnupg lsb-release git jq gzip openssl

# Install Docker Engine & Compose plugin
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt update && sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
```

### Install Railpack (Default Builder Engine)

```bash
curl -sSL https://railpack.com/install.sh | sudo bash
railpack --version
```

---

## 3. DNS & Wildcard TLS Configuration (ACME DNS-01)

Traefik terminates TLS for all incoming sandbox traffic using Let's Encrypt Wildcard certificates via the DNS-01 challenge.

### DNS Records Setup
Create the following DNS records in your DNS provider (e.g. Cloudflare or AWS Route53):

| Type | Name | Target | Proxy Status |
|---|---|---|---|
| `A` | `console.yourdomain.com` | `<SERVER_PUBLIC_IP>` | DNS Only (Gray Cloud) |
| `A` | `api.yourdomain.com` | `<SERVER_PUBLIC_IP>` | DNS Only (Gray Cloud) |
| `A` | `*.sandbox.yourdomain.com` | `<SERVER_PUBLIC_IP>` | DNS Only (Gray Cloud) |

> [!IMPORTANT]
> The wildcard record `*.sandbox.yourdomain.com` **must be set to DNS Only** (unproxied in Cloudflare) so Let's Encrypt DNS challenges and direct TCP connections reach Traefik on ports 80 and 443.

### Cloudflare API Token Configuration
Set the following credentials in your production `.env`:
```ini
ACME_EMAIL=admin@yourdomain.com
ACME_DNS_PROVIDER=cloudflare
CF_DNS_API_TOKEN=your_cloudflare_api_token_here
```

---

## 4. Production Service Management (Systemd)

### Backend Service: `/etc/systemd/system/api-sandbox-backend.service`

```ini
[Unit]
Description=API Sandbox Links Backend Control Plane & Gateway
After=network.target docker.service

[Service]
Type=simple
User=sandboxuser
WorkingDirectory=/opt/api-sandbox-links
ExecStart=/opt/api-sandbox-links/backend/server
Restart=always
RestartSec=5s
LimitNOFILE=65536
EnvironmentFile=/opt/api-sandbox-links/.env

[Install]
WantedBy=multi-user.target
```

### Frontend Service: `/etc/systemd/system/api-sandbox-frontend.service`

```ini
[Unit]
Description=API Sandbox Links Next.js Console
After=network.target api-sandbox-backend.service

[Service]
Type=simple
User=sandboxuser
WorkingDirectory=/opt/api-sandbox-links/frontend
ExecStart=/usr/bin/npm start
Restart=always
RestartSec=5s
Environment=NODE_ENV=production
Environment=PORT=3000

[Install]
WantedBy=multi-user.target
```

---

## 5. Routine Operations & Disaster Recovery

### Health Check Verification
```bash
# Verify backend control plane
curl -s http://localhost:8080/api/health | jq .

# Verify Traefik reverse proxy
curl -I http://localhost:80
```

### Backup Procedures
#### PostgreSQL database

Run from the checkout root with Bash and Python 3.9+ (standard library). Supply credentials through a protected service environment or libpq password file. Never put a connection string in a command line, shell history or debug trace. Choose exactly one mode.

**Direct URL.** Set `DATABASE_URL` in the job environment to a single PostgreSQL TCP URI with explicit user, host and database. The default port is 5432. Check the actual endpoint first (repository defaults are dev 5434, QA 5433, prod 5432 on loopback). Only the optional `sslmode` query setting is accepted. Use URL encoding and a verified TLS setting for remote connections. Ambient PG variables are cleared. Leave `BACKUP_PROJECT` unset. `BACKUP_ENV` is a descriptive label here and defaults to `direct`. Use matching-major `psql`, `pg_dump` and `pg_restore` on PATH (16 for this stack). The script checks the connected server major before dumping.

```bash
scripts/backup_db.sh
```

**Compose.** Unset `DATABASE_URL` entirely. Supply the actual deployment project name in `BACKUP_PROJECT`, choose `BACKUP_ENV` from the table and use the same Docker context, checkout location and Compose interpolation settings as the running deployment. Confirm the project and database with the operator before scheduling. Example for a production job with the project already set in its environment:

```bash
env -u DATABASE_URL BACKUP_ENV=prod scripts/backup_db.sh
```

| BACKUP_ENV | Compose file | Service |
|---|---|---|
| dev | docker-compose.dev.yml | postgres |
| prod | docker-compose.prod.yml | postgres |
| qa | docker-compose.qa.yml | qa_postgres |

Compose must resolve one running instance with matching project, service, absolute single-file label, database and role. Overrides and moved deployments fail closed. The script uses the pinned container's local PostgreSQL socket and client tools without a TTY. Compose requires the configured role to have local dump access. Neither mode retries against a different target.

**Output and retention.** Each invocation prints the completed bundle path on success (exit 0). Use an operator-controlled private `BACKUP_DIR` (default `/var/backups/api-sandbox`). A same-directory rename publishes `db_backup_<UTC>_<random>/` containing `database.dump` (custom archive, compressed at level 6) and `metadata.json` (UTC, source, database, format, tool version, optional checkout revision and SHA-256). Ordinary failures exit nonzero. Only recognized incomplete private files in the job’s own stage are cleaned automatically. A stage containing a manifest or unknown entries is preserved for inspection. Retention failure is reported after publication. `RETENTION_DAYS` defaults to 14 and 0 disables expiry. Expiry requires both the signed UTC timestamp and directory modification time to be older than the cutoff. The source must match. The helper checks the manifest, local signature, file layout, size and archive digest twice before quarantine and again before removal. Legacy backups remain untouched. Keep an independently protected off-host copy.

#### Coordinating backups, restores and expiry

Use one trusted local Linux filesystem with working directory flock, /proc/self/fd, file and directory fsync and renameat2 with RENAME_NOREPLACE. Use the canonical absolute directory path, no symlinks, owned by the backup user with mode 0700. Keep the root and ancestors stable and restrict administrators and writers. Do not enable expiry on network filesystems, multi-host mounts or storage with unknown lock or sync semantics. Before upgrading, stop all old publishers, readers and expiry jobs. Deploy the same helper to every caller. Older versions and external file tools do not honor these locks.

- The restore command holds a shared lock on the bundle directory from before manifest and snapshot reads through the final database check. Multiple restores can read the same bundle. Database creation still requires a fresh name and exact version 2 approval.
- Publication holds an exclusive lock on its private stage and a shared lock on the root through authentication and final rename. Multiple publishers can run together. The sweeper takes the bundle exclusively, then briefly takes the root exclusively for duplicate checking and the quarantine rename. No job upgrades a shared lock. The kernel releases the lock when the last open description closes. There is no lock file to clear.
- Readers and publishers retry lock contention for up to two seconds per acquisition. Expiry never waits. A busy candidate stays in place and produces a warning. Other candidates are evaluated independently. Retry a failed reader only after checking the original name and approval. A slow lock owner is still an owner. The timeout does not bound disk or database I/O.
- For manual verification or copying, pause all publishers, expiry and other maintenance first. Do not assume a plain file read acquires a lock. Inventory and observation alone do not reserve a bundle.

**Read-only inspection after a warning or interruption**

Set BACKUP_DIR explicitly to the independently verified mount. Check scheduler and service logs first. These commands show ownership and state without reading archive or key contents.

```bash
stat -c '%n %U %a %d:%i' -- "$BACKUP_DIR"
findmnt -T "$BACKUP_DIR"
lslocks -o PID,COMMAND,TYPE,MODE,PATH
find -P "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -printf '%y %m %f\n'
python3 -B scripts/postgres_backup.py inspect
```

Inspect returns 0 for no pending names, 2 for pending entries, and an error on configuration or I/O failure. It counts even live stages and unusual objects with reserved prefixes. It never authenticates, promotes, removes or retries entries. Check the process holding the directory inode with lslocks or /proc/locks. Do not infer abandonment from a PID, elapsed time or a missing lock.

| Observation | Action |
|---|---|
| Normal db_backup name | A candidate only. Require the original private directory, exactly the two expected files, successful manifest and dump verification, and independent restore approval before use. |
| .partial- entry | A writer may still be running. Preserve it. After all writers stop, assess the failed job and arrange a fresh backup if needed. Even a signed stage does not prove publication. |
| .quarantine-db_backup_ entry | Expiry renamed a candidate, or an unrecognized object has this prefix. Preserve the entire entry, even when empty. It may contain both members, just metadata or unexpected data. No automatic retry occurs. |
| directory lock busy | Check the owner. Wait for normal release. Expiry can retry eligible public names in a later job. |
| publication durability uncertain or retention failed | Do not infer absence or success. Check disk space, mount health, visible names, pending entries and trusted job records before retrying. A published backup can exist even after a nonzero exit. |

For ambiguous state, suspend scheduled writes and expiry, secure the mount and retain an independent protected copy for investigation. Reconcile original names, device and inode, trusted digests and signing generation with operator records. Escalate for a separately approved recovery decision. A copy can lose directory authentication. Do not manually promote, rename back, merge, re-sign, unlink or recursively remove unknown entries, lock objects, authentication state or remnants. If an archive has already been unlinked, use another independently verified recovery source. Repeating inspection is safe.

The archive and manifest are file-synced before the stage directory and its parent are synced. Publication uses a same-root no-overwrite rename followed by parent sync. Expiry syncs the root before and after quarantine, rechecks the original identity, removes only the checked archive then manifest, syncs the empty directory, removes it and syncs the root. Namespace changes can be visible before sync returns. Power loss, a storage cache that disregards flushes and external writers can still invalidate assumptions. No transactional rollback of file deletion is provided.

**Retention authentication and key custody**

- Use a dedicated, stable Linux filesystem with same-filesystem `renameat2(RENAME_NOREPLACE)`. Require a private root (0700), trusted parent directories and mount, and a dedicated backup account. Check the resolved destination before enabling any job. Atomic rename prevents overwrites but does not guarantee survival of a power failure. Use the coordinating helper for every reader and sweeper.
- Keep `$BACKUP_DIR/.retention-v1.key` and its local fingerprint `.retention-v1.key-id` outside exported bundles. Each must be a 32-byte regular file owned by the job user, mode 0600, with one link and no symlink. Securely escrow the original pair separately off-host with restricted access and a record of the root and generation. Never print keys or put them in command arguments. A writer controlling both key and root can forge authentication.
- On first publication only, the helper generates a random key if both files are absent and it sees no bundle history. Concurrent initializers use the first installed key. After interruption a complete installed key can finish fingerprint enrollment on retry. Never promote staging files. A missing fingerprint in an older root with history requires at least one manifest authenticated by the installed key before enrollment. The check considers canonical names and non-staging child directories containing metadata. Ambiguous or legacy-only metadata can block bootstrap. Use a separate clean destination in that case.
- **Key loss can prevent automatic retention indefinitely.** Missing keys with a fingerprint or history, inaccessible or invalid state, and mismatched fingerprints block publication even with expiry disabled. Sweeps never initialize state. They preserve unauthenticated bundles and warn on rejected old candidates. Alert on job failures, repeated skips and low free space. A copied bundle may never qualify because authentication includes device and directory inode.

**If authentication fails**

1. Pause publishers and retention. Verify mount, account, permissions and trusted root against the independent inventory. An empty or wrong mount can resemble a fresh installation. Preserve all bundles and suspect state for investigation.
2. Recover only the exact original generation from trusted escrow. Verify provenance independently, quarantine damaged state under change control and have the backup administrator securely reinstall the matching files with the ownership and permissions above. For older roots without a saved fingerprint use the original key and the enrollment rule above. Never delete the fingerprint to bypass a mismatch or generate a replacement in place.
3. Confirm the expected mount and state before resuming with `RETENTION_DAYS=0`. Verify a successful publication and independently check historical authentication before re-enabling expiry. A successful new backup alone does not establish historical eligibility. If the original key is unavailable, preserve the old root for manual review. For new backups or planned rotation use a separately approved fresh root and escrow its new generation. There is no in-place rotation or multi-key verification.
4. PostgreSQL itself does not need a retention key. The R2 restore helper **requires a separately escrowed copy of the original signing key**. The local ID alone cannot authorize recovery. If trust is lost, stop and escalate. Do not recreate a key, sign an old dump again or disable authentication.

#### Restore an authenticated bundle

**Migration.** URL-only jobs and previous unversioned approval plans now fail closed. Provision a new version 2 plan and independent approval digest. The backup manifest remains version 1. Keep the shell entry point and supply an absolute original bundle path, a private restore plan and an explicit target URL. Use only trusted publishers and clients. Stop concurrent expiry and writes to the bundle. Set aside space for a complete private copy in /tmp. Use PostgreSQL 16 tools on PATH.

The original directory name is `db_backup_YYYYMMDDTHHMMSSZ_<32 lowercase hex digits>`. Its only members are `database.dump` and `metadata.json`. Version 1 metadata contains version, id, utc, source, postgres_major, format, archive, size, sha256, tool, revision and signature. The signature covers normalized fields and the directory device and inode. Directory mode must be 0700 and files must be singly linked regular files mode 0600 owned by the job user. Symlinked paths and renamed bundles fail. Copying a bundle to another inode or device breaks authentication even with the key. This helper cannot recover such copies or legacy SQL gzip, unsigned or unlabelled backups. Preserve them for separately reviewed recovery. Test independent recovery arrangements before relying on off-host copies.

**Prepare authorization independently.** Verify the original job, host or project, database, bundle ID, environment and key generation with trusted records. Do not derive approval from the selected bundle. Have the operator provision the original raw 32-byte signing key as a separate file with `.key` appended to the plan path. Keep both outside the backup root, under trusted parent directories, owned by the executing account with mode 0600 and a single link. Never export the key as an environment variable. Example plan using illustrative identifiers only:

```json
{
  "version": 2,
  "bundle": "db_backup_20260101T000000Z_0123456789abcdef0123456789abcdef",
  "id": "0123456789abcdef0123456789abcdef",
  "directory": "/var/backups/api-sandbox/db_backup_20260101T000000Z_0123456789abcdef0123456789abcdef",
  "device": 2049,
  "inode": 123456,
  "manifest_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "archive_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "archive_size": 1234567,
  "source": {"mode":"url","environment":"dev","database":"sample","host":"127.0.0.1","port":"5434"},
  "target": {"environment":"dev","database":"recovered_sample","host":"127.0.0.1","port":"5434","user":"recovery","system_id":"1234567890123456789","sslmode":"prefer"}
}
```

Use independent, trusted publication records for the canonical absolute path, device and inode (decimal stat values), exact dump byte count and both lowercase SHA-256 values. Hash the entire original metadata.json including signature, whitespace and trailing newline. Hash database.dump as binary. Never regenerate approval automatically during restore. Use UTF-8 JSON with unique keys, all shown fields required, no extras. These hashes cover literal file bytes. There is no JSON reserialization or optional-field normalization. Any formatting change requires new approval. Specify the effective URL sslmode explicitly in the plan (prefer if omitted from the URL).

- Direct sources require the exact recorded host and decimal port string. Explicitly set `BACKUP_ENV` to dev, qa or prod at backup time. The old default label direct cannot identify an environment. For Compose replace the entire source object with e.g. `{"mode":"compose","environment":"qa","database":"sample","project":"qa_stack","service":"qa_postgres"}` and use a QA target. Dev and prod use postgres. Source names are job identities, not unique physical cluster IDs.
- Cross-environment restore is denied. Check the target inventory independently. PostgreSQL must have `cluster_name` equal to dev, qa or prod, and the expected system ID from `SELECT system_identifier FROM pg_catalog.pg_control_system()`. An empty cluster label blocks restore. Verify the endpoint too, since physical clones can share an ID. Require a stable single primary throughout, without pooling or failover. The role needs access to postgres, pg_control_system in both databases, CREATEDB and privileges for the original roles, ACLs and extensions. Prepare compatible locale, encoding and extension packages.
- Supply `RESTORE_DATABASE_URL` through the protected service environment. Specify role, canonical numeric IP, explicit port and unused database matching the plan exactly. Use URL encoding and sslmode=verify-full outside trusted loopback with a matching IP certificate. Only sslmode is accepted. Role and target database names start with an ASCII letter or underscore followed by up to 62 ASCII letters, digits, underscores or hyphens. Maintenance and template databases are excluded. Ambient PG variables and DATABASE_URL cannot select the target.

```bash
export RESTORE_PLAN=/secure/restore/approved.json
# Approval operator only, once per new destination path. Use a private, reviewed input.
python3 -B -c 'import os,sys; from pathlib import Path; sys.path.insert(0,"scripts"); import postgres_backup as b; print(b.publish_restore_plan(Path(os.environ["RESTORE_PLAN"]),sys.stdin.buffer.read(16385)))' < /secure/restore/reviewed.json
```

Record the resulting SHA-256 in the independent approval record. Compare it to the hash of the reviewed input. The publisher stages a private file, syncs it and atomically installs it without replacement. Only one concurrent publisher wins. Namespace atomicity does not guarantee crash durability. Check the installed file against the independent record after interruption. Never accept a partial file or a leftover staging path.

```bash
# Restore operator. Supply RESTORE_PLAN_SHA256 from the independent approval record.
# Never compute it from the live plan at invocation time.
export RESTORE_PLAN=/secure/restore/approved.json
# Provision /secure/restore/approved.json.key separately before invocation.
scripts/restore_db.sh "$BUNDLE"
```

For a separately approved production recovery only, pass `--authorize-production` after the bundle followed by one argument of the form `SYSTEM_ID/DATABASE/BUNDLE_BASENAME/PLAN_SHA256` using independently verified values. This binds explicit intent to the exact operation. It does not grant PostgreSQL privileges or replace change approval. No default production route exists.

**Reuse.** Authorization is reusable only for the same artifact, source, destination, role and connection policy. It is not a single-use token. The digest must come through a trusted channel outside the plan directory. Control of both the approval record and job environment defeats substitution detection. Protect the signing key, approval process and execution account. Rejects include stale pins, symlinks, extra links and unsafe permissions. Concurrent attempts can both preflight, but PostgreSQL enforces unique database creation. The plan is never consumed or rewritten by restore.

**Validation and failure handling.** The helper authenticates a single manifest read using the independent key, checks the dump while copying it, then rereads the private snapshot for size and digest. It reads the plan once, checks its independent digest and compares all approved identities and content before PostgreSQL commands. It reuses the same open snapshot through replay. For a mismatch, stop and verify the original publication and approval records. Do not update the pin to make a failed check pass. It checks the 16.x clients, custom gzip archive header, recorded source database, source server major, dump version and full offline decode. It checks the live primary identity, environment, version, database and role before creation. An authorization message alone does not mean restore succeeded.

A read-only catalog check rejects occupied names. If a name becomes occupied after the check, createdb still fails without replay. Creation from template0 commits separately. The helper checks the new connection, replays the validated copy with owner and ACL statements in one transaction, then checks the connection identity again. Only exit 0 and the completion message indicate command success. A failed replay can leave an empty database. A connection or final verification failure can leave a committed restore. Quarantine the name, inspect server logs and catalog state, resolve missing roles, extension or permission errors and retry only with a freshly approved name. No automatic drop or replacement occurs. Before cutover compare independent record counts, deterministic hashes, owners, extensions and application reads. The creator owns the new database itself.

Online dumps capture a consistent database snapshot while normal writes continue. Coordinate conflicting DDL. Roles, external files, encryption keys and later transactions require separate recovery arrangements. Archive contents are sensitive. Compression and SHA-256 provide neither confidentiality nor authentication. Protect both files and restore only from trusted storage.

#### Workspace projects
   ```bash
   cp /tmp/api-sandbox-links/projects.json /opt/backups/projects_$(date +%Y%m%d_%H%M%S).json
   ```

### Inspect BuildKit under disk pressure

On the deployment host use Python 3, a trusted PATH, the local Docker socket
`/var/run/docker.sock` and Compose with JSON config, `--no-interpolate` and
`--no-env-resolution` support. Use the original checkout and the **actual**
Compose project from the deployment record. These project names are examples.

```bash
./scripts/prune_disk.sh dev sandbox-dev --dry-run
./scripts/prune_disk.sh qa sandbox-qa --dry-run
./scripts/prune_disk.sh prod sandbox-prod --dry-run
```

Both arguments are required. Omitted mode means dry run. Retire old no-argument
cron jobs. Only use this tool on the intended local daemon. Docker host,
context and TLS verification overrides are refused. No remote or rootless
socket discovery is attempted.

| File | Service | Declared container | Persistent volume key |
|---|---|---|---|
| docker-compose.dev.yml | buildkit | sandbox-platform-buildkit | buildkit_data |
| docker-compose.qa.yml | qa_buildkit | api-sandbox-qa-buildkit | qa_buildkit_data |
| docker-compose.prod.yml | buildkit | sandbox-platform-buildkit | buildkit_data |

The tool selects one tagged moby/buildkit service from the specified file.
It requires exactly one project/service match including stopped containers,
then verifies the full ID, running state, image reference, project, service,
single absolute Compose file and non-one-off labels. Container names do not
select a target. Overrides, relocated checkouts or multiple replicas may fail
these checks. Inspect the deployment record and local Compose labels before
retrying. Do not relabel, start or remove containers to force a match.
For Docker errors check local access, socket availability and Compose version.

The Linux process check runs `docker top FULL_CONTAINER_ID -eo pid,comm`.
Docker needs PID to filter processes by container. COMMAND supplies the worker
name without requesting full arguments. Both headers must appear exactly once,
with no extra columns. Each row needs a distinct positive Linux PID and a
nonempty command. Empty, malformed or undecodable samples and timeouts fail
closed. Check Docker access and the host's ps format before retrying. There is
no fallback format and this command never reclaims disk space.

Exit 0 means inspection completed. It does **not** certify idle state or free
space. A possible active worker, unknown process listing, ambiguous target or
command error returns nonzero. Docker top can show worker processes but miss
cached, queued or newly arriving builds. A cleanup request would require
`--confirm FULL_CONTAINER_ID` in place of `--dry-run`. Even correct confirmation
returns nonzero because no shared mechanism blocks new builds during pruning.
There is no force option. Keep all caches, including unused BuildKit and Docker
builder cache. No containers, images, networks, state volumes or workdirs are
removed. Under continuing pressure escalate for capacity or a separately
reviewed maintenance window with build admission controlled. Do not substitute
host-wide prune commands or manually delete BuildKit state.
