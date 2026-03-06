---
paths:
  - "server/**/*"
---

# Security Rules (loaded when editing server files)
- Never log raw hook payloads (may contain secrets in tool_input)
- Always validate AGENTGATE_TOKEN before processing any hook
- Use parameterized queries only — never string-format SQL
- Hash and never store raw tokens
