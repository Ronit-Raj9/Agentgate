'use client'

import React, { useState, useEffect } from 'react'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

interface PolicyStatus {
  version: string
  rule_count: number
  active_rules: number
  path: string
  last_loaded: string
}

export default function PoliciesPage() {
  const [policyStatus, setPolicyStatus] = useState<PolicyStatus | null>(null)
  const [content, setContent] = useState<string>('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saveSuccess, setSaveSuccess] = useState<string | null>(null)

  const loadPolicies = async () => {
    try {
      const token = document.cookie
        .split('; ')
        .find(row => row.startsWith('agentgate_token='))
        ?.split('=')[1]

      const res = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8080'}/api/policies`,
        {
          headers: {
            'Content-Type': 'application/json',
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
          },
        }
      )
      if (res.ok) {
        const data = await res.json()
        setPolicyStatus(data.status)
        setContent(data.content || '')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load policies')
    } finally {
      setLoading(false)
    }
  }

  const savePolicies = async () => {
    setSaving(true)
    setError(null)
    setSaveSuccess(null)

    try {
      const token = document.cookie
        .split('; ')
        .find(row => row.startsWith('agentgate_token='))
        ?.split('=')[1]

      const res = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8080'}/api/policies`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
          },
          body: JSON.stringify({ content, changed_by: 'dashboard' }),
        }
      )

      if (res.ok) {
        const data = await res.json()
        setSaveSuccess(data.message)
        loadPolicies()
      } else {
        const errData = await res.json()
        setError(errData.detail || 'Failed to save policies')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save policies')
    } finally {
      setSaving(false)
    }
  }

  useEffect(() => {
    loadPolicies()
  }, [])

  if (loading) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-3xl font-bold">Policies</h1>
          <p className="text-muted-foreground">View and edit policy rules</p>
        </div>
        <Card>
          <CardContent className="py-8">
            <p className="text-center text-muted-foreground">Loading...</p>
          </CardContent>
        </Card>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold">Policies</h1>
          <p className="text-muted-foreground">
            View and edit policy rules (YAML)
          </p>
        </div>

        {policyStatus && (
          <div className="flex gap-2">
            <Badge variant="default">v{policyStatus.version}</Badge>
            <Badge variant="secondary">{policyStatus.active_rules} active rules</Badge>
          </div>
        )}
      </div>

      {error && (
        <Card className="border-destructive">
          <CardContent className="py-4">
            <p className="text-destructive">{error}</p>
          </CardContent>
        </Card>
      )}

      {saveSuccess && (
        <Card className="border-green-500">
          <CardContent className="py-4">
            <p className="text-green-600">{saveSuccess}</p>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Policy Editor</CardTitle>
          <CardDescription>
            Edit policies.yaml and save to hot-reload the policy engine
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <div className="text-sm text-muted-foreground">
                Path: <code className="bg-muted px-1 rounded">{policyStatus?.path}</code>
              </div>
              <div className="flex gap-2">
                <Button variant="outline" onClick={loadPolicies}>
                  Reload
                </Button>
                <Button onClick={savePolicies} disabled={saving}>
                  {saving ? 'Saving...' : 'Save Changes'}
                </Button>
              </div>
            </div>

            <textarea
              value={content}
              onChange={(e) => setContent(e.target.value)}
              className="w-full h-[500px] font-mono text-sm bg-muted p-4 rounded-md border border-input resize-none focus:outline-none focus:ring-2 focus:ring-ring"
              spellCheck={false}
            />

            <div className="bg-muted p-4 rounded-md text-sm">
              <h3 className="font-medium mb-2">Quick Reference</h3>
              <div className="grid grid-cols-2 gap-4 text-xs text-muted-foreground">
                <div>
                  <strong>Events:</strong> PreToolUse, SessionStart, PermissionRequest,
                  UserPromptSubmit, PostToolUse, Stop, SessionEnd
                </div>
                <div>
                  <strong>Actions:</strong> allow, deny, escalate
                </div>
                <div>
                  <strong>Match fields:</strong> tool_name, input_contains, input_regex
                </div>
                <div>
                  <strong>Priority:</strong> Higher = evaluated first
                </div>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
