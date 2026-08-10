import { CaseSnapshot, Run, TimelineEvent } from './lib/api'

export const phases = ['intake','triage','map','hypothesis','deep-analysis','validation','evidence','report','final']
export const stages = ['memory','recon','attack_surface','attack_execution','vulnerability_confirmation','evidence_learning','report']

export type CaseState = {
  phase?: string; scope?: { targets?: string[] }; policy?: { mode?: string }; orchestrator?: { status?: string; current_stage?: string; stage_status?: Record<string,string>; confirmation_required?: unknown[]; approvals?: unknown[] }; blockers?: unknown[]; attack_queue?: unknown[]; evidence?: unknown[]; findings?: unknown[]; history?: unknown[]
}
export function stateOf(snapshot?: CaseSnapshot): CaseState { return (snapshot?.state ?? {}) as CaseState }
export function activeRuns(runs: Run[]) { return runs.filter((run) => run.status === 'running' && run.provenance === 'native_runtime') }
export function displayStatus(value?: string) { return value || 'unknown' }
export function attention(state: CaseState) { return [ { key:'blockers', count: state.blockers?.length ?? 0 }, { key:'approvals', count: (state.orchestrator?.confirmation_required?.length ?? 0) + (state.orchestrator?.approvals?.length ?? 0) }, { key:'queue', count: state.attack_queue?.length ?? 0 } ].filter((item) => item.count > 0) }
export function latestEvents(events: TimelineEvent[], count = 6) { return [...events].sort((a,b) => b.revision - a.revision).slice(0, count) }
