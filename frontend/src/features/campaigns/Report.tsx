import { ArrowRight, CalendarDays, Eye, Plus, Radar, Target, Undo2, Wallet } from 'lucide-react'
import type { Signal } from '../intelligence/api'
import type { Campaign } from './api'
import type { SectionProps } from './Plans'
import { money } from './forms'

const count = (value: string | number | null) => value === null ? '—' : BigInt(value).toLocaleString('zh-CN')

export function Summary({ campaign }: { campaign: Campaign }) {
  const { progress, spent_fen, budget_fen, target_posts, target_views } = campaign
  const { overdue, manual, totals, items } = progress
  return <div className="cp-stats">
    <div>
      <span><Target />手动登记</span>
      <strong>{count(manual)} <small>/ {count(target_posts)} 篇</small></strong>
      <progress aria-label="目标篇数完成进度" value={manual} max={target_posts} />
    </div>
    <div>
      <span><CalendarDays />待执行</span>
      <strong>{items.length - manual - progress.simulated} <small>项</small></strong>
      <small className={overdue ? 'cp-alert' : undefined}>{overdue} 项逾期</small>
    </div>
    <div>
      <span><Eye />累计浏览</span>
      <strong>{count(totals.views)}</strong>
      <small>{target_views ? '目标 ' + count(target_views) + ' 次' : '未设浏览目标'}</small>
    </div>
    <div>
      <span><Wallet />已支出</span>
      <strong>{money(spent_fen)}</strong>
      {spent_fen > budget_fen ? <small className="cp-alert">超支 {money(spent_fen - budget_fen)}</small>
        : <small>预算 {money(budget_fen)}</small>}
    </div>
  </div>
}

export function Costs({ campaign, readonly, open, today }: SectionProps & { today: string }) {
  const { start_on, end_on, expenses, spent_fen, budget_fen } = campaign
  return <section className="cp-section" aria-label="预算与费用">
    <div className="cp-between">
      <h3>活动预算 {money(budget_fen)}</h3>
      {!readonly && <button className="button primary small" disabled={start_on > today} onClick={() => open('expense')}>
        <Plus />登记费用
      </button>}
    </div>
    <div className="cp-between">
      <span>已支出 {money(spent_fen)}</span>
      {spent_fen > budget_fen ? <strong className="cp-alert">超支 {money(spent_fen - budget_fen)}</strong>
        : <strong>剩余 {money(budget_fen - spent_fen)}</strong>}
    </div>
    <progress aria-label="活动预算使用进度" value={spent_fen} max={budget_fen || 1} />
    <p className="form-hint">仅汇总手动登记的费用，不自动分摊模型调用成本。{start_on > today && '活动开始后可登记费用。'}</p>
    {!expenses.length && <div className="cp-empty"><Wallet />暂无费用记录</div>}
    <div>{expenses.map(e => <div className="cp-cost" key={e.id}>
      <div><strong>{e.note}</strong>
        <small>{e.spent_on}{(e.spent_on < start_on || e.spent_on > end_on) && ' · 超出活动周期'}</small></div>
      {e.voided ? <small><s>{money(e.amount_fen)}</s> · 已撤销</small> : <>
        <strong>{money(e.amount_fen)}</strong>
        {!readonly && <button className="button small" onClick={() => open({ void: e })}><Undo2 />撤销费用</button>}
      </>}
    </div>)}</div>
  </section>
}

export function Results({ campaign: { progress, target_views } }: { campaign: Campaign }) {
  const { totals, manual, simulated, platforms } = progress
  const rows = [...platforms, {
    channel: '合计', metrics: totals, manual, simulated, planned: platforms.reduce((sum, p) => sum + p.planned, 0),
  }]
  return <section className="cp-section" aria-label="成效分析">
    <div className="cp-between">
      <h3>平台成效</h3>
      <span>已回填浏览量 {totals.view_samples} / {manual} 篇</span>
    </div>
    {target_views && totals.views !== null && <progress aria-label="浏览目标完成进度" value={Number(totals.views)} max={target_views} />}
    <p className="form-hint">仅统计手动登记的发布数据。各项按已填值相加，“—”表示尚无数据，0 表示已填零。</p>
    <div className="cp-table" role="region" aria-label="平台统计" tabIndex={0}>
      <table>
        <thead><tr><th>平台</th><th>排期</th><th>手动登记</th><th>模拟</th><th>已填浏览</th>
          <th>浏览</th><th>点赞</th><th>收藏</th><th>评论</th></tr></thead>
        <tbody>{rows.map(row => <tr key={row.channel}>
          <th scope="row">{row.channel}</th><td>{row.planned}</td><td>{row.manual}</td>
          <td>{row.simulated}</td><td>{row.metrics.view_samples} / {row.manual}</td><td>{count(row.metrics.views)}</td>
          <td>{count(row.metrics.likes)}</td><td>{count(row.metrics.saves)}</td><td>{count(row.metrics.comments)}</td>
        </tr>)}</tbody>
      </table>
    </div>
  </section>
}

export function Sources({ signals, intelligence }: { signals: Signal[]; intelligence: () => void }) {
  return <section className="cp-section" aria-label="关联情报">
    <div className="cp-between">
      <h3>活动参考</h3>
      <button className="button small" onClick={intelligence}>前往市场情报<ArrowRight /></button>
    </div>
    {!signals.length && <div className="cp-empty"><Radar />暂无关联情报，可在编辑活动时选择。</div>}
    {signals.map(s => <article key={s.id} className="cp-source">
      <small>{s.category} · {s.observed_on}{s.archived && ' · 已归档'}</small>
      <strong>{s.title}</strong>
      <p>{s.summary}</p>
      <small>来源　{s.source}</small>
    </article>)}
  </section>
}
