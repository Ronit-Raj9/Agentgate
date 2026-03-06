'use client'

import React, { useEffect, useState, useCallback } from 'react'
import { createSSEConnection, type HookEvent, type Approval } from '@/lib/api'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'

function getDecisionColor(decision: string): string {
  switch (decision) {
    case 'allow':
      return 'default'
    case 'deny':
      return 'destructive'
    case 'escalate':
    case 'hold':
      return 'secondary'
    default:
      return 'outline'
  }
}

export function EventFeed() {
  const [events, setEvents] = useState<HookEvent[]>([])
  const [connected, setConnected] = useState(false)

  const handleEvent = useCallback((event: HookEvent) => {
    setEvents((prev) => [event, ...prev.slice(0, 99)])
  }, [])

  const handleApprovalRequest = useCallback((approval: Approval) => {
    // Show toast notification for new approval
    console.log('New approval request:', approval)
  }, [])

  useEffect(() => {
    const { connect, disconnect } = createSSEConnection({
      onHookEvent: handleEvent,
      onApprovalRequest: handleApprovalRequest,
      onError: () => setConnected(false),
    })

    connect()
    setConnected(true)

    return () => disconnect()
  }, [handleEvent, handleApprovalRequest])

  return (
    <Card>
      <CardHeader>
        <CardTitle>Live Event Feed</CardTitle>
        <CardDescription>
          Real-time events from Claude Code hooks
          <Badge variant={connected ? 'default' : 'destructive'} className="ml-2">
            {connected ? 'Connected' : 'Disconnected'}
          </Badge>
        </CardDescription>
      </CardHeader>
      <CardContent>
        {events.length === 0 ? (
          <p className="text-center text-muted-foreground py-8">
            No events yet. Start a Claude Code session to see events.
          </p>
        ) : (
          <div className="space-y-2 max-h-[600px] overflow-y-auto">
            {events.map((event) => (
              <div
                key={event.id}
                className="flex items-center justify-between p-3 rounded-lg border bg-card"
              >
                <div className="flex-1">
                  <div className="flex items-center gap-2">
                    <Badge variant={getDecisionColor(event.decision)}>
                      {event.decision}
                    </Badge>
                    <span className="font-medium">{event.hook_event_name}</span>
                    {event.tool_name && (
                      <span className="text-sm text-muted-foreground">
                        ({event.tool_name})
                      </span>
                    )}
                  </div>
                  <div className="text-sm text-muted-foreground mt-1">
                    Session: {event.session_id}
                    {event.decision_reason && (
                      <span className="ml-2">• {event.decision_reason}</span>
                    )}
                  </div>
                </div>
                <div className="text-xs text-muted-foreground">
                  {new Date(event.created_at).toLocaleTimeString()}
                </div>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
