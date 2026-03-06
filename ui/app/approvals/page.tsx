'use client'

import React, { useState, useEffect, useCallback } from 'react'
import { fetchApprovals, type Approval } from '@/lib/api'
import { createSSEConnection } from '@/lib/api'
import { ApprovalCard } from '@/components/approval-card'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'

export default function ApprovalsPage() {
  const [approvals, setApprovals] = useState<Approval[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadApprovals = async () => {
    try {
      const [pending, history] = await Promise.all([
        fetchApprovals(),
        fetchApprovals(), // In production, this would be a separate history endpoint
      ])
      setApprovals(pending)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load approvals')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadApprovals()

    const { connect, disconnect } = createSSEConnection({
      onApprovalRequest: (approval) => {
        setApprovals((prev) => [approval, ...prev])
      },
      onApprovalResolved: ({ id }) => {
        setApprovals((prev) => prev.filter((a) => a.id !== id))
      },
    })

    connect()
    return () => disconnect()
  }, [])

  const handleResolved = useCallback((id: string) => {
    setApprovals((prev) => prev.filter((a) => a.id !== id))
  }, [])

  const pendingCount = approvals.filter((a) => a.status === 'pending').length

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold">Approvals</h1>
        <p className="text-muted-foreground">
          Manage pending approval requests
          {pendingCount > 0 && (
            <Badge variant="destructive" className="ml-2">
              {pendingCount} pending
            </Badge>
          )}
        </p>
      </div>

      {loading && (
        <Card>
          <CardContent className="py-8">
            <p className="text-center text-muted-foreground">Loading...</p>
          </CardContent>
        </Card>
      )}

      {error && (
        <Card>
          <CardContent className="py-8">
            <p className="text-center text-destructive">{error}</p>
          </CardContent>
        </Card>
      )}

      {!loading && !error && approvals.length === 0 && (
        <Card>
          <CardContent className="py-8">
            <p className="text-center text-muted-foreground">
              No approval requests. All clear!
            </p>
          </CardContent>
        </Card>
      )}

      <div className="space-y-4">
        {approvals.map((approval) => (
          <ApprovalCard
            key={approval.id}
            approval={approval}
            onResolved={handleResolved}
          />
        ))}
      </div>
    </div>
  )
}
