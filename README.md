# AgentGate

**Self-hostable HTTP hook server for Claude Code** — A control plane that intercepts Claude Code lifecycle events, enforces YAML policies, manages human-in-the-loop approvals, and maintains an immutable audit log.

## Features

- **Policy Enforcement** — Define YAML rules to allow/deny/escalate tool operations
- **Human-in-the-Loop** — Pause dangerous operations for manual approval via dashboard
- **Audit Logging** — Every event logged to PostgreSQL with full payload
- **Real-time Dashboard** — Next.js UI with SSE live event feed
- **Context Injection** — Dynamic context at session start (git, project rules, sprint info)
- **Hot-Reload Policies** — Edit policies.yaml and changes apply instantly

## Quick Start

```bash
# Clone and configure
git clone <repo>
cd AgentGate
cp .env.example .env
# Edit .env and set AGENTGATE_TOKEN=your-secret-token

# Start all services
docker compose up

# Dashboard: http://localhost:3000
# API: http://localhost:8080
```

## Configure Claude Code

Add to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [{
      "matcher": ".*",
      "hooks": [{
        "type": "http",
        "url": "http://localhost:8080/hook/pre-tool-use",
        "timeout": 30,
        "headers": { "Authorization": "Bearer $AGENTGATE_TOKEN" }
      }]
    }],
    "SessionStart": [{
      "hooks": [{
        "type": "http",
        "url": "http://localhost:8080/hook/session-start",
        "headers": { "Authorization": "Bearer $AGENTGATE_TOKEN" }
      }]
    }],
    "PermissionRequest": [{
      "hooks": [{
        "type": "http",
        "url": "http://localhost:8080/hook/permission-request",
        "timeout": 60,
        "headers": { "Authorization": "Bearer $AGENTGATE_TOKEN" }
      }]
    }]
  }
}
```

## Architecture

```
Claude Code → HTTP Hooks → AgentGate Server (:8080)
                              ├─ Policy Engine (YAML rules)
                              ├─ Escalation Engine (approvals)
                              ├─ Audit Logger (PostgreSQL)
                              └─ SSE Broadcast (Redis)
                                        ↓
                          Dashboard (:3000) ← Real-time events
```

## API Endpoints

### Hook Endpoints (called by Claude Code)
| Endpoint | Description |
|----------|-------------|
| POST /hook/pre-tool-use | Before tool execution |
| POST /hook/session-start | New session started |
| POST /hook/permission-request | Permission dialog |
| POST /hook/user-prompt-submit | User submits prompt |
| POST /hook/post-tool-use | After tool completes |
| POST /hook/stop | Session stopping |
| POST /hook/session-end | Session ended |

### Dashboard API
| Endpoint | Description |
|----------|-------------|
| GET /api/events | Paginated event log |
| GET /api/sessions | Session list |
| GET /api/approvals | Pending approvals |
| GET /api/stats | Dashboard statistics |
| GET/POST /api/policies | Policy management |
| GET /events | SSE stream |

## Policy Format

```yaml
version: "1.0"
rules:
  - name: "Block rm -rf"
    event: PreToolUse
    match:
      tool_name: "Bash"
      input_contains: ["rm -rf"]
    action: deny
    reason: "Destructive operation blocked"

  - name: "Require approval for git push"
    event: PreToolUse
    match:
      tool_name: "Bash"
      input_contains: ["git push"]
    action: escalate
    reason: "Git push requires human approval"
```

Actions: `allow` | `deny` | `escalate`

## Environment Variables

| Variable | Required | Default |
|----------|----------|---------|
| AGENTGATE_TOKEN | Yes | - |
| DATABASE_URL | Yes | postgresql+asyncpg://postgres:postgres@postgres:5432/agentgate |
| REDIS_URL | Yes | redis://redis:6379 |
| NTFY_TOPIC | No | - |
| NTFY_SERVER | No | https://ntfy.sh |
| LOG_LEVEL | No | INFO |
| CORS_ORIGINS | No | http://localhost:3000 |

## Development

```bash
# Run with hot-reload
docker compose -f docker-compose.yml -f docker-compose.dev.yml up

# Run tests
cd server && pytest -v

# Format code
black server/
```

## Tech Stack

- **Backend**: FastAPI, SQLAlchemy (async), PostgreSQL, Redis
- **Frontend**: Next.js 15, React 19, shadcn/ui, TypeScript
- **Infra**: Docker Compose, pnpm-ready

## License

MIT
