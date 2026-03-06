# AgentGate Architecture

## System Overview

AgentGate sits between Claude Code (CC) and the developer as an HTTP hook server.
CC fires lifecycle events (session start, tool use, permission requests, etc.) to
AgentGate, which evaluates YAML-defined policies, optionally escalates to a human
for approval, and logs every event to an immutable audit trail.

```
┌─────────────┐     HTTP hooks     ┌──────────────┐     SSE      ┌────────────┐
│ Claude Code  │ ──────────────────▶│  AgentGate   │─────────────▶│  Dashboard │
│  (CC agent)  │◀──────────────────│  (FastAPI)   │              │  (Next.js) │
└─────────────┘   allow/deny/hold  └──────┬───────┘              └────────────┘
                                          │
                              ┌───────────┼───────────┐
                              │           │           │
                         ┌────▼───┐  ┌────▼───┐  ┌───▼────┐
                         │Postgres│  │ Redis  │  │ ntfy.sh│
                         │(audit) │  │(pubsub)│  │(notify)│
                         └────────┘  └────────┘  └────────┘
```

## Hook Lifecycle

1. **SessionStart** — CC starts a new session → AgentGate logs it, returns additional context
2. **PreToolUse** — CC is about to use a tool → AgentGate evaluates policy, returns allow/deny/hold
3. **PostToolUse** — Tool execution completed → AgentGate logs the result
4. **PermissionRequest** — CC needs elevated permission → AgentGate escalates to human
5. **Stop** — CC session stopping → AgentGate logs final state
6. **SessionEnd** — CC session ended → AgentGate closes session record

## Components

### 1. FastAPI Server (`server/`)
- **main.py**: App entrypoint, CORS, middleware, router registration
- **routers/hooks.py**: All `/hook/*` endpoints receiving CC events
- **routers/approvals.py**: Human approval management API
- **routers/events_sse.py**: Server-Sent Events stream for the dashboard

### 2. Policy Engine (`server/core/`)
- **policy_engine.py**: Loads `policies.yaml`, evaluates rules against hook payloads
- **escalation_engine.py**: Holds requests via `asyncio.Future`, sends ntfy.sh push, waits for human decision
- **audit_logger.py**: Async Postgres writer for every event (immutable append-only)
- **context_injector.py**: Builds `additionalContext` string for SessionStart responses
- **auth.py**: Bearer token validation against `AGENTGATE_TOKEN` env var

### 3. Dashboard (`ui/`)
- **Next.js 15 app router** with shadcn/ui components
- Real-time event feed via SSE connection to `/events`
- Pending approval queue with approve/deny buttons
- Session timeline visualization
- Policy editor (read/write `policies.yaml`)

### 4. Infrastructure (`docker-compose.yml`)
- **agentgate-server**: FastAPI container
- **agentgate-ui**: Next.js container
- **postgres**: PostgreSQL 16 with schema auto-migration
- **redis**: Redis 7 for pub/sub event broadcasting

## Database Schema

### Tables
- **hook_events**: Every hook event received (immutable audit log)
  - `id`, `session_id`, `event_type`, `tool_name`, `payload_hash`, `decision`, `created_at`
- **sessions**: One row per CC session
  - `id`, `session_id`, `started_at`, `ended_at`, `status`
- **approvals**: Pending/resolved human approvals
  - `id`, `event_id`, `status` (pending/approved/denied), `resolver`, `resolved_at`
- **policy_changes**: Audit trail for policy modifications
  - `id`, `diff`, `changed_by`, `created_at`

## Policy Format (`policies.yaml`)

```yaml
rules:
  - name: "Block file deletion"
    event: PreToolUse
    match:
      tool_name: "bash"
      input_contains: ["rm -rf", "rm -r", "shred"]
    action: deny
    reason: "Destructive file operations are blocked"

  - name: "Require approval for git push"
    event: PreToolUse
    match:
      tool_name: "bash"
      input_contains: ["git push", "git push --force"]
    action: escalate
    reason: "Git push requires human approval"

  - name: "Allow file reads"
    event: PreToolUse
    match:
      tool_name: "Read"
    action: allow
```

## Authentication
- All endpoints require `Authorization: Bearer <token>` header
- Token validated against `AGENTGATE_TOKEN` environment variable
- Dashboard uses the same token (passed via cookie or header)

## SSE Event Format
```
event: hook_event
data: {"type": "PreToolUse", "session_id": "abc123", "tool_name": "bash", "decision": "allow", "timestamp": "2026-03-06T12:00:00Z"}

event: approval_request
data: {"id": 42, "event_type": "PreToolUse", "tool_name": "bash", "input_preview": "git push origin main", "reason": "Git push requires human approval"}

event: approval_resolved
data: {"id": 42, "status": "approved", "resolver": "admin"}
```

## Environment Variables
| Variable | Required | Description |
|---|---|---|
| `AGENTGATE_TOKEN` | Yes | Bearer token for auth |
| `DATABASE_URL` | Yes | Postgres connection string |
| `REDIS_URL` | Yes | Redis connection string |
| `NTFY_TOPIC` | No | ntfy.sh topic for push notifications |
| `NTFY_SERVER` | No | Custom ntfy server URL (default: https://ntfy.sh) |
| `LOG_LEVEL` | No | Logging level (default: INFO) |
| `CORS_ORIGINS` | No | Comma-separated allowed origins |
