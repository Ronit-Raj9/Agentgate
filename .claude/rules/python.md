---
paths:
  - "**/*.py"
---

# Python Rules (loaded when editing .py files)
- Use `async def` for all database operations
- Import order: stdlib → third-party → local (enforced by isort)
- Use `Annotated` type hints with FastAPI's `Depends` for DI
- All exceptions must be caught and returned as HTTP exceptions, never raise raw
