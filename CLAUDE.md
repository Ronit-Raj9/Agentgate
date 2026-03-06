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

## Core Principles
- **Simplicity First**: Make every change as simple as possible. Impact minimal code.
- **No Laziness**: Find root causes. No temporary fixes. Senior developer standards.
- **Minimal Impact**: Changes should only touch what's necessary. Avoid introducing bugs.

## Workflow Orchestration

### 1. Plan Node Default
- Enter plan mode for ANY non-trivial task (3+ steps or architectural decisions)
- If something goes sideways, STOP and re-plan immediately — don't keep pushing
- Use plan mode for verification steps, not just building
- Write detailed specs upfront to reduce ambiguity

### 2. Subagent Strategy
- Use subagents liberally to keep main context window clean
- Offload research, exploration, and parallel analysis to subagents
- For complex problems, throw more compute at it via subagents
- One task per subagent for focused execution

### 3. Self-Improvement Loop
- After ANY correction from the user: update `tasks/lessons.md` with the pattern
- Write rules for yourself that prevent the same mistake
- Ruthlessly iterate on these lessons until mistake rate drops
- Review lessons at session start for relevant project

### 4. Verification Before Done
- Never mark a task complete without proving it works
- Diff behavior between main and your changes when relevant
- Ask yourself: "Would a staff engineer approve this?"
- Run tests, check logs, demonstrate correctness

### 5. Demand Elegance (Balanced)
- For non-trivial changes: pause and ask "is there a more elegant way?"
- If a fix feels hacky: "Knowing everything I know now, implement the elegant solution"
- Skip this for simple, obvious fixes — don't over-engineer
- Challenge your own work before presenting it

### 6. Autonomous Bug Fixing
- When given a bug report: just fix it. Don't ask for hand-holding
- Point at logs, errors, failing tests — then resolve them
- Zero context switching required from the user
- Go fix failing CI tests without being told how

## Task Management
1. **Plan First**: Write plan to `tasks/todo.md` with checkable items
2. **Verify Plan**: Check in before starting implementation
3. **Track Progress**: Mark items complete as you go
4. **Explain Changes**: High-level summary at each step
5. **Document Results**: Add review section to `tasks/todo.md`
6. **Capture Lessons**: Update `tasks/lessons.md` after corrections

@docs/ARCHITECTURE.md
