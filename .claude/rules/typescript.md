---
paths:
  - "**/*.ts"
  - "**/*.tsx"
---

# TypeScript Rules (loaded when editing .ts/.tsx files)
- Use strict mode — no `any` types allowed
- Functional components only — no class components
- Use React Server Components where possible (Next.js app router)
- All API calls should use typed fetch wrappers with proper error handling
- Use `interface` over `type` for object shapes unless union types are needed
