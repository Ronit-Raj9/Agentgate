'use client'

import React from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'

// Mock data for now - would be connected to API in production
const mockSessions = [
  {
    id: 'session-abc123',
    started_at: new Date().toISOString(),
    model: 'claude-sonnet-4-5-20250929',
    cwd: '/home/user/project',
    total_events: 42,
    blocked_events: 2,
    status: 'active',
  },
]

export default function SessionsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold">Sessions</h1>
        <p className="text-muted-foreground">View Claude Code session history</p>
      </div>

      <div className="space-y-4">
        {mockSessions.map((session) => (
          <Card key={session.id}>
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle>{session.id}</CardTitle>
                <Badge variant={session.status === 'active' ? 'default' : 'secondary'}>
                  {session.status}
                </Badge>
              </div>
              <CardDescription>
                Started: {new Date(session.started_at).toLocaleString()}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <div>
                  <div className="text-sm text-muted-foreground">Model</div>
                  <div className="font-medium">{session.model}</div>
                </div>
                <div>
                  <div className="text-sm text-muted-foreground">Total Events</div>
                  <div className="font-medium">{session.total_events}</div>
                </div>
                <div>
                  <div className="text-sm text-muted-foreground">Blocked</div>
                  <div className="font-medium text-destructive">{session.blocked_events}</div>
                </div>
                <div>
                  <div className="text-sm text-muted-foreground">Working Directory</div>
                  <div className="font-medium text-sm truncate">{session.cwd}</div>
                </div>
              </div>
            </CardContent>
          </Card>
        ))}

        {mockSessions.length === 0 && (
          <Card>
            <CardContent className="py-8">
              <p className="text-center text-muted-foreground">
                No sessions yet. Start a Claude Code session to see it here.
              </p>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  )
}
