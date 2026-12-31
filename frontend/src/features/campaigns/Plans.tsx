import { useState } from 'react'
import { CalendarDays, CalendarPlus, FilePenLine, Link2Off, Plus } from 'lucide-react'
import type { Seed } from '../writing/Writer'
import { statusNames } from '../review/api'
import type { Campaign, PlanItem } from './api'
import type { Action } from './forms'

export type Destinations = {
  calendar: (day: string) => void
  review: (id: number) => void
  publish: (key: string) => void
  write: (seed: Seed) => void
}
export type SectionProps = {
  campaign: Campaign
  readonly: boolean
  open: (action: Action) => void
}
const stages = {
  ...statusNames, topic: '选题', manual: '手动登记', simulated: '模拟发布', outdated: '版本已变',
}

export function Plans(props: SectionProps & Destinations) {
  const { campaign, readonly, open } = props
  const { items, overdue, simulated, images } = campaign.progress
  const [filter, choose] = useState('')
  const visible = items.filter(item => {
    if (filter === 'late') return item.overdue
    if (filter === 'outside') return item.outside
    return !filter || item.status === filter
  })
  const counts = items.reduce((all, item) => all.set(item.status, (all.get(item.status) || 0) + 1), new Map())
  return <section className="cp-section" aria-label="计划清单">
    <div className="cp-between">
      <div className="cp-flex">
        <h3>计划清单</h3>
        <select aria-label="筛选推广计划" value={filter} onChange={e => choose(e.target.value)}>
          <option value="">全部（{items.length}）</option>
          <option value="late">逾期（{overdue}）</option>
          <option value="outside">超出范围（{items.filter(i => i.outside).length}）</option>
          {Object.entries(stages).map(([status, name]) =>
            <option value={status} key={status}>{name}（{counts.get(status) ?? 0}）</option>)}
        </select>
      </div>
      {!readonly && <button className="button primary small" onClick={() => open('plan')}><Plus />添加推广计划</button>}
    </div>
    {!!items.length && <p className="form-hint">北京时间 · 配图 {images} 张 · 模拟发布 {simulated} 篇，不计入完成进度</p>}
    {!visible.length && <div className="cp-empty">
      <CalendarPlus />
      {items.length ? '没有匹配的计划' : readonly ? '暂无推广计划' : '添加选题或稿件排期，也可关联已有排期与发布记录。'}
      {items.length > 0 && <button className="button small" onClick={() => choose('')}>查看全部计划</button>}
    </div>}
    <div>{visible.map(item =>
      <PlanRow {...props} item={item} key={item.plan_id === null ? 'r' + item.record_id : 'p' + item.plan_id} />)}</div>
  </section>
}

function PlanRow({ campaign, item, readonly, open, write, calendar, review, publish }: SectionProps & Destinations & { item: PlanItem }) {
  const { topic, channel, kind, plan_id, version, planned_at, published_at, run_id, status } = item
  const origin = plan_id && version && planned_at ? { id: plan_id, version, planned_at } : undefined
  const at = planned_at ?? published_at
  const openDay = published_at ?? planned_at
  return <article className="cp-plan">
    {at && <time dateTime={at}>
      <strong>{at.slice(5, 10)}</strong>
      <span>{at.slice(11, 16)}</span>
      {at.slice(0, 4) !== campaign.start_on.slice(0, 4) && <span>{at.slice(0, 4)} 年</span>}
    </time>}
    <div className="cp-plan-info">
      <div className="cp-flex">
        <span className="pill cp-label" data-stage={status}>{stages[status]}</span>
        <small>{channel} · {kind}{item.images > 0 && ' · ' + item.images + ' 张图'}</small>
        {item.overdue && <span className="pill cp-late">逾期</span>}
        {item.outside && <span className="pill cp-late">超出范围</span>}
      </div>
      <strong>{topic}</strong>
      {status === 'outdated' && <small>稿件有更新，请在日历中核对关联版本。</small>}
      {published_at && <small>{planned_at ? '已排期' : '未排期'} · {status === 'manual' ? '登记' : '模拟'}于 {published_at.replace('T', ' ')}</small>}
    </div>
    <div className="cp-flex">
      {!readonly && status === 'topic' && origin &&
        <button className="button small" onClick={() => write({ topic, channel, kind, audience: campaign.audience, origin })}>
          <FilePenLine />去写稿
        </button>}
      {run_id !== null && (item.revision !== null && (item.record_id !== null || status === 'approved')
        ? <button className="button small" onClick={() => publish(run_id + '-' + item.revision)}>
          {item.record_id !== null ? '查看发布记录' : '去发布中心'}
        </button> : <button className="button small" onClick={() => review(run_id)}>
          {status === 'pending' ? '去审核' : status === 'outdated' ? '查看当前稿件' : '查看稿件'}
        </button>)}
      {openDay && <button className="icon" title="在内容日历查看" aria-label={'在内容日历查看 ' + topic}
        onClick={() => calendar(openDay.slice(0, 10))}><CalendarDays /></button>}
      {!readonly && <button className="icon" title="解除关联" aria-label={'解除关联 ' + topic}
        onClick={() => open({ unlink: item })}><Link2Off /></button>}
    </div>
  </article>
}
