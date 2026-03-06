'use client'

import React, { useState, useEffect } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'

interface Session {
  id: string
  started_at: string
  ended_at?: string
  end_reason?: string
  model?: string
  cwd: string
  total_events: number
  blocked_events: number
  status: 'active' | 'ended'
}

export default function SessionsPage() {
  const [sessions, setSessions] = useState<Session[]>([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState<'all' | 'active' | 'ended'>('all')

  useEffect(() => {
    const loadSessions = async () => {
      try {
        const token = document.cookie
          .split('; ')
          .find(row => row.startsWith('agentgate_token='))
          ?.split('=')[1]

        const res = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8080'}/api/sessions`,
          {
            headers: {
              'Content-Type': 'application/json',
              ...(token ? { Authorization: `Bearer ${token}` } : {}),
            },
          }
        )
        if (res.ok) {
          const data = await res.json()
          setSessions(data.sessions || [])
        }
      } catch (err) {
        console.error('Failed to load sessions:', err)
      } finally {
        setLoading(false)
      }
    }

    loadSessions()
  }, [])

  const filteredSessions = sessions.filter((s) => {
    if (filter === 'active') return s.status === 'active'
    if (filter === 'ended') return s.status === 'ended'
    return true
  })

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold">Sessions</h1>
          <p className="text-muted-foreground">View Claude Code session history</p>
        </div>

        <div className="flex gap-2">
          {(['all', 'active', 'ended'] as const).map((f) => (
            <Badge
              key={f}
              variant={filter === f ? 'default' : 'secondary'}
              className="cursor-pointer"
              onClick={() => setFilter(f)}
            >
              {f.charAt(0).toUpperCase() + f.slice(1)}
            </Badge>
          ))}
        </div>
      </div>

      {loading && (
        <Card>
          <CardContent className="py-8">
            <p className="text-center text-muted-foreground">Loading...</p>
          </CardContent>
        </Card>
      )}

      {!loading && filteredSessions.length === 0 && (
        <Card>
          <CardContent className="py-8">
            <p className="text-center text-muted-foreground">
              No sessions found.
            </p>
          </CardContent>
        </Card>
      )}

      <div className="space-y-4">
        {filteredSessions.map((session) => (
          <Card key={session.id} className={session.status === 'active' ? 'border-green-500' : ''}>
            <CardHeader>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Badge variant={session.status === 'active' ? 'default' : 'secondary'}>
                    {session.status}
                  </Badge>
                  <span className="font-mono text-sm">{session.id.slice(0, 12)}...</span>
                </div>
                <span className="text-sm text-muted-foreground">
                  {new Date(session.started_at).toLocaleString()}
                </span>
              </div>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
                <div>
                  <span className="text-muted-foreground">Model:</span>
                  <div className="font-medium">{session.model || 'Unknown'}</div>
                </div>
                <div>
                  <span className="text-muted-foreground">Events:</span>
                  <div className="font-medium">{session.total_events}</div>
                </div>
                <div>
                  <span className="text-muted-foreground">Blocked:</span>
                  <div className="font-medium text-red-500">{session.blocked_events}</div>
                </div>
                <div>
                  <span className="text-muted-foreground">CWD:</span>
                  <div className="font-mono text-xs truncate">{session.cwd}</div>
                </div>
              </div>

              {session.ended_at && (
                <div className="mt-4 pt-4 border-t text-sm text-muted-foreground">
                  Ended: {new Date(session.ended_at).toLocaleString()}
                  {session.end_reason && ` — ${session.end_reason}`}
                </div>
              )}
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  )
}
