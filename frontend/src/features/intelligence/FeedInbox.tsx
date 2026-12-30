import { useRef, useState } from 'react'
import { CheckCircle2, ChevronLeft, ChevronRight, Inbox, Plus, RotateCcw, X } from 'lucide-react'
import { categories } from './api'
import { pageSize, type Category, type Entry, type Filter, type Inbox as Data } from './feedsApi'

const states = { pending: '待筛选', saved: '已入库', dismissed: '已忽略' } as const
type Move = (item: Entry, state: Entry['state'], category: Category) => void

type Props = {
  data: Data
  filter: Filter
  busy: boolean
  change: (filter: Filter) => void
  move: Move
}

export function FeedInbox({ data, busy, filter, change, move }: Props) {
  const section = useRef<HTMLElement>(null)
  const sources = new Map(data.feeds.map(f => [f.id, f]))
  const { offset, state } = filter
  function turn(by: number) {
    change({ ...filter, offset: offset + by * pageSize })
    section.current?.scrollIntoView({ block: 'start' })
  }

  return <section className="panel feed-inbox" ref={section} aria-label="采集收件箱">
    <div className="intel-row">
      <h2><Inbox />采集收件箱</h2>
      <select aria-label="筛选订阅源" value={filter.feed_id ?? ''} disabled={busy}
        onChange={e => change({ state, offset: 0, feed_id: Number(e.target.value) || undefined })}>
        <option value="">全部订阅源</option>
        {data.feeds.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
      </select>
    </div>
    <div className="segmented" role="group" aria-label="采集状态">
      {(Object.keys(states) as Entry['state'][]).map(key => <button key={key} disabled={busy}
        aria-label={states[key]} aria-pressed={state === key} onClick={() => change({ ...filter, state: key, offset: 0 })}>
        {states[key]} {data.counts[key]}
      </button>)}
    </div>
    {!data.items.length && <div className="empty">
      <Inbox /><strong>{state === 'pending' ? '暂无待筛选条目' : '暂无' + states[state] + '条目'}</strong>
      <p>{!data.feeds.length ? '添加 RSS 或 Atom 订阅源，再点「立即采集」获取最新内容。'
        : state === 'pending' ? '采集后在这里核对摘要与出处，选择有价值的线索加入情报库。'
          : state === 'saved' ? '入库后的条目可在市场情报中选用。' : '忽略的条目可随时恢复。'}</p>
    </div>}
    {data.items.map(item => <EntryRow key={item.id + '-' + item.state} item={item}
      source={sources.get(item.feed_id)?.name} busy={busy} move={move} />)}
    {data.total > pageSize && <div className="intel-row feed-pages">
      <button className="button small" disabled={busy || offset === 0} onClick={() => turn(-1)}>
        <ChevronLeft />上一页
      </button>
      <small>{offset + 1} – {offset + data.items.length} / {data.total}</small>
      <button className="button small" disabled={busy || offset + pageSize >= data.total} onClick={() => turn(1)}>
        下一页<ChevronRight />
      </button>
    </div>}
  </section>
}

function EntryRow({ item, source, busy, move }: {
  item: Entry; source?: string; busy: boolean; move: Move
}) {
  const [category, choose] = useState(item.category)
  return <article className="feed-entry">
    <div className="intel-meta">
      <span>{source}</span>
      {item.published_on && <small>{item.published_on} 发布</small>}
      <small>{item.collected_at.slice(5, 16).replace('T', ' ')} 采集</small>
    </div>
    <h3>{item.title}</h3>
    <details>
      <summary><span>{item.summary}</span>摘要与出处</summary>
      <p>{item.summary}</p>
      <small>{item.link || '订阅源未提供原文链接'}</small>
    </details>
    <div className="intel-actions">
      {item.state === 'pending' ? <>
        <select value={category} aria-label={'入库分类 ' + item.title} disabled={busy}
          onChange={e => choose(e.target.value as Category)}>
          {categories.map(c => <option key={c}>{c}</option>)}
        </select>
        <button className="intel-dismiss" disabled={busy} onClick={() => move(item, 'dismissed', item.category)}>
          <X />忽略
        </button>
        <button className="button small" disabled={busy} onClick={() => move(item, 'saved', category)}>
          <Plus />加入情报库
        </button>
      </> : <>
        <span className="pill">{item.category}</span>
        {item.state === 'saved'
          ? <span className="feed-saved"><CheckCircle2 />已入库 · 情报 #{item.signal_id}</span>
          : <button className="button small" disabled={busy} onClick={() => move(item, 'pending', item.category)}>
            <RotateCcw />恢复到待筛选
          </button>}
      </>}
    </div>
  </article>
}
