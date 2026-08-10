export type Locale = 'en' | 'zh-CN'

type Dictionary = Record<string, string>

const en: Dictionary = {
  'nav.overview':'Overview','nav.execution':'Execution','nav.evidence':'Evidence','nav.history':'History','nav.settings':'Settings',
  'case.new':'Create case','case.empty.title':'Start a new case','case.empty.copy':'Create a scoped workspace first. This records the target and policy; it does not start an external agent.',
  'case.target':'Target URL','case.name':'Case name','case.policy':'Policy','case.create':'Create case','case.scope':'Scope',
  'header.local':'LOCAL WORKBENCH','header.revision':'Revision','header.connection':'Live updates',
  'overview.attention':'Needs attention','overview.queue':'Queued actions','overview.activity':'Latest activity','overview.phase':'Workflow phase','overview.evidence':'Evidence','overview.findings':'Findings','overview.runs':'Runs',
  'execution.title':'Execution','execution.copy':'Runtime state is labelled by its source. Only supervised local processes are live runtime.',
  'execution.start':'Start local verification','execution.start.copy':'Runs the built-in supervised fixture to verify the dashboard pipeline. It is not a Hunter, Claude, or remote worker.',
  'execution.cancel':'Cancel active run','execution.cancel.confirm':'Cancel the active local verification run?','execution.runs':'Worker runs','execution.topology':'Runtime topology','execution.stages':'Orchestration stages',
  'evidence.title':'Evidence workspace','evidence.copy':'Case evidence is authoritative. Graph relationships are an inspection aid, not a progress indicator.','evidence.records':'Case records','evidence.graph':'Knowledge relationships',
  'history.title':'Audit history','history.copy':'Hash-chained Case events, newest first.','history.empty':'No events match this Case yet.',
  'settings.title':'Case settings','settings.target':'Target','settings.capabilities':'Runtime capabilities','settings.unavailable':'Unavailable or deferred adapters cannot be started from this workbench.',
  'status.running':'Running','status.succeeded':'Succeeded','status.failed':'Failed','status.cancelled':'Cancelled','status.ready':'Ready','status.unavailable':'Unavailable','status.deferred':'Deferred','status.live':'Live','status.offline':'Offline','status.connecting':'Connecting','status.idle':'Idle','status.queued':'Queued','status.pending':'Pending','status.unknown':'Unknown',
  'provenance.native_runtime':'Local process','provenance.event_derived':'Case event','provenance.external_unavailable':'External unavailable','provenance.stale':'Stale','provenance.unknown':'Unknown source',
  'phase.intake':'Intake','phase.triage':'Triage','phase.map':'Map','phase.hypothesis':'Hypothesis','phase.deep-analysis':'Deep analysis','phase.validation':'Validation','phase.evidence':'Evidence','phase.report':'Report','phase.final':'Final',
  'stage.memory':'Memory','stage.recon':'Recon','stage.attack_surface':'Attack surface','stage.attack_execution':'Execution','stage.vulnerability_confirmation':'Confirmation','stage.evidence_learning':'Evidence learning','stage.report':'Report',
  'action.refresh':'Refresh','action.close':'Close','action.cancel':'Cancel','action.confirm':'Confirm','action.loading':'Working…','label.none':'None','label.blockers':'Blockers','label.approvals':'Approvals','label.connection':'Connection','label.case':'Case'
}
const zh: Dictionary = {
  'nav.overview':'概览','nav.execution':'执行','nav.evidence':'证据','nav.history':'历史','nav.settings':'设置',
  'case.new':'创建任务','case.empty.title':'创建新的 Case','case.empty.copy':'先创建一个有范围的工作区。此操作只记录目标和策略，不会启动外部 Agent。','case.target':'目标 URL','case.name':'Case 名称','case.policy':'策略','case.create':'创建任务','case.scope':'范围',
  'header.local':'本地工作台','header.revision':'修订版本','header.connection':'实时更新',
  'overview.attention':'待处理事项','overview.queue':'待执行动作','overview.activity':'最新活动','overview.phase':'工作流阶段','overview.evidence':'证据','overview.findings':'发现','overview.runs':'运行实例',
  'execution.title':'执行','execution.copy':'运行状态按来源标记。只有本地监督的进程才属于实时运行。','execution.start':'启动本地验证','execution.start.copy':'运行内置受监督演示 worker，用来验证 Dashboard 链路；它不是 Hunter、Claude 或远程 worker。','execution.cancel':'取消当前运行','execution.cancel.confirm':'确定取消正在进行的本地验证吗？','execution.runs':'Worker 运行','execution.topology':'运行拓扑','execution.stages':'编排阶段',
  'evidence.title':'证据工作区','evidence.copy':'Case 内证据是权威来源。图谱仅用于关系检查，不代表进度。','evidence.records':'Case 记录','evidence.graph':'知识关系',
  'history.title':'审计历史','history.copy':'按时间倒序展示的哈希链 Case 事件。','history.empty':'这个 Case 暂无匹配事件。',
  'settings.title':'Case 设置','settings.target':'目标','settings.capabilities':'运行能力','settings.unavailable':'未就绪或延迟的适配器不能从本工作台启动。',
  'status.running':'运行中','status.succeeded':'已完成','status.failed':'失败','status.cancelled':'已取消','status.ready':'就绪','status.unavailable':'不可用','status.deferred':'待接入','status.live':'已连接','status.offline':'离线','status.connecting':'连接中','status.idle':'空闲','status.queued':'排队中','status.pending':'待处理','status.unknown':'未知',
  'provenance.native_runtime':'本地进程','provenance.event_derived':'Case 事件','provenance.external_unavailable':'外部能力不可用','provenance.stale':'状态过期','provenance.unknown':'来源未知',
  'phase.intake':'接入','phase.triage':'初筛','phase.map':'测绘','phase.hypothesis':'假设','phase.deep-analysis':'深入分析','phase.validation':'验证','phase.evidence':'证据','phase.report':'报告','phase.final':'完成',
  'stage.memory':'记忆','stage.recon':'侦察','stage.attack_surface':'攻击面','stage.attack_execution':'执行','stage.vulnerability_confirmation':'确认','stage.evidence_learning':'证据学习','stage.report':'报告',
  'action.refresh':'刷新','action.close':'关闭','action.cancel':'取消','action.confirm':'确认','action.loading':'处理中…','label.none':'无','label.blockers':'阻塞项','label.approvals':'待审批','label.connection':'连接','label.case':'Case'
}
export const messages: Record<Locale, Dictionary> = { en, 'zh-CN': zh }
export function preferredLocale(): Locale { return localStorage.getItem('brain.locale') === 'en' ? 'en' : navigator.language.toLowerCase().startsWith('zh') ? 'zh-CN' : 'en' }
export function translate(locale: Locale, key: string): string { return messages[locale][key] ?? messages.en[key] ?? key }
export function formatDate(locale: Locale, value?: string): string { return value ? new Intl.DateTimeFormat(locale, { dateStyle:'medium', timeStyle:'medium' }).format(new Date(value)) : '—' }
