// API and SSE configuration for AgentGate Dashboard
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8080'

// ==================== Types ====================

export interface HookEvent {
  id: string
  session_id: string
  hook_event_name: string
  tool_name?: string
  decision: string
  decision_reason?: string
  created_at: string
  severity?: string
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
  expires_at?: string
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
  escalated_events?: number
  status: 'active' | 'ended'
}

export interface SessionDetail extends Session {
  summary?: string
  events: HookEvent[]
}

export interface Stats {
  active_sessions: number
  total_sessions_today: number
  today_events: number
  today_blocked: number
  today_escalated: number
  pending_approvals: number
  policy_rules: number
}

export interface PolicyStatus {
  version: string
  rule_count: number
  active_rules: number
  path: string
  last_loaded: string
}

// ==================== Auth Helpers ====================

export function getAuthHeaders(): Record<string, string> {
  const token = getAuthToken()
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }
}

export function getAuthToken(): string | null {
  // Try cookie first
  const cookieToken = document.cookie
    .split('; ')
    .find(row => row.startsWith('agentgate_token='))
    ?.split('=')[1]

  if (cookieToken) return cookieToken

  // Fallback to localStorage for dev
  return localStorage.getItem('agentgate_token')
}

export function setAuthToken(token: string): void {
  localStorage.setItem('agentgate_token', token)
  document.cookie = `agentgate_token=${token}; path=/; max-age=86400`
}

// ==================== Stats API ====================

export async function fetchStats(): Promise<Stats> {
  const res = await fetch(`${API_BASE_URL}/api/stats`, {
    headers: getAuthHeaders(),
  })
  if (!res.ok) throw new Error('Failed to fetch stats')
  return res.json()
}

// ==================== Events API ====================

export interface EventsListResponse {
  events: HookEvent[]
  total: number
  has_more: boolean
}

export async function fetchEvents(
  limit = 50,
  offset = 0,
  filters?: {
    session_id?: string
    decision?: string
    since?: string
  }
): Promise<EventsListResponse> {
  const params = new URLSearchParams({
    limit: limit.toString(),
    offset: offset.toString(),
    ...filters,
  })

  const res = await fetch(
    `${API_BASE_URL}/api/events?${params.toString()}`,
    { headers: getAuthHeaders() }
  )
  if (!res.ok) throw new Error('Failed to fetch events')
  return res.json()
}

// ==================== Sessions API ====================

export interface SessionsListResponse {
  sessions: Session[]
  total: number
}

export async function fetchSessions(
  limit = 50,
  filter?: 'all' | 'active' | 'ended'
): Promise<SessionsListResponse> {
  const params = new URLSearchParams({ limit: limit.toString() })
  if (filter && filter !== 'all') {
    params.append('active', filter === 'active' ? 'true' : 'false')
  }

  const res = await fetch(
    `${API_BASE_URL}/api/sessions?${params.toString()}`,
    { headers: getAuthHeaders() }
  )
  if (!res.ok) throw new Error('Failed to fetch sessions')
  return res.json()
}

export async function fetchSessionDetail(sessionId: string): Promise<SessionDetail> {
  const res = await fetch(
    `${API_BASE_URL}/api/sessions/${sessionId}`,
    { headers: getAuthHeaders() }
  )
  if (!res.ok) {
    if (res.status === 404) throw new Error('Session not found')
    throw new Error('Failed to fetch session')
  }
  return res.json()
}

// ==================== Approvals API ====================

export interface ApprovalsListResponse {
  approvals: Approval[]
}

export async function fetchApprovals(): Promise<Approval[]> {
  const res = await fetch(`${API_BASE_URL}/api/approvals`, {
    headers: getAuthHeaders(),
  })
  if (!res.ok) throw new Error('Failed to fetch approvals')
  const data: ApprovalsListResponse = await res.json()
  return data.approvals || []
}

export async function fetchApprovalHistory(limit = 50): Promise<Approval[]> {
  const res = await fetch(
    `${API_BASE_URL}/api/approvals/history?limit=${limit}`,
    { headers: getAuthHeaders() }
  )
  if (!res.ok) throw new Error('Failed to fetch approval history')
  const data: ApprovalsListResponse = await res.json()
  return data.approvals || []
}

export async function fetchApproval(approvalId: string): Promise<Approval> {
  const res = await fetch(
    `${API_BASE_URL}/api/approvals/${approvalId}`,
    { headers: getAuthHeaders() }
  )
  if (!res.ok) {
    if (res.status === 404) throw new Error('Approval not found')
    throw new Error('Failed to fetch approval')
  }
  return res.json()
}

export async function resolveApproval(
  approvalId: string,
  decision: 'approved' | 'denied',
  options?: {
    resolver?: string
    modified_input?: Record<string, unknown>
    note?: string
  }
): Promise<{ success: boolean; message: string }> {
  const res = await fetch(
    `${API_BASE_URL}/api/approvals/${approvalId}/resolve`,
    {
      method: 'POST',
      headers: {
        ...getAuthHeaders(),
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        decision,
        resolver: options?.resolver || 'dashboard',
        modified_input: options?.modified_input,
        note: options?.note,
      }),
    }
  )
  if (!res.ok) {
    const error = await res.text()
    throw new Error(error || 'Failed to resolve approval')
  }
  return res.json()
}

export async function cancelApproval(approvalId: string): Promise<{ success: boolean; message: string }> {
  const res = await fetch(
    `${API_BASE_URL}/api/approvals/${approvalId}`,
    {
      method: 'DELETE',
      headers: getAuthHeaders(),
    }
  )
  if (!res.ok) {
    const error = await res.text()
    throw new Error(error || 'Failed to cancel approval')
  }
  return res.json()
}

// ==================== Policies API ====================

export interface PolicyResponse {
  status: PolicyStatus
  content?: string
}

export async function fetchPolicies(): Promise<PolicyResponse> {
  const res = await fetch(`${API_BASE_URL}/api/policies`, {
    headers: getAuthHeaders(),
  })
  if (!res.ok) throw new Error('Failed to fetch policies')
  return res.json()
}

export async function savePolicies(
  content: string,
  changedBy?: string
): Promise<{ success: boolean; message: string; new_hash: string }> {
  const res = await fetch(`${API_BASE_URL}/api/policies`, {
    method: 'POST',
    headers: {
      ...getAuthHeaders(),
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ content, changed_by: changedBy || 'dashboard' }),
  })
  if (!res.ok) {
    const error = await res.text()
    throw new Error(error || 'Failed to save policies')
  }
  return res.json()
}

// ==================== SSE Connection Manager ====================

export interface SSECallbacks {
  onHookEvent?: (event: HookEvent) => void
  onApprovalRequest?: (approval: Approval) => void
  onApprovalResolved?: (data: { id: string; status: string; resolver: string }) => void
  onHeartbeat?: (data: { type: string; ts: string }) => void
  onError?: (error: Event) => void
}

export function createSSEConnection(callbacks: SSECallbacks): {
  connect: () => void
  disconnect: () => void
  isConnected: () => boolean
} {
  let eventSource: EventSource | null = null
  let reconnectTimeout: ReturnType<typeof setTimeout> | null = null
  let connected = false

  const connect = () => {
    if (eventSource) return

    const url = `${API_BASE_URL}/events`
    console.log('Connecting to SSE:', url)

    eventSource = new EventSource(url, {
      withCredentials: false,
    })

    // Hook event handler
    eventSource.addEventListener('hook_event', (event) => {
      try {
        const data = JSON.parse(event.data)
        callbacks.onHookEvent?.(data)
      } catch (e) {
        console.error('Failed to parse hook_event:', e)
      }
    })

    // Approval pending handler
    eventSource.addEventListener('approval_pending', (event) => {
      try {
        const data = JSON.parse(event.data)
        callbacks.onApprovalRequest?.(data)
      } catch (e) {
        console.error('Failed to parse approval_pending:', e)
      }
    })

    // Approval resolved handler
    eventSource.addEventListener('approval_resolved', (event) => {
      try {
        const data = JSON.parse(event.data)
        callbacks.onApprovalResolved?.(data)
      } catch (e) {
        console.error('Failed to parse approval_resolved:', e)
      }
    })

    // Heartbeat handler
    eventSource.addEventListener('heartbeat', (event) => {
      try {
        const data = JSON.parse(event.data)
        callbacks.onHeartbeat?.(data)
      } catch (e) {
        console.debug('Heartbeat:', data)
      }
    })

    // Open handler
    eventSource.onopen = () => {
      console.log('SSE connection opened')
      connected = true
    }

    // Error handler with auto-reconnect
    eventSource.onerror = (error) => {
      console.error('SSE error:', error)
      connected = false

      callbacks.onError?.(error)

      // Auto-reconnect after 3 seconds
      reconnectTimeout = setTimeout(() => {
        console.log('Reconnecting to SSE...')
        if (eventSource && eventSource.readyState === EventSource.CLOSED) {
          disconnect()
          connect()
        }
      }, 3000)
    }
  }

  const disconnect = () => {
    if (eventSource) {
      eventSource.close()
      eventSource = null
      connected = false
    }
    if (reconnectTimeout) {
      clearTimeout(reconnectTimeout)
      reconnectTimeout = null
    }
  }

  const isConnected = () => connected && eventSource?.readyState === EventSource.OPEN

  return { connect, disconnect, isConnected }
}
