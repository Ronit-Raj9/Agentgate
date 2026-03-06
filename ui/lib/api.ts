// API and SSE configuration
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8080'

export interface HookEvent {
  id: string
  session_id: string
  hook_event_name: string
  tool_name?: string
  decision: string
  decision_reason?: string
  created_at: string
}

export interface Approval {
  id: string
  event_id: string
  status: 'pending' | 'approved' | 'denied' | 'timed_out'
  event_type?: string
  tool_name?: string
  input_preview?: string
  policy_reason?: string
  session_id?: string
  created_at: string
  resolved_at?: string
  resolved_by?: string
}

export interface Session {
  id: string
  started_at: string
  ended_at?: string
  end_reason?: string
  model?: string
  cwd: string
  total_events: number
  blocked_events: number
}

export async function fetchApprovals(): Promise<Approval[]> {
  const res = await fetch(`${API_BASE_URL}/api/approvals`, {
    headers: getAuthHeaders(),
  })
  if (!res.ok) throw new Error('Failed to fetch approvals')
  const data = await res.json()
  return data.approvals || []
}

export async function fetchApprovalHistory(limit = 50): Promise<Approval[]> {
  const res = await fetch(`${API_BASE_URL}/api/approvals/history?limit=${limit}`, {
    headers: getAuthHeaders(),
  })
  if (!res.ok) throw new Error('Failed to fetch approval history')
  const data = await res.json()
  return data.approvals || []
}

export async function resolveApproval(
  approvalId: string,
  decision: 'approved' | 'denied'
): Promise<{ success: boolean; message: string }> {
  const res = await fetch(`${API_BASE_URL}/api/approvals/${approvalId}/resolve`, {
    method: 'POST',
    headers: {
      ...getAuthHeaders(),
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ decision, resolver: 'dashboard' }),
  })
  if (!res.ok) {
    const error = await res.text()
    throw new Error(error || 'Failed to resolve approval')
  }
  return res.json()
}

export async function fetchEvents(limit = 100): Promise<HookEvent[]> {
  const res = await fetch(
    `${API_BASE_URL}/api/events?limit=${limit}`,
    {
      headers: getAuthHeaders(),
    }
  )
  if (!res.ok) throw new Error('Failed to fetch events')
  const data = await res.json()
  return data.events || []
}

export async function fetchSessions(): Promise<Session[]> {
  const res = await fetch(`${API_BASE_URL}/api/sessions`, {
    headers: getAuthHeaders(),
  })
  if (!res.ok) throw new Error('Failed to fetch sessions')
  const data = await res.json()
  return data.sessions || []
}

export function getAuthHeaders(): Record<string, string> {
  // Token is passed via cookie in production, or from env in development
  const token = document.cookie
    .split('; ')
    .find(row => row.startsWith('agentgate_token='))
    ?.split('=')[1]

  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }
}

// SSE connection manager
export interface SSECallbacks {
  onApprovalRequest?: (approval: Approval) => void
  onApprovalResolved?: (approval: { id: string; status: string; resolver: string }) => void
  onHookEvent?: (event: HookEvent) => void
  onError?: (error: Event) => void
}

export function createSSEConnection(callbacks: SSECallbacks): {
  connect: () => void
  disconnect: () => void
} {
  let eventSource: EventSource | null = null
  let reconnectTimeout: NodeJS.Timeout | null = null

  const connect = () => {
    const url = `${API_BASE_URL}/events`
    eventSource = new EventSource(url)

    eventSource.addEventListener('approval_request', (event) => {
      const data = JSON.parse(event.data)
      callbacks.onApprovalRequest?.(data)
    })

    eventSource.addEventListener('approval_resolved', (event) => {
      const data = JSON.parse(event.data)
      callbacks.onApprovalResolved?.(data)
    })

    eventSource.addEventListener('hook_event', (event) => {
      const data = JSON.parse(event.data)
      callbacks.onHookEvent?.(data)
    })

    eventSource.onerror = (error) => {
      callbacks.onError?.(error)
      // Auto-reconnect after 3 seconds
      reconnectTimeout = setTimeout(() => {
        disconnect()
        connect()
      }, 3000)
    }

    eventSource.onopen = () => {
      console.log('SSE connection opened')
    }
  }

  const disconnect = () => {
    if (eventSource) {
      eventSource.close()
      eventSource = null
    }
    if (reconnectTimeout) {
      clearTimeout(reconnectTimeout)
      reconnectTimeout = null
    }
  }

  return { connect, disconnect }
}
