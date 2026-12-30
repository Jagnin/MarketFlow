import { useState } from 'react'
import { Archive, ArchiveRestore, Inbox, Search } from 'lucide-react'
import { categories, type Signal } from './api'

type Props = {
  today: string
  items: Signal[]
  selected: number[]
  busy: boolean
  choose: (id: number) => void
  archive: (item: Signal) => void
  create: () => void
}

const daysBefore = (today: string, n: number) =>
  new Date(Date.parse(today) - n * 86400000).toISOString().slice(0, 10)

export function SignalShelf({ items, today, selected, busy, choose, archive, create }: Props) {
  const [query, search] = useState('')
  const [category, filter] = useState('')
  const [archived, toggle] = useState(false)
  const [recentOnly, recent] = useState(false)
  const active = items.filter(item => !item.archived)
  const start = daysBefore(today, 6)
  const previousStart = daysBefore(today, 13)
  const week = active.filter(s => s.observed_on >= start && s.observed_on <= today)
  const prior = active.filter(s => s.observed_on >= previousStart && s.observed_on < start).length
  const keyword = query.trim().toLowerCase()
  const visible = items.filter(item => item.archived === archived && (!category || category === item.category)
    && (archived || !recentOnly || item.observed_on >= start && item.observed_on <= today)
    && [item.title, item.summary, item.source].some(s => s.toLowerCase().includes(keyword)))

  return <section className="intel-shelf panel" aria-label="情报库">
    <div className="intel-row">
      <h2><Inbox />情报库 <small>{archived ? items.length - active.length : active.length} 条</small></h2>
      <button className="button small" aria-pressed={archived} onClick={() => {
        toggle(!archived); search(''); filter(''); recent(false)
      }}>
        {archived ? '返回情报库' : <><Archive />已归档</>}
      </button>
    </div>
    <div className="intel-search">
      <label className="search"><Search /><input type="search" aria-label="搜索情报" placeholder="搜索标题、来源或摘要"
        value={query} onChange={e => search(e.target.value)} /></label>
      <select aria-label="筛选分类" value={category} onChange={e => filter(e.target.value)}>
        <option value="">全部分类</option>
        {categories.map(c => <option key={c}>{c}</option>)}
      </select>
    </div>
    <div className="intel-signals">
      {!visible.length && <div className="empty">
        {keyword || category || recentOnly ? <><p>没有符合条件的情报</p>
          <button className="button small" onClick={() => { search(''); filter(''); recent(false) }}>清除筛选</button></>
          : archived ? <p>没有已归档的情报</p>
          : <><Inbox /><strong>从一条市场观察开始</strong><p>手动记录行业动态、用户需求，或从当前项目的 Markdown 资料中摘录。</p>
            <button className="button small" disabled={busy} onClick={create}>录入第一条情报</button></>}
      </div>}
      {visible.map(item => {
        const checked = selected.includes(item.id)
        return <article className="intel-signal" key={item.id} data-selected={checked}>
          <div className="intel-row">
            <span className={'pill source-' + categories.indexOf(item.category)}>{item.category}</span>
            <time dateTime={item.observed_on}>{item.observed_on}</time>
            <button className="icon" title={archived ? '恢复到情报库' : '归档'}
              aria-label={(archived ? '恢复情报 ' : '归档情报 ') + item.title}
              disabled={busy} onClick={() => archive(item)}>
              {archived ? <ArchiveRestore /> : <Archive />}
            </button>
          </div>
          <label>
            {!archived && <input type="checkbox" checked={checked} disabled={busy || (!checked && selected.length >= 5)}
              onChange={() => choose(item.id)} />}
            <strong>{item.title}</strong>
          </label>
          <details>
            <summary><span>{item.summary}</span><small>来源 · {item.source}</small></summary>
            <p>{item.summary}</p>
          </details>
        </article>
      })}
    </div>
    {!archived && active.length > 0 && <div className="intel-week" role="group" aria-label="本项目近七天情报">
      <div className="intel-row">
        <strong>近 7 天 · {week.length} 条</strong>
        <small>前 7 天 {prior} 条</small>
        <button aria-pressed={recentOnly} onClick={() => recent(!recentOnly)}>
          {recentOnly ? '查看全部日期' : '只看近 7 天'}
        </button>
      </div>
      {week.length > 0 && <div className="intel-split">{categories.map(c => {
        const count = week.filter(s => s.category === c).length
        return <button key={c} aria-pressed={recentOnly && c === category} disabled={!count}
          onClick={() => { recent(true); filter(c); search('') }}>
          <span>{c}</span><meter min={0} max={week.length} value={count} aria-label={c} /><b>{count}</b>
        </button>
      })}</div>}
      <small>按本项目未归档的观察日期统计，仅反映已录入的线索。</small>
    </div>}
  </section>
}
