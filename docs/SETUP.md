# Local development setup

Use Go 1.26, Node.js 22, npm, Docker Engine and Compose v2. Install Railpack for the default build path. Configure a GitHub OAuth application for repository workflows.

## Infrastructure

Run from the repository root in a development checkout. Compose starts PostgreSQL, Redis, Traefik and BuildKit. The API and frontend run separately.

```bash
docker compose -f docker-compose.dev.yml up -d
docker compose -f docker-compose.dev.yml ps
test -e backend/.env || cp backend/.env.example backend/.env
```

Edit `backend/.env` privately. Point `DATABASE_URL` at the development database on host port 5434 and `REDIS_URL` at Redis on 6380. Set `BUILDKIT_HOST=tcp://127.0.0.1:1234` for the host-run Railpack CLI. Set `SECRETS_ENCRYPTION_KEY` to the Base64 encoding of 32 random bytes. Existing installations require their original key to decrypt saved data.

## Start the services

In one terminal run the backend from its configuration directory. Startup applies embedded PostgreSQL migrations and starts both the management listener and the preview gateway.

```bash
cd backend
go run ./cmd/server
```

In another terminal start Next.js.

```bash
cd frontend
npm ci
BACKEND_URL=http://localhost:8080 npm run dev
```

Open `http://localhost:3000`. Configure `FRONTEND_URL`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` and `GITHUB_OAUTH_CALLBACK_URL` for OAuth. Register the same callback URL with GitHub. Development login can establish a local session when enabled. GitHub pushes require a credential with remote repository access.

## Verify the installation

```bash
curl -i http://localhost:8080/api/health
curl -i http://localhost:8080/api/ready
curl -i http://localhost:3000/api/health
```

Readiness probes PostgreSQL, Redis and Docker. Sign in, create a sandbox from a repository you control, follow the deployment logs, and open the returned preview URL to exercise the builder and gateway. Use the QA Compose stack for isolated smoke tests. [Project guide](PROJECT_GUIDE.md) · [Operations](RUNBOOK.md) · [QA setup](qa/QA_ENVIRONMENT.md)
