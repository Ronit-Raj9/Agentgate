# AgentGate — Project Instructions

## What This Project Is
AgentGate is a self-hostable HTTP hook server for Claude Code.
It intercepts CC lifecycle events, enforces YAML policies, manages
human-in-the-loop approval, and persists an immutable audit log.

## Tech Stack
- Backend: FastAPI (Python 3.12), Postgres, Redis, SQLAlchemy async
- Frontend: Next.js 15, shadcn/ui, TypeScript
- Infra: Docker Compose, single docker-compose.yml

## Project Structure
server/
  main.py              ← FastAPI app entrypoint
  routers/             ← one file per route group
  core/                ← business logic (policy engine, escalation, audit)
  models/              ← SQLAlchemy models + Pydantic schemas
  schema.sql           ← Postgres DDL

ui/
  app/                 ← Next.js app router
  components/          ← shared UI components

policies.yaml          ← user-editable rule definitions
docker-compose.yml     ← full stack in one command

## Coding Standards
- Python: Black formatting, type hints on all functions, async/await throughout
- TypeScript: strict mode, no `any`, functional components only
- Every function needs a docstring
- Every new file needs a corresponding test file

## Commands
- Run server: `cd server && uvicorn main:app --reload`
- Run tests: `cd server && pytest` or `cd ui && npm test`
- Format: `black .` (Python) / `npm run lint` (TS)
- Full stack: `docker compose up`

## API Contracts (DO NOT CHANGE THESE)
All hook endpoints receive CC's JSON payload and must return:
- PreToolUse: `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow|deny", ...}}`
- SessionStart: `{"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "..."}}`
- All others: `{"decision": "allow|block", "reason": "..."}` or `{}` for passthrough

## Important Rules
- NEVER use synchronous database calls — always async
- NEVER hardcode secrets — use environment variables
- Always check auth token on every request (Bearer token from AGENTGATE_TOKEN env)
- Write tests before or alongside implementation, not after

@docs/ARCHITECTURE.md
