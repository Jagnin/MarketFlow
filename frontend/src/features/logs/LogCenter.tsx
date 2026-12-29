import { useEffect, useState } from 'react'
import { ChevronDown, Download, LoaderCircle, RefreshCw, ScrollText, Search, SearchX } from 'lucide-react'
import { levels, listLogs, sources, type Filters, type LogEvent, type LogPage } from './api'
import { EventDetails, EventRow, ReportDialog } from './LogDetails'
import '../../styles/logs.css'

const initial: Filters = { days: 7 }
type Query = { filters: Filters; cursor?: string }

function merge(previous: LogPage | undefined, next: LogPage): LogPage {
  if (!previous) return next
  const ids = new Set(previous.items.map(row => row.id))
  return { ...next, items: [...previous.items, ...next.items.filter(row => !ids.has(row.id))] }
}

export function LogCenter({ job }: { job?: string }) {
  const [query, run] = useState<Query>(() => ({ filters: job ? { days: 30, q: '#' + job } : initial }))
  const [search, setSearch] = useState(query.filters.q ?? '')
  const [data, update] = useState<LogPage>()
  const [busy, wait] = useState(true)
  const [error, fail] = useState('')
  const [item, inspect] = useState<LogEvent>()
  const [report, ask] = useState(false)
  const [notice, notify] = useState('')
  const { filters, cursor } = query
  const unapplied = search.trim() !== (filters.q ?? '')

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    listLogs(filters, signal, cursor).then(result => {
      if (!signal.aborted) update(prev => cursor ? merge(prev, result) : result)
    }).catch(err => {
      if (!signal.aborted) fail(err.message)
    }).finally(() => {
      if (!signal.aborted) wait(false)
    })
    return () => controller.abort()
  }, [query])

  function load(filters: Filters, cursor?: string) {
    if (job && filters.q !== '#' + job) history.replaceState(null, '', '#settings/logs')
    if (!cursor) update(undefined)
    notify('')
    fail('')
    wait(true)
    run({ filters, cursor })
  }

  function apply(patch: Partial<Filters> = {}) {
    load({ ...filters, ...patch, q: search.trim() || undefined })
  }

  function reset() {
    setSearch('')
    load(initial)
  }

  return <section className="log-center panel" aria-label="工作区运行日志">
    <div className="log-tools">
      <div className="log-heading">
        <div>
          <h2><ScrollText />运行日志</h2>
          <p className="muted">所有产品共用 · 本机保留近 30 天的最新 1,000 条事件</p>
        </div>
        <div className="log-actions">
          <button className="button" disabled={busy} onClick={() => apply()}>
            <RefreshCw className={busy && !cursor ? 'spin' : ''} />刷新日志
          </button>
          <button className="button primary" disabled={!data || busy || unapplied} onClick={() => ask(true)}>
            <Download />导出诊断报告
          </button>
        </div>
      </div>
      <form className="log-filter" role="search" onSubmit={event => { event.preventDefault(); apply() }}>
        <select aria-label="时间范围" value={filters.days}
          onChange={event => apply({ days: Number(event.target.value) as Filters['days'] })}>
          <option value={1}>近 1 天</option><option value={7}>近 7 天</option><option value={30}>近 30 天</option>
        </select>
        <select aria-label="日志级别" value={filters.level ?? ''}
          onChange={event => apply({ level: (event.target.value || undefined) as Filters['level'] })}>
          <option value="">全部级别</option>
          {Object.entries(levels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <select aria-label="日志来源" value={filters.source ?? ''}
          onChange={event => apply({ source: (event.target.value || undefined) as Filters['source'] })}>
          <option value="">全部来源</option>
          {Object.entries(sources).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <div className="log-search">
          <Search />
          <input type="search" aria-label="搜索日志" value={search} maxLength={80} autoComplete="off" spellCheck={false}
            placeholder="追踪号、事件代码、#任务编号或关键词" onChange={event => setSearch(event.target.value)} />
        </div>
        <button type="submit" className="button">查询</button>
        <button type="button" className="log-reset" onClick={reset}>重置筛选</button>
      </form>
      {unapplied && <small>按回车或点击「查询」应用搜索条件后即可导出。</small>}
      {notice && <p className="log-notice" role="status">{notice}</p>}
      {data?.storage === 'memory' && <p className="log-warning" role="status">日志暂存在内存，重启后可能丢失。请检查本机磁盘空间和工作区权限。</p>}
      {data && <div className="log-counts" role="status">
        <strong>共 {data.total} 条</strong>
        <span data-level="error">错误 {data.counts.error}</span>
        <span data-level="warning">警告 {data.counts.warning}</span>
        <span data-level="info">信息 {data.counts.info}</span>
        <small>最新在前 · 本机时间</small>
      </div>}
    </div>
    {busy && !data && <div role="status" className="log-blank"><LoaderCircle className="spin" />正在读取日志…</div>}
    {data && !data.items.length && <div className="log-blank">
      <SearchX /><strong>没有符合条件的日志</strong><span>可以扩大时间范围或重置筛选。</span>
    </div>}
    {data && !!data.items.length && <ul aria-label="日志记录" className="event-list">
      {data.items.map(row => <EventRow key={row.id} item={row} open={() => inspect(row)} />)}
    </ul>}
    {error && <div role="alert" className="log-failure"><p className="error">{error}</p>
      <button className="button small" onClick={() => load(filters)}>{cursor ? '重新读取' : '重试'}</button>
    </div>}
    {data?.next_cursor && !error && <div className="log-more">
      <small>已显示 {data.items.length} 条</small>
      <button className="button small" disabled={busy || unapplied} onClick={() => load(filters, data.next_cursor!)}>
        {busy ? <LoaderCircle className="spin" /> : <ChevronDown />}加载更多
      </button>
    </div>}
    {item && <EventDetails item={item} close={() => inspect(undefined)} />}
    {report && data && <ReportDialog filters={filters} total={data.total} close={() => ask(false)}
      sent={() => { ask(false); notify('已请求下载诊断报告，请在浏览器下载记录中查看。') }} />}
  </section>
}
