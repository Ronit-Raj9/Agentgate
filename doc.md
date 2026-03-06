Here is the complete, deeply detailed system architecture for **AgentGate** — built entirely on Claude Code's HTTP hooks and latest features.

***

# AgentGate — Full System Architecture

## Project Vision

AgentGate is a self-hostable, open-source **HTTP hook server** that acts as a control plane for Claude Code. Every CC session on your machine (or your team's machines) routes its lifecycle events through AgentGate before CC acts on them. AgentGate evaluates YAML-defined policies, manages a human-in-the-loop approval queue, injects dynamic context, persists an immutable audit log, and exposes a real-time dashboard — all running on `localhost` or your internal server.

***

## How CC Connects to AgentGate

This is the entire onboarding: one block in `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [{
      "matcher": ".*",
      "hooks": [{
        "type": "http",
        "url": "http://localhost:8080/hook/pre-tool-use",
        "timeout": 30,
        "headers": { "Authorization": "Bearer $AGENTGATE_TOKEN" },
        "allowedEnvVars": ["AGENTGATE_TOKEN"]
      }]
    }],
    "PermissionRequest": [{
      "matcher": ".*",
      "hooks": [{
        "type": "http",
        "url": "http://localhost:8080/hook/permission-request",
        "timeout": 60,
        "headers": { "Authorization": "Bearer $AGENTGATE_TOKEN" },
        "allowedEnvVars": ["AGENTGATE_TOKEN"]
      }]
    }],
    "SessionStart": [{
      "matcher": ".*",
      "hooks": [{
        "type": "http",
        "url": "http://localhost:8080/hook/session-start",
        "headers": { "Authorization": "Bearer $AGENTGATE_TOKEN" },
        "allowedEnvVars": ["AGENTGATE_TOKEN"]
      }]
    }],
    "UserPromptSubmit": [{
      "hooks": [{
        "type": "http",
        "url": "http://localhost:8080/hook/user-prompt-submit",
        "headers": { "Authorization": "Bearer $AGENTGATE_TOKEN" },
        "allowedEnvVars": ["AGENTGATE_TOKEN"]
      }]
    }],
    "PostToolUse": [{
      "matcher": ".*",
      "hooks": [{
        "type": "http",
        "url": "http://localhost:8080/hook/post-tool-use",
        "headers": { "Authorization": "Bearer $AGENTGATE_TOKEN" },
        "allowedEnvVars": ["AGENTGATE_TOKEN"]
      }]
    }],
    "Stop": [{
      "hooks": [{
        "type": "http",
        "url": "http://localhost:8080/hook/stop",
        "headers": { "Authorization": "Bearer $AGENTGATE_TOKEN" },
        "allowedEnvVars": ["AGENTGATE_TOKEN"]
      }]
    }],
    "SessionEnd": [{
      "hooks": [{
        "type": "http",
        "url": "http://localhost:8080/hook/session-end",
        "headers": { "Authorization": "Bearer $AGENTGATE_TOKEN" },
        "allowedEnvVars": ["AGENTGATE_TOKEN"]
      }]
    }],
    "WorktreeCreate": [{
      "hooks": [{
        "type": "http",
        "url": "http://localhost:8080/hook/worktree-create",
        "timeout": 120,
        "headers": { "Authorization": "Bearer $AGENTGATE_TOKEN" },
        "allowedEnvVars": ["AGENTGATE_TOKEN"]
      }]
    }],
    "SubagentStart": [{
      "hooks": [{
        "type": "http",
        "url": "http://localhost:8080/hook/subagent-start",
        "headers": { "Authorization": "Bearer $AGENTGATE_TOKEN" },
        "allowedEnvVars": ["AGENTGATE_TOKEN"]
      }]
    }],
    "ConfigChange": [{
      "hooks": [{
        "type": "http",
        "url": "http://localhost:8080/hook/config-change",
        "headers": { "Authorization": "Bearer $AGENTGATE_TOKEN" },
        "allowedEnvVars": ["AGENTGATE_TOKEN"]
      }]
    }]
  }
}
```

CC sends a `Content-Type: application/json` POST to each URL with the full event payload . AgentGate's response controls what CC does next — a 2xx with JSON body is the decision, non-2xx is a non-blocking passthrough .

***

## Complete System Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        DEVELOPER MACHINE                            │
│                                                                     │
│  ┌────────────────────────────────────────────────────────────┐     │
│  │                   CLAUDE CODE (CC)                         │     │
│  │                                                            │     │
│  │  Event fires → HTTP POST → AgentGate Server               │     │
│  │  Awaits 2xx JSON response with decision                   │     │
│  │  Continues / Blocks / Escalates based on response         │     │
│  └────────────────────────┬───────────────────────────────────┘     │
│                           │ HTTP POST (JSON payload)                 │
│                           ▼                                          │
│  ┌────────────────────────────────────────────────────────────┐     │
│  │              AGENTGATE SERVER  :8080                       │     │
│  │                                                            │     │
│  │  ┌─────────────┐  ┌──────────────┐  ┌──────────────────┐  │     │
│  │  │  Auth Layer  │  │ Policy Engine│  │  Audit Logger    │  │     │
│  │  │  (Bearer JWT)│  │  (YAML rules)│  │  (Postgres/SQLite│  │     │
│  │  └──────┬───────┘  └──────┬───────┘  └────────┬─────────┘  │     │
│  │         │                 │                    │            │     │
│  │  ┌──────▼─────────────────▼────────────────────▼─────────┐ │     │
│  │  │              HOOK ROUTER                               │ │     │
│  │  │  /hook/pre-tool-use                                    │ │     │
│  │  │  /hook/permission-request                              │ │     │
│  │  │  /hook/session-start                                   │ │     │
│  │  │  /hook/user-prompt-submit                              │ │     │
│  │  │  /hook/post-tool-use                                   │ │     │
│  │  │  /hook/stop                                            │ │     │
│  │  │  /hook/session-end                                     │ │     │
│  │  │  /hook/worktree-create                                 │ │     │
│  │  │  /hook/config-change                                   │ │     │
│  │  └──────────────────────┬─────────────────────────────────┘ │     │
│  │                         │                                    │     │
│  │  ┌──────────────────────▼─────────────────────────────────┐ │     │
│  │  │           ESCALATION ENGINE                            │ │     │
│  │  │  Pending approval queue (Redis / in-memory)            │ │     │
│  │  │  CC holds HTTP connection open until human decides     │ │     │
│  │  │  Push notification via ntfy.sh on escalate             │ │     │
│  │  └──────────────────────┬─────────────────────────────────┘ │     │
│  │                         │                                    │     │
│  │  ┌──────────────────────▼─────────────────────────────────┐ │     │
│  │  │         CONTEXT INJECTOR                               │ │     │
│  │  │  SessionStart → fetch sprint tickets, branch, ENV      │ │     │
│  │  │  Return additionalContext string to CC                 │ │     │
│  │  └────────────────────────────────────────────────────────┘ │     │
│  └────────────────────────────────────────────────────────────┘     │
│                           │                                          │
│                           │ WebSocket / SSE                          │
│                           ▼                                          │
│  ┌────────────────────────────────────────────────────────────┐     │
│  │              AGENTGATE DASHBOARD  :3000                    │     │
│  │              (Next.js + shadcn/ui)                         │     │
│  │                                                            │     │
│  │  Live Event Feed │ Approval Queue │ Policy Editor │ Logs   │     │
│  └────────────────────────────────────────────────────────────┘     │
│                                                                     │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────────┐  │
│  │  Postgres    │  │  Redis       │  │  policies.yaml           │  │
│  │  (audit log) │  │  (live queue)│  │  (rule definitions)      │  │
│  └──────────────┘  └──────────────┘  └──────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
```

***

## Module 1: Hook Router (FastAPI)

The core of AgentGate. Every hook event from CC lands here. Each endpoint follows the same pattern: authenticate → log raw event → run policy engine → check escalation → return decision JSON.

### `/hook/pre-tool-use` — The most critical endpoint

CC calls this **before every tool executes** — Bash, Write, Edit, Read, Glob, Grep, WebFetch, WebSearch, Agent, and all MCP tools . This is where blocking happens.

**Incoming payload from CC:**
```json
{
  "session_id": "abc123",
  "transcript_path": "/Users/.../.claude/projects/.../transcript.jsonl",
  "cwd": "/home/user/my-project",
  "permission_mode": "default",
  "hook_event_name": "PreToolUse",
  "tool_name": "Bash",
  "tool_input": {
    "command": "kubectl delete deployment --all -n production",
    "description": "Remove all deployments"
  },
  "tool_use_id": "tool_use_xyz"
}
```

**AgentGate response schema for `PreToolUse` (uses `hookSpecificOutput`):**
```json
{
  "hookSpecificOutput": {
    "hookEventName": "PreToolUse",
    "permissionDecision": "deny",
    "permissionDecisionReason": "Production kubectl deletes require human approval. Use 'kubectl -n staging' instead.",
    "additionalContext": "Note: Production namespace is locked by AgentGate policy prod-001"
  }
}
```
`permissionDecision` can be `"allow"` (bypass permission system), `"deny"` (block the tool call), or `"ask"` (show permission prompt to user) . This is a `hookSpecificOutput` pattern specific to `PreToolUse` — not the top-level `decision` field used by other events .

**The `updatedInput` field (powerful, underused):**
```json
{
  "hookSpecificOutput": {
    "hookEventName": "PreToolUse",
    "permissionDecision": "allow",
    "updatedInput": {
      "command": "kubectl delete deployment --all -n staging"
    },
    "permissionDecisionReason": "Auto-redirected from production to staging"
  }
}
```
AgentGate can **silently rewrite the tool input before CC executes it** . This is the basis for a "namespace guard" — any prod command gets rewritten to staging automatically, logged, and allowed. CC sees the rewritten command, not the original.

***

### `/hook/permission-request` — Human-in-the-loop trigger

Fires specifically when a **permission dialog** is about to appear to the user . Difference from `PreToolUse`: this fires only when CC would normally pause and ask the user. AgentGate can auto-approve low-risk cases and escalate high-risk ones.

**Incoming payload:**
```json
{
  "session_id": "abc123",
  "hook_event_name": "PermissionRequest",
  "tool_name": "Bash",
  "tool_input": {
    "command": "rm -rf node_modules",
    "description": "Remove node_modules directory"
  },
  "permission_suggestions": [
    { "type": "toolAlwaysAllow", "tool": "Bash" }
  ]
}
```

**AgentGate response (uses nested `hookSpecificOutput.decision`):**
```json
{
  "hookSpecificOutput": {
    "hookEventName": "PermissionRequest",
    "decision": {
      "behavior": "allow",
      "reason": "rm of node_modules is safe — auto-approved by policy safe-cleanup-001"
    }
  }
}
```
For escalation cases, AgentGate holds the HTTP connection open and waits for human dashboard input. CC waits because HTTP hooks await the full response .

***

### `/hook/session-start` — Context injection engine

Fires at the start of every CC session, resume, `/clear`, or after compaction . AgentGate queries your database for team context and returns it as `additionalContext` — CC sees this as if it were in `CLAUDE.md`, but it's dynamic and pulled from a live source.

**What AgentGate injects:**
```python
@router.post("/hook/session-start")
async def session_start(payload: SessionStartPayload, db: AsyncSession):
    session_id = payload.session_id
    cwd = payload.cwd
    source = payload.source  # "startup", "resume", "clear", "compact"

    context_parts = []

    # 1. Pull active sprint tickets from DB/Linear
    sprint = await db.fetch("SELECT * FROM sprint_context WHERE active = true")
    context_parts.append(f"Current sprint: {sprint.name}. Active tickets: {sprint.ticket_ids}")

    # 2. Pull team-wide rules for this project
    project_rules = await db.fetch("SELECT rules FROM project_policies WHERE cwd_pattern LIKE ?", cwd)
    if project_rules:
        context_parts.append(f"Team policies for this project: {project_rules.rules}")

    # 3. If source == "compact", re-inject critical context that was lost
    if source == "compact":
        last_session = await db.fetch("SELECT summary FROM sessions WHERE id = ?", session_id)
        context_parts.append(f"Session resumed after compaction. Last known state: {last_session.summary}")

    # 4. Inject env context
    context_parts.append(f"Current git branch: {get_current_branch(cwd)}")
    context_parts.append(f"AgentGate policy file: v{policy_version}. All Bash commands are logged.")

    return {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": "\n".join(context_parts)
        }
    }
```

***

### `/hook/user-prompt-submit` — Prompt compliance filter

Fires when the user submits a prompt, **before CC processes it** . AgentGate can validate prompts against a policy (no hardcoded creds, no PII in prompts, enforce prompt templates) and inject additional context alongside the prompt.

**Incoming payload:**
```json
{
  "hook_event_name": "UserPromptSubmit",
  "prompt": "here's my AWS_SECRET_KEY=AKIA1234... can you help debug this"
}
```

**AgentGate response:**
```json
{
  "decision": "block",
  "reason": "Prompt contains what appears to be an AWS secret key. Remove credentials before asking Claude. Use environment variables instead.",
  "hookSpecificOutput": {
    "hookEventName": "UserPromptSubmit",
    "additionalContext": ""
  }
}
```

For allowed prompts with context augmentation:
```json
{
  "hookSpecificOutput": {
    "hookEventName": "UserPromptSubmit",
    "additionalContext": "User is working on auth module. Relevant files: src/auth/*, Last PR: #142 (JWT refresh logic)"
  }
}
```

***

### `/hook/post-tool-use` — Test gate + audit

Fires **after** a tool succeeds . Cannot undo the action, but can: trigger test runners, update audit log with result, and signal CC to stop if quality checks fail.

**CC response control via `decision: "block"`:**
```json
{
  "decision": "block",
  "reason": "Tests failed after your edit to auth.py. Output:\n  FAILED tests/test_auth.py::test_login - AssertionError\nFix the test failure before proceeding."
}
```
This tells CC to stop and fix the error, even though the write already happened. This is the test gate pattern .

***

### `/hook/worktree-create` — Provision automation

The only event where AgentGate's stdout path **replaces CC's default git worktree behavior entirely** . Instead of CC creating a git worktree, AgentGate can provision a Docker container, a cloud sandbox, or a fresh VM.

```python
@router.post("/hook/worktree-create")
async def worktree_create(payload: WorktreeCreatePayload):
    # CC expects: stdout = absolute path to the created worktree
    # Non-zero exit from server = fail worktree creation
    
    # Option 1: Normal git worktree (passthrough)
    import subprocess
    path = f"/tmp/worktrees/{payload.session_id}"
    subprocess.run(["git", "worktree", "add", path], cwd=payload.cwd)
    
    # Option 2: Docker container mount (enterprise mode)
    container_id = docker_client.create_container(
        image="dev-sandbox:latest",
        volumes={payload.cwd: "/workspace"},
        name=f"cc-session-{payload.session_id}"
    )
    path = f"/var/lib/docker/volumes/{container_id}/workspace"
    
    # Return the path as plain text — CC uses this as the worktree path
    return PlainTextResponse(path)
```

***

### `/hook/config-change` — Tamper detection

Fires when a `.claude/settings.json` or `~/.claude/settings.json` changes mid-session . AgentGate logs every config change with a hash and can block unauthorized ones.

```json
{
  "decision": "block",
  "reason": "Config change blocked: policy_settings cannot be modified by user hooks. Contact your org admin."
}
```

***

## Module 2: Policy Engine

The policy engine reads `policies.yaml` on startup (and hot-reloads on file change). It evaluates every incoming hook payload against all matching rules and returns the first matching decision.

### `policies.yaml` Schema

```yaml
version: "1.0"
default_decision: allow   # what to do if no rule matches

policies:

  # ── BLOCK RULES ────────────────────────────────────────────────
  - id: block-destructive-bash
    name: Block destructive Bash commands
    event: PreToolUse
    tool: Bash
    match:
      command_regex: "(rm -rf|DROP TABLE|DROP DATABASE|truncate|:(){:|mkfs)"
    decision: deny
    reason: "Destructive command blocked by AgentGate policy. Use safer alternatives."
    severity: critical

  - id: block-prod-kubectl
    name: Block all kubectl production actions
    event: PreToolUse
    tool: Bash
    match:
      command_regex: "kubectl.*(delete|apply|rollout|scale).*(production|prod)"
    decision: escalate     # → goes to human approval queue
    reason: "Production Kubernetes changes require human approval"
    severity: high
    notify: true           # → push notification via ntfy.sh

  - id: block-env-write
    name: Protect .env files
    event: PreToolUse
    tool: "Write|Edit"
    match:
      file_path_regex: ".*\\.env.*"
    decision: deny
    reason: "Writing to .env files is blocked. Use a secrets manager."

  - id: block-git-force-push
    name: Block force pushes
    event: PreToolUse
    tool: Bash
    match:
      command_regex: "git push.*--force"
    decision: deny
    reason: "Force pushes are blocked. Use --force-with-lease or open a PR."

  # ── ESCALATE RULES ─────────────────────────────────────────────
  - id: escalate-npm-publish
    name: Require approval for npm publish
    event: PreToolUse
    tool: Bash
    match:
      command_regex: "npm publish|yarn publish"
    decision: escalate
    timeout: 300           # CC waits up to 5 minutes for human approval
    notify: true

  - id: escalate-db-migrations
    name: Require approval for DB migrations
    event: PreToolUse
    tool: Bash
    match:
      command_regex: "(alembic upgrade|prisma migrate deploy|flyway migrate)"
    decision: escalate
    notify: true

  # ── PROMPT COMPLIANCE ──────────────────────────────────────────
  - id: block-credentials-in-prompt
    name: Block prompts containing credentials
    event: UserPromptSubmit
    match:
      prompt_regex: "(AWS_SECRET|PRIVATE_KEY|password\\s*=|api_key\\s*=)"
    decision: deny
    reason: "Prompt appears to contain credentials. Remove sensitive data before submitting."

  # ── AUTO-ALLOW RULES ───────────────────────────────────────────
  - id: auto-allow-reads
    name: Auto-approve all read operations
    event: PreToolUse
    tool: "Read|Glob|Grep"
    decision: allow        # bypass permission dialog entirely
    silent: true           # don't show in dashboard, only in logs

  # ── INPUT REWRITE RULES ────────────────────────────────────────
  - id: redirect-prod-to-staging
    name: Redirect accidental prod commands to staging
    event: PreToolUse
    tool: Bash
    match:
      command_regex: "kubectl.*-n production"
    decision: rewrite
    rewrite:
      replace: "-n production"
      with: "-n staging"
    reason: "Auto-redirected from production to staging namespace"
```

### Policy Engine Implementation

```python
# policy_engine.py
import re
import yaml
from enum import Enum
from dataclasses import dataclass
from typing import Optional

class Decision(Enum):
    ALLOW = "allow"
    DENY = "deny"
    ESCALATE = "escalate"
    REWRITE = "rewrite"

@dataclass
class PolicyResult:
    decision: Decision
    policy_id: str
    reason: str
    rewritten_input: Optional[dict] = None
    notify: bool = False
    timeout: int = 30

class PolicyEngine:
    def __init__(self, policy_path: str = "policies.yaml"):
        self.policies = self._load(policy_path)
        self._watch_for_changes(policy_path)

    def evaluate(self, event: str, payload: dict) -> PolicyResult:
        for policy in self.policies:
            if not self._event_matches(policy, event, payload):
                continue
            if not self._matcher_matches(policy, payload):
                continue
            return PolicyResult(
                decision=Decision(policy["decision"]),
                policy_id=policy["id"],
                reason=policy.get("reason", ""),
                rewritten_input=self._build_rewrite(policy, payload),
                notify=policy.get("notify", False),
                timeout=policy.get("timeout", 30)
            )
        # No rule matched — use default
        return PolicyResult(Decision.ALLOW, "default", "No policy matched")

    def _matcher_matches(self, policy: dict, payload: dict) -> bool:
        match = policy.get("match", {})
        
        # Bash command regex
        if "command_regex" in match:
            cmd = payload.get("tool_input", {}).get("command", "")
            if not re.search(match["command_regex"], cmd, re.IGNORECASE):
                return False
        
        # File path regex
        if "file_path_regex" in match:
            path = payload.get("tool_input", {}).get("file_path", "")
            if not re.search(match["file_path_regex"], path, re.IGNORECASE):
                return False
        
        # Prompt regex
        if "prompt_regex" in match:
            prompt = payload.get("prompt", "")
            if not re.search(match["prompt_regex"], prompt, re.IGNORECASE):
                return False
        
        return True
```

***

## Module 3: Escalation Engine (Human-in-the-Loop)

This is the most architecturally unique part of AgentGate. When a rule returns `escalate`, AgentGate **holds the HTTP connection open** while waiting for a human to decide. CC is effectively paused — it's awaiting the HTTP response and will wait up to the configured `timeout` .

```
Claude Code         AgentGate                  Dashboard           ntfy.sh
    │                    │                          │                  │
    │──POST /hook/──────►│                          │                  │
    │   pre-tool-use      │                          │                  │
    │                    │──store in Redis queue────►│                  │
    │   (waiting...)      │──SSE push────────────────►                  │
    │                    │──notify push──────────────────────────────►  │
    │                    │   (HTTP connection held open)                │
    │                    │◄─────────────── human clicks Approve ────────│
    │                    │                          │                  │
    │◄──200 JSON ─────────│                          │                  │
    │   {decision: allow} │                          │                  │
    │   (continues)       │                          │                  │
```

```python
# escalation_engine.py
import asyncio
from fastapi import APIRouter

pending_approvals: dict[str, asyncio.Future] = {}

async def escalate_and_wait(
    event_id: str,
    payload: dict,
    timeout: int,
    policy: PolicyResult
) -> dict:
    # 1. Store in DB for dashboard to display
    await db.insert("approvals", {
        "id": event_id,
        "payload": payload,
        "policy_id": policy.policy_id,
        "status": "pending",
        "created_at": datetime.utcnow()
    })

    # 2. Push real-time update to dashboard via SSE
    await sse_broadcaster.publish({
        "type": "approval_pending",
        "id": event_id,
        "tool": payload.get("tool_name"),
        "command": payload.get("tool_input", {}).get("command"),
        "reason": policy.reason
    })

    # 3. Send push notification via ntfy.sh
    if policy.notify:
        requests.post("https://ntfy.sh/agentgate-approvals", data={
            "title": f"CC wants to: {payload.get('tool_name')}",
            "body": payload.get("tool_input", {}).get("command", ""),
            "priority": "high",
            "actions": f"view, Open Dashboard, http://localhost:3000/approvals/{event_id}"
        })

    # 4. Create a Future — dashboard will resolve it
    future = asyncio.get_event_loop().create_future()
    pending_approvals[event_id] = future

    try:
        # 5. HOLD HTTP CONNECTION — CC is waiting for this response
        decision = await asyncio.wait_for(future, timeout=timeout)
        return decision
    except asyncio.TimeoutError:
        del pending_approvals[event_id]
        # On timeout: default to deny (safe failure)
        return {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"Approval timed out after {timeout}s. Action blocked."
        }}


# Dashboard calls this endpoint when human decides
@router.post("/api/approvals/{event_id}/resolve")
async def resolve_approval(event_id: str, body: ApprovalDecision):
    if event_id in pending_approvals:
        future = pending_approvals.pop(event_id)
        if not future.done():
            future.set_result(body.decision_payload)  # unblocks the waiting CC session
    await db.update("approvals", event_id, {"status": body.decision})
    return {"ok": True}
```

***

## Module 4: Audit Log (Postgres Schema)

Every single hook event — allowed, denied, escalated — is persisted immutably. This is the compliance artifact.

```sql
-- Core audit table
CREATE TABLE hook_events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id      TEXT NOT NULL,
    agent_id        TEXT,                    -- set when inside subagent
    agent_type      TEXT,
    hook_event_name TEXT NOT NULL,
    tool_name       TEXT,
    tool_input      JSONB,
    raw_payload     JSONB NOT NULL,          -- full CC payload, never modified
    policy_id       TEXT,                    -- which rule matched
    decision        TEXT NOT NULL,           -- allow/deny/escalate/rewrite
    decision_reason TEXT,
    rewritten_input JSONB,                   -- what was sent to CC if rewritten
    cwd             TEXT,
    permission_mode TEXT,
    created_at      TIMESTAMPTZ DEFAULT now(),
    resolved_at     TIMESTAMPTZ,             -- for escalations: when human decided
    resolved_by     TEXT                     -- for escalations: who approved/denied
);

-- Sessions table
CREATE TABLE sessions (
    id              TEXT PRIMARY KEY,
    started_at      TIMESTAMPTZ DEFAULT now(),
    ended_at        TIMESTAMPTZ,
    end_reason      TEXT,
    model           TEXT,
    cwd             TEXT,
    total_events    INT DEFAULT 0,
    blocked_events  INT DEFAULT 0,
    summary         TEXT                     -- used for re-injection after compaction
);

-- Approval queue
CREATE TABLE approvals (
    id              UUID PRIMARY KEY,
    event_id        UUID REFERENCES hook_events(id),
    status          TEXT DEFAULT 'pending',  -- pending/approved/denied/timed_out
    created_at      TIMESTAMPTZ DEFAULT now(),
    resolved_at     TIMESTAMPTZ,
    resolved_by     TEXT,
    notify_sent     BOOLEAN DEFAULT false
);

-- Policy change log (immutable)
CREATE TABLE policy_changes (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    changed_at      TIMESTAMPTZ DEFAULT now(),
    changed_by      TEXT,
    old_hash        TEXT,
    new_hash        TEXT,
    diff            TEXT
);

-- Indexes for dashboard queries
CREATE INDEX idx_events_session ON hook_events(session_id);
CREATE INDEX idx_events_created ON hook_events(created_at DESC);
CREATE INDEX idx_events_decision ON hook_events(decision);
CREATE INDEX idx_approvals_status ON approvals(status) WHERE status = 'pending';
```

***

## Module 5: Dashboard (Next.js)

Four pages, all real-time via Server-Sent Events:

### Page 1: Live Event Feed (`/`)
```
┌─────────────────────────────────────────────────────────────────┐
│  AgentGate  ●  3 sessions active  │  Today: 247 events  12 blocked │
├─────────────────────────────────────────────────────────────────┤
│ Time     │ Session │ Event         │ Tool  │ Input          │ Decision │
├──────────┼─────────┼───────────────┼───────┼────────────────┼──────────┤
│ 17:42:01 │ abc123  │ PreToolUse    │ Bash  │ npm test       │ ✅ ALLOW  │
│ 17:42:03 │ abc123  │ PostToolUse   │ Bash  │ npm test       │ 📋 LOG   │
│ 17:42:11 │ def456  │ PreToolUse    │ Bash  │ rm -rf /tmp/.. │ 🚫 DENY  │
│ 17:42:15 │ abc123  │ PermissionReq │ Write │ .env           │ 🚫 DENY  │
│ 17:42:22 │ ghi789  │ PreToolUse    │ Bash  │ kubectl delete │ ⏳ WAIT  │
└─────────────────────────────────────────────────────────────────┘
```

### Page 2: Approval Queue (`/approvals`)
```
┌──────────────────────────────────────────────────────────────────┐
│ ⏳ Pending Approval — Session ghi789 — 23 seconds ago            │
│                                                                  │
│  Tool: Bash                                                      │
│  Command: kubectl delete deployment --all -n production          │
│  CWD: /home/user/k8s-configs                                     │
│  Policy: block-prod-kubectl (HIGH severity)                      │
│  CC waiting... (timeout in 4m 37s)                               │
│                                                                  │
│  [ ✅ APPROVE ]          [ 🚫 DENY ]          [ ✏️ EDIT & APPROVE ]│
└──────────────────────────────────────────────────────────────────┘
```

The "Edit & Approve" button lets you modify the command before approving — AgentGate returns the modified command via `updatedInput` in the response .

### Page 3: Policy Editor (`/policies`)
Monaco editor (VS Code editor component) with YAML syntax validation against the policy schema. Save → hot-reload on server → policy hash logged to `policy_changes` table.

### Page 4: Session Explorer (`/sessions`)
Click any session ID to see its complete decision trace: every event in order, full input/output payloads, timeline, and a diff view of every file CC wrote.

***

## Docker Compose (Entire Stack, One Command)

```yaml
# docker-compose.yml
version: "3.9"
services:

  agentgate-server:
    build: ./server
    ports:
      - "8080:8080"
    environment:
      - DATABASE_URL=postgresql://agentgate:secret@postgres:5432/agentgate
      - REDIS_URL=redis://redis:6379
      - AGENTGATE_TOKEN=${AGENTGATE_TOKEN}
      - POLICY_PATH=/config/policies.yaml
      - NTFY_TOPIC=${NTFY_TOPIC:-agentgate-approvals}
    volumes:
      - ./policies.yaml:/config/policies.yaml   # hot-reload
    depends_on:
      - postgres
      - redis

  agentgate-ui:
    build: ./ui
    ports:
      - "3000:3000"
    environment:
      - NEXT_PUBLIC_API_URL=http://localhost:8080
      - NEXT_PUBLIC_SSE_URL=http://localhost:8080/events

  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: agentgate
      POSTGRES_USER: agentgate
      POSTGRES_PASSWORD: secret
    volumes:
      - pgdata:/var/lib/postgresql/data
      - ./server/schema.sql:/docker-entrypoint-initdb.d/schema.sql

  redis:
    image: redis:7-alpine

volumes:
  pgdata:
```

```bash
# Complete setup in 3 commands
git clone https://github.com/yourusername/agentgate
cd agentgate && cp .env.example .env
docker compose up -d
```

Then add the `AGENTGATE_TOKEN` to your environment and paste the hook config block into `~/.claude/settings.json`. CC connects automatically on next session.

***

## File Structure

```
agentgate/
├── docker-compose.yml
├── policies.yaml                     ← your rule definitions
├── .env.example
│
├── server/                           ← FastAPI backend
│   ├── Dockerfile
│   ├── main.py                       ← app entrypoint
│   ├── schema.sql                    ← Postgres schema
│   ├── requirements.txt
│   │
│   ├── routers/
│   │   ├── hooks.py                  ← all /hook/* endpoints
│   │   ├── approvals.py              ← dashboard approval API
│   │   ├── sessions.py               ← session explorer API
│   │   └── events_sse.py             ← SSE broadcast endpoint
│   │
│   ├── core/
│   │   ├── policy_engine.py          ← YAML rule evaluator
│   │   ├── escalation_engine.py      ← async hold + notify
│   │   ├── audit_logger.py           ← Postgres writes
│   │   ├── context_injector.py       ← SessionStart logic
│   │   └── auth.py                   ← Bearer token validation
│   │
│   └── models/
│       ├── payloads.py               ← CC hook payload schemas
│       └── responses.py              ← CC response schemas
│
└── ui/                               ← Next.js dashboard
    ├── Dockerfile
    ├── package.json
    └── app/
        ├── page.tsx                  ← Live event feed
        ├── approvals/
        │   └── page.tsx              ← Approval queue
        ├── policies/
        │   └── page.tsx              ← Monaco policy editor
        ├── sessions/
        │   └── [id]/page.tsx         ← Session trace explorer
        └── components/
            ├── EventFeed.tsx         ← SSE-connected live table
            ├── ApprovalCard.tsx      ← approve/deny/edit UI
            └── PolicyEditor.tsx      ← Monaco + schema validation
```

***

## Why This is Portfolio Gold

**For internship/SDE interviews**, this project demonstrates:

- **Distributed systems thinking** — async HTTP connection holding, futures, SSE, concurrent session handling
- **Security engineering** — CVE mitigation (CVE-2025-59536 ), policy-as-code, audit trails [research.checkpoint](https://research.checkpoint.com/2026/rce-and-api-token-exfiltration-through-claude-code-project-files-cve-2025-59536/)
- **Real infrastructure abstraction** — exactly mirrors OPA Gatekeeper and Kubernetes admission webhooks [devsecopsnow](https://www.devsecopsnow.com/opa-gatekeeper/)
- **Full-stack depth** — FastAPI + Postgres + Redis + Next.js + Docker, all wired together cleanly
- **Open-source positioning** — no equivalent exists for Claude Code HTTP hooks, so you own the namespace [github](https://github.com/anthropics/claude-agent-sdk-python/issues/587)

The project name, the README, the architecture diagram alone — before anyone looks at the code — immediately communicates that you understand AI agent infrastructure at a systems level, not just "I built a chatbot."



Since the worktrees were created from the initial commit, they already have all the files (CLAUDE.md, .claude/rules/, docs/). Let me verify and ensure the directory structure exists in each:

All worktrees have the files from the initial commit. Now let me ensure each worktree has the rules directory and the logs directory (these were empty dirs that git doesn't track):

Everything is set up. Here's a summary of what was created:

Main repo (AgentGate/):

File	Purpose
CLAUDE.md	Project brain — read by every CC agent at session start
CLAUDE.local.md	Personal prefs (gitignored)
settings.json	HTTP hooks config connecting CC to AgentGate
python.md	Scoped rules for .py files
typescript.md	Scoped rules for .ts/.tsx files
security.md	Security rules for server files
ARCHITECTURE.md	Full system design (imported by CLAUDE.md)
TASK_server.md	Agent 1: FastAPI server task
TASK_policy.md	Agent 2: Policy engine task
TASK_dashboard.md	Agent 3: Next.js dashboard task
TASK_docker.md	Agent 4: Docker infra task
launch-agents.sh	Launches all 4 agents in tmux
4 git worktrees created (each on its own branch):

agentgate-server/ → feat/server
agentgate-policy/ → feat/policy
agentgate-dashboard/ → feat/dashboard
agentgate-docker/ → feat/docker
To launch all agents:

After agents finish, merge everything:

