import { useCallback, useState } from 'react'
import {
  ArrowUpRight, CheckCircle2, ChevronRight, ClipboardCheck, FilePenLine, Files,
  Layers3, PenLine, Plus, RefreshCw, Search, UsersRound, Wallet,
} from 'lucide-react'
import { dateText } from '../../shared/api'
import { AsyncView } from '../../shared/AsyncView'
import { yuan } from '../writing/api'
import { channels, review, statusNames, type Board, type Card, type Status } from './api'

type Props = {
  product: number
  queue: boolean
  write: () => void
  open: (id: number) => void
}

const columns = [
  { key: 'draft', icon: FilePenLine, empty: '还没有草稿' },
  { key: 'pending', icon: ClipboardCheck, empty: '暂无待审核稿件' },
  { key: 'approved', icon: CheckCircle2, empty: '批准后的稿件会显示在这里' },
] as const

export function Workbench(props: Props) {
  const [reload, setReload] = useState(0)
  const load = useCallback((signal: AbortSignal) => review.board(props.product, signal), [props.product])
  const [term, search] = useState('')
  const [platform, filter] = useState('')
  const [status, select] = useState<Status | ''>('')
  return <div className="content desk">
    <div className="page-heading">
      <div>
        <h1>{props.queue ? '审核中心' : '内容工作台'}</h1>
        <p>{props.queue ? '优先显示待审核稿件，逐份核对正文和依据。' : '查看各平台的创作与审核进度'}</p>
      </div>
      <div className="desk-buttons">
        <button className="button" aria-label="刷新工作台" title="刷新工作台" onClick={() => setReload(n => n + 1)}><RefreshCw /></button>
        <button className="button primary" onClick={props.write}><Plus />新建文稿</button>
      </div>
    </div>
    <AsyncView key={reload} load={load}>{data => {
      const cards = data.cards.filter(c => (!platform || platform === c.channel)
        && [c.topic, c.title, c.audience, '#' + c.topic_id].some(s => s.toLowerCase().includes(term.trim().toLowerCase())))
      const visible = cards.filter(c => !status || c.status === status)
      return <>
        {!props.queue && <Metrics data={data} />}
        <div className="desk-filter">
          {props.queue ? <div className="segmented">
            <button aria-pressed={!status} onClick={() => select('')}>全部</button>
            {columns.map(({key}) => <button key={key} aria-pressed={status === key} onClick={() => select(key)}>
              {statusNames[key]} {cards.filter(c => c.status === key).length}
            </button>)}
          </div> : <h2>任务看板 <small>{new Set(cards.map(c => c.topic_id)).size} 个选题 · {cards.length} 份稿件</small></h2>}
          <div className="desk-buttons">
            <div className="search"><Search />
              <input type="search" aria-label="搜索稿件" placeholder="搜索选题、标题或读者" value={term} onChange={e => search(e.target.value)} />
            </div>
            <select aria-label="筛选平台" value={platform} onChange={e => filter(e.target.value)}>
              <option value="">全部平台</option>
              {channels.map(name => <option key={name}>{name}</option>)}
            </select>
          </div>
        </div>
        {props.queue ? <Queue cards={visible} open={props.open} /> :
          <div className="board">
            {columns.map(({ key, icon: Icon, empty }) => {
              const group = cards.filter(c => c.status === key)
              return <section className={'lane ' + key} aria-label={statusNames[key]} key={key}>
                <h3><Icon />{statusNames[key]} <span>{group.length}</span></h3>
                {group.map(c => <button className="panel ticket" key={c.id} onClick={() => props.open(c.id)}>
                  <div className="ticket-top">
                    <Channel name={c.channel} /><span>{c.kind}</span>{c.has_cover && <span className="pill">{c.image_count > 1 ? c.image_count + ' 张图' : '含配图'}</span>}<ArrowUpRight />
                  </div>
                  <strong>{c.title || c.topic}</strong>
                  <div className="ticket-sub"><span>选题 #{c.topic_id}</span><span><UsersRound />{c.audience}</span></div>
                  {c.reason && <div className="return-note">退回 · {c.reason}</div>}
                  {c.latest !== c.number && <div className="source-change">资料已更新至 v{c.latest}</div>}
                  <div className="ticket-bottom"><span>稿件 #{c.id} · v{c.revision}</span><time>{dateText(c.updated_at).slice(5)}</time></div>
                </button>)}
                {!group.length && <div className="lane-empty">
                  <Icon /><span>{term || platform ? '没有匹配的稿件' : empty}</span>
                  {key === 'draft' && !term && !platform && <button onClick={props.write}><PenLine />去写稿</button>}
                </div>}
              </section>
            })}
          </div>}
      </>
    }}</AsyncView>
  </div>
}

export function Channel({ name }: { name: string }) {
  return <span className="channel-label" data-name={name}>{name}</span>
}

function Metrics({ data }: { data: Board }) {
  const start = Date.parse(data.today)
  const days = Array.from({ length: 7 }, (_, i) => {
    const date = new Date(start - (6 - i) * 86400000).toISOString().slice(0, 10)
    return { date, n: data.cards.filter(c => c.created_at.startsWith(date)).length }
  })
  const peak = Math.max(1, ...days.map(d => d.n))
  const pending = data.cards.filter(c => c.status === 'pending').length
  const approved = data.cards.filter(c => c.status === 'approved').length
  const returned = data.cards.filter(c => c.reason).length
  return <section className="metrics" aria-label="当前项目概览">
    <div className="panel stat">
      <div><span className="stat-symbol"><Files /></span>近 7 天生成</div>
      <strong>{days.reduce((n, d) => n + d.n, 0)}</strong>
      <small>累计 {data.cards.length} 份</small>
      <div className="weekly" aria-label="最近七天每日生成数">{days.map(d =>
        <span key={d.date} title={d.date + ' · ' + d.n + ' 份'} style={{ height: (4 + d.n * 96 / peak) + '%' }} />)}
      </div>
    </div>
    <div className="panel stat">
      <div><span className="stat-symbol"><ClipboardCheck /></span>待审核</div><strong>{pending}</strong><small>另有 {returned} 份退回待改</small>
    </div>
    <div className="panel stat">
      <div><span className="stat-symbol"><CheckCircle2 /></span>已批准</div><strong>{approved}</strong><small>可导出到本机</small>
    </div>
    <div className="panel stat cost">
      <div><span className="stat-symbol"><Wallet /></span>本月 AI 费用估算</div><strong>{yuan(data.estimated_micro)}</strong>
      <small>另有 {yuan(data.held_micro)} 待核对预留</small>
    </div>
  </section>
}

function Queue({ cards, open }: { cards: Card[]; open: (id: number) => void }) {
  const order = { pending: 0, draft: 1, approved: 2 }
  return <section className="panel review-list" aria-label="审核列表">
    {!cards.length && <div className="empty"><Layers3 />暂无符合条件的稿件</div>}
    {[...cards].sort((a,b) => order[a.status] - order[b.status]).map(c =>
      <button className="queue-entry" key={c.id} onClick={() => open(c.id)}>
        <Channel name={c.channel} />
        <span className="queue-name"><strong>{c.title || c.topic}</strong><small>选题 #{c.topic_id} · {c.kind} · 稿件 v{c.revision}{c.image_count > 1 && ' · ' + c.image_count + ' 张图'}</small></span>
        <span className={'badge ' + c.status}>{c.reason ? '已退回' : statusNames[c.status]}</span>
        <small>{dateText(c.updated_at)}</small><ChevronRight />
      </button>)}
  </section>
}
