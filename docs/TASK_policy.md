# Agent Task: Build the Policy Engine

## Your Responsibility
Build ONLY the policy engine files inside server/core/ and the policies.yaml config.
Do not touch ui/, docker-compose.yml, or server/routers/.

## What You Must Build
1. `server/core/policy_engine.py` — YAML policy loader and rule evaluator
   - Load policies from `policies.yaml` at startup and on file change
   - Match rules against incoming hook payloads by event type, tool name, input patterns
   - Return decision: allow, deny, or escalate
   - Support glob patterns and regex in `input_contains` matchers
   - Hot-reload policies without server restart

2. `server/core/policy_models.py` — Pydantic models for policy rules
   - `PolicyRule`: name, event, match conditions, action, reason
   - `PolicySet`: collection of rules with validation
   - `MatchCondition`: tool_name, input_contains, input_regex patterns

3. `policies.yaml` — Default policy ruleset
   - Block destructive operations (rm -rf, DROP TABLE, etc.)
   - Escalate git push, deployment commands
   - Allow common read operations
   - At least 10 well-thought-out default rules

4. `tests/test_policy_engine.py` — Comprehensive tests
   - Test each rule type (allow, deny, escalate)
   - Test pattern matching (glob, regex, substring)
   - Test hot-reload behavior
   - Test malformed YAML handling
   - Test rule priority/ordering

## Success Criteria
- Policy engine correctly evaluates all rule types
- Hot-reload works without dropping in-flight requests
- `pytest tests/test_policy_engine.py` passes with zero failures
- Default policies cover common dangerous operations

## Do Not Stop Until
All 4 files are written and tests pass.
