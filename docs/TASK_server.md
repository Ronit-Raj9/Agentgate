# Agent Task: Build the AgentGate FastAPI Server

## Your Responsibility
Build ONLY the server/ directory. Do not touch ui/, docker-compose.yml, or policies.yaml.

## What You Must Build
1. `server/main.py` — FastAPI app with CORS, auth middleware, router registration
2. `server/routers/hooks.py` — All /hook/* endpoints (pre-tool-use, permission-request,
   session-start, post-tool-use, stop, session-end, worktree-create, config-change)
3. `server/routers/approvals.py` — GET /api/approvals (list pending), POST /api/approvals/{id}/resolve
4. `server/routers/events_sse.py` — GET /events endpoint for SSE stream
5. `server/core/auth.py` — Bearer token validation from AGENTGATE_TOKEN env var
6. `server/core/audit_logger.py` — Async Postgres write for every event
7. `server/core/escalation_engine.py` — asyncio.Future-based hold pattern, ntfy.sh notify
8. `server/core/context_injector.py` — SessionStart additionalContext builder
9. `server/models/payloads.py` — Pydantic models for ALL CC hook payloads
10. `server/models/responses.py` — Pydantic models for all AgentGate responses
11. `server/schema.sql` — Full Postgres DDL (hook_events, sessions, approvals, policy_changes)
12. `server/requirements.txt` — All dependencies pinned
13. `tests/test_hooks.py` — pytest tests for every endpoint

## Success Criteria
- `pytest` passes with zero failures
- Every endpoint returns valid JSON matching the CC hook response schema
- Auth middleware blocks requests without valid Bearer token
- SSE endpoint streams events as `data: {...}\n\n` format

## Do Not Stop Until
All 13 files are written and `pytest` returns green.
