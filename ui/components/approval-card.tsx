'use client'

import React, { useState, useEffect } from 'react'
import { fetchApprovals, resolveApproval, type Approval } from '@/lib/api'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'

interface ApprovalCardProps {
  approval: Approval
  onResolved: (id: string) => void
}

export function ApprovalCard({ approval, onResolved }: ApprovalCardProps) {
  const [resolving, setResolving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleResolve = async (decision: 'approved' | 'denied') => {
    setResolving(true)
    setError(null)

    try {
      await resolveApproval(approval.id, decision)
      onResolved(approval.id)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to resolve approval')
    } finally {
      setResolving(false)
    }
  }

  const statusColors: Record<string, 'default' | 'secondary' | 'destructive'> = {
    pending: 'secondary',
    approved: 'default',
    denied: 'destructive',
    timed_out: 'secondary',
  }

  return (
    <Card className={approval.status === 'pending' ? 'border-primary/50' : ''}>
      <CardHeader>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Badge variant={statusColors[approval.status] || 'secondary'}>
              {approval.status}
            </Badge>
            <span className="font-medium">{approval.event_type}</span>
          </div>
          <span className="text-sm text-muted-foreground">
            {new Date(approval.created_at).toLocaleString()}
          </span>
        </div>
        <CardDescription className="text-base">
          {approval.policy_reason}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="space-y-4">
          <div className="bg-muted p-3 rounded-md font-mono text-sm">
            <div className="text-muted-foreground">Tool: {approval.tool_name}</div>
            {approval.input_preview && (
              <div className="mt-1 text-foreground">{approval.input_preview}</div>
            )}
          </div>

          {error && (
            <div className="text-destructive text-sm">{error}</div>
          )}

          {approval.status === 'pending' && (
            <div className="flex gap-2">
              <Button
                variant="default"
                onClick={() => handleResolve('approved')}
                disabled={resolving}
              >
                Approve
              </Button>
              <Button
                variant="destructive"
                onClick={() => handleResolve('denied')}
                disabled={resolving}
              >
                Deny
              </Button>
            </div>
          )}

          {approval.status !== 'pending' && (
            <div className="text-sm text-muted-foreground">
              Resolved: {approval.status}
              {approval.resolved_by && ` by ${approval.resolved_by}`}
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  )
}
