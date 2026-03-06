-- AgentGate Database Schema
-- Auto-applied on container startup

-- Hook events audit log (immutable, append-only)
CREATE TABLE IF NOT EXISTS hook_events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id      TEXT NOT NULL,
    agent_id        TEXT,
    agent_type      TEXT,
    hook_event_name TEXT NOT NULL,
    tool_name       TEXT,
    tool_input      JSONB,
    raw_payload     JSONB NOT NULL,
    policy_id       TEXT,
    decision        TEXT NOT NULL,
    decision_reason TEXT,
    rewritten_input JSONB,
    cwd             TEXT,
    permission_mode TEXT,
    created_at      TIMESTAMPTZ DEFAULT now(),
    resolved_at     TIMESTAMPTZ,
    resolved_by     TEXT
);

-- Sessions tracking
CREATE TABLE IF NOT EXISTS sessions (
    id              TEXT PRIMARY KEY,
    started_at      TIMESTAMPTZ DEFAULT now(),
    ended_at        TIMESTAMPTZ,
    end_reason      TEXT,
    model           TEXT,
    cwd             TEXT,
    total_events    INT DEFAULT 0,
    blocked_events  INT DEFAULT 0,
    summary         TEXT
);

-- Approval queue for human-in-the-loop
CREATE TABLE IF NOT EXISTS approvals (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id        UUID REFERENCES hook_events(id) ON DELETE CASCADE,
    status          TEXT DEFAULT 'pending',  -- pending/approved/denied/timed_out
    created_at      TIMESTAMPTZ DEFAULT now(),
    resolved_at     TIMESTAMPTZ,
    resolved_by     TEXT,
    notify_sent     BOOLEAN DEFAULT false,
    payload         JSONB NOT NULL,
    policy_id       TEXT,
    policy_reason   TEXT
);

-- Policy change audit trail
CREATE TABLE IF NOT EXISTS policy_changes (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    changed_at      TIMESTAMPTZ DEFAULT now(),
    changed_by      TEXT,
    old_hash        TEXT,
    new_hash        TEXT,
    diff            TEXT
);

-- Indexes for dashboard queries
CREATE INDEX IF NOT EXISTS idx_events_session ON hook_events(session_id);
CREATE INDEX IF NOT EXISTS idx_events_created ON hook_events(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_events_decision ON hook_events(decision);
CREATE INDEX IF NOT EXISTS idx_approvals_status ON approvals(status) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_sessions_started ON sessions(started_at DESC);
