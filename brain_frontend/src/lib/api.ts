export const API = import.meta.env.VITE_BRAIN_API ?? 'http://127.0.0.1:8765/api/v1'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, { headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) }, ...init })
  if (!response.ok) throw new Error(await response.text())
  return response.json() as Promise<T>
}

export const brainApi = {
  capabilities: () => request<{ capabilities: Capability[] }>('/capabilities'),
  cases: () => request<{ cases: CaseSnapshot[] }>('/cases'),
  createCase: (body: CreateCase) => request<CaseSnapshot>('/cases', { method: 'POST', body: JSON.stringify(body) }),
  snapshot: (id: string) => request<CaseSnapshot>(`/cases/${id}`),
  timeline: (id: string, after = 0) => request<{ events: TimelineEvent[] }>(`/cases/${id}/timeline?after_revision=${after}`),
  runs: (id: string) => request<{ runs: Run[] }>(`/cases/${id}/runs`),
  operations: (id: string) => request<Graph>(`/cases/${id}/operational-graph`),
  knowledge: (id: string) => request<Graph>(`/cases/${id}/knowledge-graph`),
  command: (id: string, command: 'start' | 'cancel', revision?: number, adapter: 'synthetic' | 'orchestrator' = 'synthetic') => request<{ run: Run }>(`/cases/${id}/commands/${command}`, { method: 'POST', body: JSON.stringify({ expected_revision: revision, idempotency_key: crypto.randomUUID(), adapter }) }),
}

export type Capability = { id: string; label: string; status: string; detail: string; provenance: string }
export type CreateCase = { target_url: string; name?: string; scope: string[]; policy_mode: 'interactive' | 'guided' | 'autopilot'; lane: string; objective?: Record<string, unknown> }
export type TimelineEvent = { event_id: string; revision: number; type: string; timestamp: string; actor: string; payload: Record<string, unknown> }
export type CaseSnapshot = { case_id: string; workflow_id: string; revision: number; state: Record<string, any> }
export type Run = { run_id: string; worker_id: string; adapter: string; status: string; provenance: string; message: string; pid?: number; heartbeat_at?: string; return_code?: number }
export type Graph = { nodes: GraphNode[]; edges: GraphEdge[] }
export type GraphNode = { id: string; label: string; kind: string; status?: string; provenance?: string; data?: Record<string, unknown> }
export type GraphEdge = { id: string; source: string; target: string; label: string; confidence?: number; provenance?: string }
