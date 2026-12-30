import { LoaderCircle, Pause, Play, RefreshCw, Rss, Settings2, Trash2 } from 'lucide-react'
import { cadence } from './FeedForm'
import type { Feed } from './feedsApi'

type Props = {
  sources: Feed[]
  busy: boolean
  collecting?: number
  edit: (feed: Feed) => void
  toggle: (feed: Feed) => void
  collect: (feed: Feed) => void
  remove: (feed: Feed) => void
}

const when = (stamp: string) => stamp.slice(0, 16).replace('T', ' ')

export function FeedSources({ sources, busy, collecting, edit, toggle, collect, remove }: Props) {
  return <section className="panel intel-shelf" aria-label="订阅源">
    <div className="intel-row">
      <h2><Rss />订阅源 <small>{sources.length} / 20</small></h2>
      <small>北京时间</small>
    </div>
    <div className="intel-signals">
      {!sources.length && <div className="empty">
        <Rss /><strong>还没有订阅源</strong><p>用公开订阅地址跟踪行业动态或产品更新。</p>
      </div>}
      {sources.map(feed => {
        const fetching = feed.fetching || collecting === feed.id
        const disabled = busy || fetching
        const state = fetching ? '采集中' : feed.paused ? '已暂停' : feed.last_error ? '采集失败' :
          feed.last_success_at ? '采集成功' : '未采集'
        const controls = feed.paused ? '恢复订阅' : '暂停订阅'
        return <article key={feed.id} className="feed-source" aria-label={feed.name}>
          <div className="intel-row">
            <h3>{feed.name}</h3>
            <span className="pill" data-state={state}>{state}</span>
          </div>
          <small className="truncate" title={feed.url}>{feed.url}</small>
          <div className="intel-meta"><span className="pill">{feed.category}</span>
            <small>{cadence(feed.interval_hours)}</small>
          </div>
          {feed.last_error && <p className="error">{feed.last_checked_at && when(feed.last_checked_at) + ' · '}{feed.last_error}</p>}
          {feed.last_success_at && <small>上次成功 {when(feed.last_success_at)}</small>}
          {feed.last_checked_at && !feed.last_error && <small>新增 {feed.added} 条 · 跳过 {feed.skipped} 条</small>}
          {feed.next_at && !feed.paused && <small>下次计划 {when(feed.next_at)}</small>}
          <div className="intel-actions">
            <button className="button small" disabled={disabled || feed.paused} onClick={() => collect(feed)}>
              {fetching ? <LoaderCircle className="spin" /> : <RefreshCw />}立即采集
            </button>
            <button className="icon" disabled={disabled} aria-label={controls} title={controls}
              onClick={() => toggle(feed)}>{feed.paused ? <Play /> : <Pause />}</button>
            <button className="icon" disabled={disabled} aria-label="编辑订阅" title="编辑订阅"
              onClick={() => edit(feed)}><Settings2 /></button>
            <button className="icon feed-delete" disabled={disabled} aria-label="删除订阅" title="删除订阅"
              onClick={() => remove(feed)}><Trash2 /></button>
          </div>
        </article>
      })}
    </div>
    <small>仅在 MarketFlow 运行时定时采集，每次最多处理 50 条，自动去重。采集不会调用 AI。</small>
  </section>
}
