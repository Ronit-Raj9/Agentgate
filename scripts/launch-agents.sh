#!/bin/bash
set -e

echo "🚀 Launching AgentGate multi-agent build..."

# Install tmux if not present
command -v tmux >/dev/null || { echo "Install tmux first: sudo apt install tmux"; exit 1; }

mkdir -p ../logs

# Kill existing session if any
tmux kill-session -t agentgate 2>/dev/null || true

# Create new tmux session (detached, stays alive without terminal)
tmux new-session -d -s agentgate -x 220 -y 50

# ── Agent 1: Server ──────────────────────────────────────────────
tmux send-keys -t agentgate "
  cd ../agentgate-server && \
  claude \
    -p \"\$(cat docs/TASK_server.md)\" \
    --dangerously-skip-permissions \
    --output-format stream-json \
    --max-budget-usd 3.00 \
    -y \
  2>&1 | tee ../logs/agent-server.jsonl
" Enter

# ── Agent 2: Policy Engine ───────────────────────────────────────
tmux split-window -h -t agentgate
tmux send-keys -t agentgate "
  cd ../agentgate-policy && \
  claude \
    -p \"\$(cat docs/TASK_policy.md)\" \
    --dangerously-skip-permissions \
    --output-format stream-json \
    --max-budget-usd 2.00 \
    -y \
  2>&1 | tee ../logs/agent-policy.jsonl
" Enter

# ── Agent 3: Dashboard ───────────────────────────────────────────
tmux split-window -v -t agentgate:0.0
tmux send-keys -t agentgate "
  cd ../agentgate-dashboard && \
  claude \
    -p \"\$(cat docs/TASK_dashboard.md)\" \
    --dangerously-skip-permissions \
    --output-format stream-json \
    --max-budget-usd 3.00 \
    -y \
  2>&1 | tee ../logs/agent-dashboard.jsonl
" Enter

# ── Agent 4: Docker Infra ────────────────────────────────────────
tmux split-window -v -t agentgate:0.1
tmux send-keys -t agentgate "
  cd ../agentgate-docker && \
  claude \
    -p \"\$(cat docs/TASK_docker.md)\" \
    --dangerously-skip-permissions \
    --output-format stream-json \
    --max-budget-usd 1.00 \
    -y \
  2>&1 | tee ../logs/agent-docker.jsonl
" Enter

tmux select-layout -t agentgate tiled

echo ""
echo "✅ All 4 agents launched in tmux session 'agentgate'"
echo ""
echo "Commands:"
echo "  Watch all agents:     tmux attach -t agentgate"
echo "  Detach again:         Ctrl+B then D"
echo "  Watch server log:     tail -f ../logs/agent-server.jsonl | jq -r '.content[0].text // empty'"
echo "  Watch all logs:       tail -f ../logs/*.jsonl | jq -r '.content[0].text // empty'"
echo "  Kill everything:      tmux kill-session -t agentgate"
