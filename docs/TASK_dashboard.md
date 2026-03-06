# Agent Task: Build the AgentGate Dashboard

## Your Responsibility
Build ONLY the ui/ directory (Next.js 15 app). Do not touch server/, docker-compose.yml, or policies.yaml.

## What You Must Build
1. `ui/package.json` — Next.js 15, shadcn/ui, TypeScript dependencies
2. `ui/tsconfig.json` — Strict TypeScript config
3. `ui/next.config.js` — Next.js config with API proxy to backend
4. `ui/tailwind.config.ts` — Tailwind CSS config with shadcn theme
5. `ui/app/layout.tsx` — Root layout with dark mode support, sidebar navigation
6. `ui/app/page.tsx` — Dashboard home: real-time event feed via SSE
7. `ui/app/approvals/page.tsx` — Pending approvals queue with approve/deny buttons
8. `ui/app/sessions/page.tsx` — Session list with timeline view
9. `ui/app/policies/page.tsx` — Policy viewer/editor (read policies.yaml via API)
10. `ui/components/event-feed.tsx` — SSE-connected live event stream component
11. `ui/components/approval-card.tsx` — Single approval item with action buttons
12. `ui/components/session-timeline.tsx` — Visual timeline of events in a session
13. `ui/components/nav-sidebar.tsx` — Sidebar navigation component
14. `ui/components/ui/` — shadcn/ui components (button, card, badge, etc.)
15. `ui/lib/api.ts` — Typed API client for backend communication
16. `ui/lib/sse.ts` — SSE connection manager with reconnection logic
17. `ui/lib/types.ts` — Shared TypeScript interfaces matching backend schemas

## Design Requirements
- Dark mode by default, with toggle
- Responsive layout (mobile-friendly)
- Real-time updates — no polling, use SSE
- Color-coded decisions: green=allow, red=deny, yellow=escalate/pending
- Toast notifications for new approval requests

## Success Criteria
- `npm run build` completes with zero errors
- `npm run lint` passes
- All pages render without runtime errors
- SSE connection auto-reconnects on disconnect
- Approvals can be resolved from the dashboard

## Do Not Stop Until
All files are written and `npm run build` succeeds.
