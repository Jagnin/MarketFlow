import { useState } from 'react'
import { CalendarPlus, CalendarDays, Lightbulb, PenLine, RotateCcw, Star, X } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { dateText } from '../../shared/api'
import type { Seed } from '../writing/Writer'
import type { Desk, Idea } from './api'

const states = { candidate: '候选', saved: '已收藏', dismissed: '已忽略' } as const

type Props = {
  data: Desk
  tab: Idea['state']
  show: (tab: Idea['state']) => void
  busy: boolean
  write: (seed: Seed) => void
  calendar: (at?: string) => void
  move: (idea: Idea, state: Idea['state']) => void
  schedule: (idea: Idea) => void
}

export function IdeaList({ data, tab, show, busy, write, calendar, move, schedule }: Props) {
  const sources = new Map(data.signals.map(item => [item.id, item]))
  const items = data.ideas.filter(item => item.state === tab)
  const [limit, more] = useState(12)
  function start(item: Idea) {
    const { topic, audience, channel, kind, plan_id, plan_version, planned_at } = item
    const origin = plan_id && plan_version && planned_at
      ? { id: plan_id, version: plan_version, planned_at } : undefined
    write({ topic, audience, channel, kind, origin })
  }

  return <section className="intel-ideas panel" aria-label="选题库">
    <div className="intel-row">
      <h2><Lightbulb />选题库</h2>
      <div className="segmented" role="group" aria-label="选题状态">
        {(Object.keys(states) as Idea['state'][]).map(state => <button key={state} disabled={busy}
          aria-label={states[state]} aria-pressed={tab === state} onClick={() => { show(state); more(12) }}>
          {states[state]} {data.ideas.filter(i => i.state === state).length}
        </button>)}
      </div>
    </div>
    {!items.length && <div className="empty"><Lightbulb />
      <p>{tab === 'candidate' ? '选择情报并生成选题，逐条核对切入角度和参考来源。'
        : tab === 'saved' ? '收藏或排期后的选题会保存在这里。' : '忽略的选题可以随时恢复。'}</p>
    </div>}
    {items.slice(0, limit).map(item => <article className="intel-idea" key={item.id}>
      <div className="intel-meta">
        <span className="pill">{item.channel} · {item.kind}</span><small>{item.audience}</small>
        <small>{item.model === 'mock' ? '本地模板' : item.model} · {dateText(item.created_at)}</small>
      </div>
      <h3>{item.topic}</h3>
      <p>{item.angle}</p>
      <p className="intel-reason"><strong>选题理由</strong>{item.reason}</p>
      <details>
        <summary>参考情报 · {item.signal_ids.length} 条</summary>
        {item.signal_ids.map(id => {
          const source = sources.get(id)
          return source && <div className="intel-citation" key={id}>
            <strong>{source.title}{source.archived && '（已归档）'}</strong>
            <p>{source.summary}</p>
            <small>{source.observed_on} · {source.source}</small>
          </div>
        })}
      </details>
      <div className="intel-actions">
        {tab === 'dismissed' ? <button className="button small" disabled={busy}
          onClick={() => move(item, 'candidate')}><RotateCcw />恢复候选</button> :
          <>
            {item.planned_at ? <button className="button small" disabled={busy} title="在内容日历中查看（北京时间）"
              onClick={() => calendar(item.planned_at!)}><CalendarDays />{item.planned_at.replace('T', ' ')}</button> :
              <>
                <button className="intel-star" disabled={busy} aria-pressed={tab === 'saved'}
                  onClick={() => move(item, tab === 'saved' ? 'candidate' : 'saved')}>
                  <Star />{tab === 'saved' ? '取消收藏' : '收藏'}
                </button>
                <button className="intel-dismiss" disabled={busy} onClick={() => move(item, 'dismissed')}><X />忽略</button>
                <button className="button small" disabled={busy} onClick={() => schedule(item)}><CalendarPlus />加入日历</button>
              </>}
            <button className="button small" disabled={busy} onClick={() => start(item)}><PenLine />去写稿</button>
          </>}
      </div>
    </article>)}
    {items.length > limit && <button className="button small" onClick={() => more(limit + 12)}>
      查看更多选题（剩余 {items.length - limit} 条）
    </button>}
  </section>
}

export function ScheduleDialog({ item, now, busy, error, close, save }: {
  item: Idea; now: string; busy: boolean; error: string; close: () => void; save: (at: string) => void
}) {
  // The server supplies Beijing calendar dates. Do not convert to the browser's timezone.
  const tomorrow = new Date(Date.parse(now.slice(0, 10)) + 86400000).toISOString().slice(0, 10)
  const initial = tomorrow + 'T10:00'
  const [at, setAt] = useState(initial)
  function dismiss() {
    if (!busy && (at === initial || window.confirm('放弃本次排期修改？'))) close()
  }
  return <Dialog title="加入内容日历" close={dismiss} busy={busy}>
    <form className="intel-form" onSubmit={e => { e.preventDefault(); if (!busy && at) save(at) }}>
      <div><strong>{item.topic}</strong><p className="muted">{item.channel} · {item.kind} · {item.audience}</p></div>
      <label>计划时间（北京时间）
        <input data-focus required type="datetime-local" value={at} disabled={busy}
          min="2000-01-01T00:00" max="2099-12-31T23:59" onChange={e => setAt(e.target.value)} />
      </label>
      {at && at < now.slice(0, 16) && <p className="intel-past">计划时间已过，请核对。</p>}
      <p className="muted">将收藏此选题并创建本机排期，不会自动写稿或发布。后续可在内容日历调整时间。</p>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="form-actions">
        <button type="button" className="button" onClick={dismiss} disabled={busy}>取消</button>
        <button className="button primary" disabled={busy || !at}>{busy ? '正在保存…' : '确认加入日历'}</button>
      </div>
    </form>
  </Dialog>
}
