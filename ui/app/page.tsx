'use client'

import { EventFeed } from '@/components/event-feed'

export default function HomePage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold">Dashboard</h1>
        <p className="text-muted-foreground">
          Real-time event feed from Claude Code hooks
        </p>
      </div>

      <EventFeed />
    </div>
  )
}
