# Agent Task: Build Docker Infrastructure

## Your Responsibility
Build ONLY docker-compose.yml, Dockerfiles, and related infra config.
Do not touch application code in server/ or ui/.

## What You Must Build
1. `docker-compose.yml` — Full stack orchestration
   - `agentgate-server`: FastAPI container (Python 3.12-slim)
   - `agentgate-ui`: Next.js container (Node 20-alpine)
   - `postgres`: PostgreSQL 16 with auto schema migration
   - `redis`: Redis 7 Alpine
   - Proper networking, health checks, dependency ordering
   - Volume mounts for data persistence and hot-reload in dev

2. `server/Dockerfile` — Multi-stage Python build
   - Stage 1: Install dependencies from requirements.txt
   - Stage 2: Copy app code, run as non-root user
   - Health check endpoint
   - Proper signal handling (uvicorn with --workers)

3. `ui/Dockerfile` — Multi-stage Node build
   - Stage 1: Install deps, build Next.js
   - Stage 2: Production image with standalone output
   - Non-root user, proper signal handling

4. `docker-compose.dev.yml` — Development overrides
   - Volume mounts for live code reload
   - Debug ports exposed
   - Hot-reload enabled for both server and UI

5. `.env.example` — Template environment file
   - All required and optional env vars with descriptions
   - Sensible defaults for local development

6. `scripts/init-db.sh` — Database initialization script
   - Wait for Postgres to be ready
   - Run schema.sql
   - Create initial admin token

7. `scripts/healthcheck.sh` — Container health check script

## Success Criteria
- `docker compose up` starts all 4 services successfully
- `docker compose ps` shows all containers healthy
- Server responds to health check at `/health`
- Database schema is auto-applied on first run
- Containers restart gracefully on failure

## Do Not Stop Until
All files are written and `docker compose config` validates without errors.
