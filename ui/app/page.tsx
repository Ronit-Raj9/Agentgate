'use client'

import React, { useState, useEffect, useCallback } from 'react'
import { createSSEConnection, type HookEvent, type Approval } from '@/lib/api'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'

interface Stats {
  active_sessions: number
  today_events: number
  today_blocked: number
  pending_approvals: number
}

export default function DashboardPage() {
  const [events, setEvents] = useState<HookEvent[]>([])
  const [stats, setStats] = useState<Stats | null>(null)
  const [pendingApprovals, setPendingApprovals] = useState<Approval[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadStats = useCallback(async () => {
    try {
      const token = document.cookie
        .split('; ')
        .find(row => row.startsWith('agentgate_token='))
        ?.split('=')[1]

      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8080'}/api/stats`, {
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      })
      if (res.ok) {
        const data = await res.json()
        setStats(data)
      }
    } catch (err) {
      console.error('Failed to load stats:', err)
    }
  }, [])

  const loadEvents = useCallback(async (limit = 50) => {
    try {
      const token = document.cookie
        .split('; ')
        .find(row => row.startsWith('agentgate_token='))
        ?.split('=')[1]

      const res = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8080'}/api/events?limit=${limit}`,
        {
          headers: {
            'Content-Type': 'application/json',
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
          },
        }
      )
      if (res.ok) {
        const data = await res.json()
        setEvents(data.events || [])
      }
    } catch (err) {
      console.error('Failed to load events:', err)
    }
  }, [])

  const loadPendingApprovals = useCallback(async () => {
    try {
      const token = document.cookie
        .split('; ')
        .find(row => row.startsWith('agentgate_token='))
        ?.split('=')[1]

      const res = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8080'}/api/approvals`,
        {
          headers: {
            'Content-Type': 'application/json',
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
          },
        }
      )
      if (res.ok) {
        const data = await res.json()
        setPendingApprovals(data.approvals || [])
      }
    } catch (err) {
      console.error('Failed to load pending approvals:', err)
    }
  }, [])

  useEffect(() => {
    // Initial load
    Promise.all([loadStats(), loadEvents(), loadPendingApprovals()]).finally(() => {
      setLoading(false)
    })

    // Connect to SSE for real-time updates
    const { connect, disconnect } = createSSEConnection({
      onHookEvent: (event) => {
        setEvents((prev) => [event, ...prev.slice(0, 99)])
        loadStats() // Refresh stats
      },
      onApprovalRequest: (approval) => {
        setPendingApprovals((prev) => [approval, ...prev])
        loadStats()
      },
      onApprovalResolved: ({ id }) => {
        setPendingApprovals((prev) => prev.filter((a) => a.id !== id))
        loadStats()
      },
    })

    connect()
    return () => disconnect()
  }, [loadStats, loadEvents, loadPendingApprovals])

  const getDecisionBadge = (decision: string) => {
    switch (decision) {
      case 'allow':
        return <Badge className="bg-green-600">ALLOW</Badge>
      case 'deny':
        return <Badge variant="destructive">DENY</Badge>
      case 'escalate':
        return <Badge className="bg-yellow-600">ESCALATE</Badge>
      case 'hold':
        return <Badge className="bg-blue-600">HOLD</Badge>
      default:
        return <Badge variant="secondary">{decision}</Badge>
    }
  }

  const getEventIcon = (eventName: string) => {
    const icons: Record<string, string> = {
      PreToolUse: '🔨',
      PostToolUse: '✅',
      SessionStart: '🚀',
      SessionEnd: '🏁',
      PermissionRequest: '🔐',
      UserPromptSubmit: '💬',
      Stop: '🛑',
      WorktreeCreate: '🌳',
      ConfigChange: '⚙️',
    }
    return icons[eventName] || '📋'
  }

  return (
    <div className="space-y-6">
      {/* Header Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Active Sessions
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold">{stats?.active_sessions || 0}</div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Today&apos;s Events
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold">{stats?.today_events || 0}</div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Blocked
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold text-red-500">{stats?.today_blocked || 0}</div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Pending Approvals
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold text-yellow-500">
              {stats?.pending_approvals || 0}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Pending Approvals Alert */}
      {pendingApprovals.length > 0 && (
        <Card className="border-yellow-500 bg-yellow-500/10">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              ⏳ Pending Approvals ({pendingApprovals.length})
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {pendingApprovals.slice(0, 3).map((approval) => (
                <div key={approval.id} className="flex items-center justify-between p-2 bg-background rounded">
                  <div>
                    <span className="font-mono text-sm">{approval.tool_name}</span>
                    {approval.input_preview && (
                      <span className="text-xs text-muted-foreground ml-2">
                        {approval.input_preview.slice(0, 50)}...
                      </span>
                    )}
                  </div>
                  <a
                    href="/approvals"
                    className="text-sm text-primary hover:underline"
                  >
                    Review →
                  </a>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Live Event Feed */}
      <Card>
        <CardHeader>
          <CardTitle>Live Event Feed</CardTitle>
        </CardHeader>
        <CardContent>
          {loading && (
            <div className="text-center py-8 text-muted-foreground">Loading...</div>
          )}

          {error && (
            <div className="text-center py-8 text-destructive">{error}</div>
          )}

          {!loading && events.length === 0 && (
            <div className="text-center py-8 text-muted-foreground">
              No events yet. Events will appear here in real-time.
            </div>
          )}

          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b">
                  <th className="text-left py-2 px-3">Time</th>
                  <th className="text-left py-2 px-3">Event</th>
                  <th className="text-left py-2 px-3">Tool</th>
                  <th className="text-left py-2 px-3">Decision</th>
                  <th className="text-left py-2 px-3 hidden md:table-cell">Reason</th>
                </tr>
              </thead>
              <tbody>
                {events.map((event) => (
                  <tr key={event.id} className="border-b hover:bg-muted/50">
                    <td className="py-2 px-3 font-mono text-xs">
                      {new Date(event.created_at).toLocaleTimeString()}
                    </td>
                    <td className="py-2 px-3">
                      <span className="mr-2">{getEventIcon(event.hook_event_name)}</span>
                      {event.hook_event_name}
                    </td>
                    <td className="py-2 px-3 font-mono text-xs">
                      {event.tool_name || '-'}
                    </td>
                    <td className="py-2 px-3">
                      {getDecisionBadge(event.decision)}
                    </td>
                    <td className="py-2 px-3 text-muted-foreground hidden md:table-cell max-w-xs truncate">
                      {event.decision_reason || '-'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
