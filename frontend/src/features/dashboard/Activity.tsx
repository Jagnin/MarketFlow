import { ArrowUpRight, ClipboardCheck, ListChecks, Wallet } from 'lucide-react'
import { count } from '../accounts/stats'
import { yuan } from '../writing/api'
import type { Navigate, Operations } from './api'

type ActivityProps = { operations: Operations; navigate: Navigate }

export function Activity({ operations: { review, jobs }, navigate }: ActivityProps) {
  const active = jobs.queued + jobs.running + jobs.cancelling
  const attention = jobs.failed + jobs.partial + jobs.interrupted
  const finished = jobs.succeeded + attention + jobs.cancelled
  return <section className="panel dash-activity" aria-label="当前进度">
    <div className="dash-heading"><h2>当前进度</h2><small>全部稿件与活动任务</small></div>
    <button className="dash-destination" onClick={() => navigate('queue')}>
      <span><ClipboardCheck />待审核<strong>{count(review.pending)}</strong><ArrowUpRight /></span>
      <small>草稿 {count(review.draft)} 份{review.returned > 0 && '（含退回 ' + count(review.returned) + ' 份）'} · 已批准 {count(review.approved)} 份</small>
    </button>
    <button className="dash-destination" onClick={() => navigate('jobs')}>
      <span><ListChecks />活动任务<strong>{count(active)}</strong><ArrowUpRight /></span>
      <small>排队 {jobs.queued} · 运行中 {jobs.running} · 取消中 {jobs.cancelling}</small>
    </button>
    {finished ? <details className="dash-note">
      <summary>期内创建且已结束 {count(finished)} 个 · 需关注 {count(attention)} 个</summary>
      成功 {jobs.succeeded} · 失败 {jobs.failed} · 部分完成 {jobs.partial} · 中断 {jobs.interrupted} · 已取消 {jobs.cancelled}
    </details> : <p className="dash-note">期内创建且已结束的任务暂无数据</p>}
  </section>
}

export function CostsPanel({ operations: { costs }, navigate }: ActivityProps) {
  return <section className="panel dash-costs" aria-label="模型费用">
    <div className="dash-heading"><h2><Wallet />模型费用</h2>
      <button className="dash-link" onClick={() => navigate('settings')}>模型与预算<ArrowUpRight /></button>
    </div>
    {costs.length ? <div className="dash-charges">{costs.map(row =>
      <div key={row.kind}>
        <span>{{ writing: 'AI 写稿', plan: '图文策划', intelligence: '智能选题', briefing: '每日简报' }[row.kind]}</span>
        <strong>{yuan(row.estimated_micro)}</strong>
        <small>待核对预留 {yuan(row.held_micro)}</small>
      </div>)}</div> : <p className="dash-note">暂无模型费用记录。本机模板和本机绘图不计入文本模型费用。</p>}
    {!!costs.length && <p className="dash-note">仅统计当前项目。估算来自用量回执，未收到回执的预留单列。实际费用以供应商账单为准。</p>}
  </section>
}
