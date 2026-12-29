import { useCallback, useState } from 'react'
import { ChartNoAxesCombined, Eye, MessageCircle, Plus, RefreshCw, UsersRound, X } from 'lucide-react'
import { AsyncView } from '../../shared/AsyncView'
import { AccountForm, EntryForm } from './AccountForms'
import { AccountTable } from './AccountTable'
import { accountsApi, platforms, type Account, type Overview, type Platform } from './api'
import { count, period, sum, summarize, type Row } from './stats'

type Modal = { type: 'account'; account?: Account; initial?: Platform }
  | { type: 'entry'; account: Account; day: string }

export function Accounts({ product }: { product: number }) {
  const [reload, refresh] = useState(0)
  const load = useCallback((signal: AbortSignal) => accountsApi.load(product, signal), [product])
  return <div className="content accounts">
    <AsyncView key={reload} load={load}>{overview =>
      <Manager product={product} initial={overview} refresh={() => refresh(n => n + 1)} />
    }</AsyncView>
  </div>
}

function Manager({ product, initial, refresh }: { product: number; initial: Overview; refresh: () => void }) {
  const [{ today, accounts }, update] = useState(initial)
  const [length, duration] = useState(7)
  const [channel, filter] = useState<Platform | ''>('')
  const [archived, showArchived] = useState(false)
  const [modal, open] = useState<Modal>()
  const [message, notify] = useState('')
  const days = period(today, length)
  const active = accounts.filter(a => !a.archived)
  const rows = accounts.filter(a => a.archived === archived && (!channel || a.channel === channel))
    .map(a => summarize(a, days))

  function done(data: Overview, notice: string) {
    update(data)
    if (modal?.type === 'account') {
      if (!modal.account) {
        showArchived(false)
        filter('')
      } else if (modal.account.archived && !data.accounts.find(a => a.id === modal.account?.id)?.archived) {
        showArchived(false)
      }
    }
    open(undefined)
    notify(notice)
  }

  const close = () => open(undefined)
  const add = (initial?: Platform) => open({ type: 'account', initial })
  return <>
    <div className="page-heading">
      <div>
        <h1>账号中心</h1>
        <p>当前产品 · 本机手动记录 · 按北京时间统计</p>
      </div>
      <div className="desk-buttons">
        <button className="button" aria-label="刷新账号数据" title="刷新账号数据" onClick={refresh}><RefreshCw /></button>
        <button className="button primary" onClick={() => add(channel || undefined)}><Plus />添加账号</button>
      </div>
    </div>
    {message && <div className="success" role="status">{message}
      <button className="icon" aria-label="关闭提示" onClick={() => notify('')}><X /></button>
    </div>}
    {!accounts.length ? <section className="panel account-setup">
      <div className="account-emblem"><ChartNoAxesCombined /></div>
      <h2>选择平台，添加第一个账号</h2>
      <p className="muted">用虚构名称试填每日数据，比较各账号近 7 天或 30 天的表现。<br />
        不需要密码或平台授权，数据只保存在本机。</p>
      <div className="platform-choices">
        {platforms.map(p => <button key={p} onClick={() => add(p)} aria-label={'添加' + p + '账号'}>
          <span className="channel-label" data-name={p}>{p}</span><Plus />
        </button>)}
      </div>
    </section> : <>
      <div className="desk-filter">
        <div className="segmented">
          <button aria-pressed={!archived} onClick={() => showArchived(false)}>使用中 {active.length}</button>
          <button aria-pressed={archived} onClick={() => showArchived(true)}>已归档 {accounts.length - active.length}</button>
        </div>
        <div className="desk-buttons">
          <select aria-label="按平台筛选账号" value={channel} onChange={e => filter(e.target.value as Platform | '')}>
            <option value="">全部平台</option>
            {platforms.map(p => <option key={p}>{p}</option>)}
          </select>
          <div className="segmented">{[7, 30].map(n =>
            <button aria-pressed={length === n} key={n} onClick={() => duration(n)}>近 {n} 天</button>)}</div>
        </div>
      </div>
      {!rows.length ? <section className="empty panel">
        <UsersRound /><h2>{archived ? '暂无符合条件的归档账号' : '没有符合条件的使用中账号'}</h2>
        {channel && <button className="button" onClick={() => filter('')}>查看全部平台</button>}
      </section> : <>
        <Summary rows={rows} days={days} />
        <div className="account-caption"><h2>账号对比</h2><small>{days[0]} 至 {today}</small></div>
        <AccountTable rows={rows} days={days}
          edit={account => open({ type: 'account', account })}
          record={(account, day) => open({ type: 'entry', account, day: day ?? today })} />
      </>}
    </>}
    {modal?.type === 'account' && <AccountForm product={product} account={modal.account} initial={modal.initial} close={close} done={done} />}
    {modal?.type === 'entry' && <EntryForm product={product} account={modal.account} initialDay={modal.day} today={today} close={close} done={done} />}
  </>
}

function Summary({ rows, days }: { rows: Row[]; days: string[] }) {
  const totals = sum(rows.map(r => r.totals))
  const recorded = rows.filter(r => r.totals.count).length
  return <section className="metrics account-metrics" aria-label="所选账号汇总">
    <div className="stat panel">
      <div><UsersRound />所选账号</div><strong>{rows.length}</strong>
      <small>{new Set(rows.map(r => r.account.channel)).size} 个平台 · {recorded} 个账号有记录</small>
    </div>
    <div className="stat panel">
      <div><Eye />期间浏览量</div><strong>{count(totals.count ? totals.views : undefined)}</strong>
      <small>已录 {totals.count} / {days.length * rows.length} 条每日数据</small>
    </div>
    <div className="stat panel">
      <div><MessageCircle />期间互动量</div><strong>{count(totals.count ? totals.interactions : undefined)}</strong>
      <small>点赞、评论与分享合计</small>
    </div>
  </section>
}
