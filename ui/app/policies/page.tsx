'use client'

import React from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'

export default function PoliciesPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold">Policies</h1>
        <p className="text-muted-foreground">View and edit policy rules</p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Policy Configuration</CardTitle>
          <CardDescription>
            Policies are defined in policies.yaml and hot-reloaded on changes
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="space-y-4">
            <div className="bg-muted p-4 rounded-md">
              <h3 className="font-medium mb-2">Editing Policies</h3>
              <ol className="list-decimal list-inside space-y-2 text-sm text-muted-foreground">
                <li>Edit the <code className="bg-background px-1 rounded">policies.yaml</code> file</li>
                <li>Changes are automatically detected and reloaded</li>
                <li>No server restart required</li>
              </ol>
            </div>

            <div className="bg-muted p-4 rounded-md font-mono text-xs overflow-x-auto">
              <pre>{`version: "1.0"
rules:
  - name: "Block rm -rf"
    event: PreToolUse
    match:
      tool_name: "Bash"
      input_contains: ["rm -rf"]
    action: deny
    reason: "Destructive operation blocked"

  - name: "Require approval for git push"
    event: PreToolUse
    match:
      tool_name: "Bash"
      input_contains: ["git push"]
    action: escalate
    reason: "Git push requires human approval"`}</pre>
            </div>

            <p className="text-sm text-muted-foreground">
              For the full policy schema and available options, see the documentation.
            </p>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
