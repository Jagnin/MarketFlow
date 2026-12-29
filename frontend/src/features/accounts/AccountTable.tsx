import { useState } from 'react'
import { ChevronDown, PenLine, Settings2 } from 'lucide-react'
import type { Account } from './api'
import { count, type Row } from './stats'

type Actions = {
  edit: (account: Account) => void
  record: (account: Account, day?: string) => void
}

export function AccountTable({ rows, days, ...actions }: Actions & { rows: Row[]; days: string[] }) {
  return <section className="panel account-table" aria-label="账号数据对比">
    <div className="account-grid account-head" aria-hidden="true">
      <span>账号与平台</span><span>最新粉丝数</span><span>期间浏览量</span>
      <span>期间互动量</span><span>已录天数</span><span>操作</span>
    </div>
    {rows.map(row => <AccountRow key={row.account.id} row={row} days={days} {...actions} />)}
    <p className="account-footnote">“—” 表示没有记录，0 表示已录入零值。粉丝数取最近一次记录，浏览与互动只累计所选时段内有数据的日期。</p>
  </section>
}

function AccountRow({ row, days, edit, record }: Actions & { row: Row; days: string[] }) {
  const [open, setOpen] = useState(false)
  const { account, totals, dates } = row
  const latest = account.entries[0]

  return <section className="account-row" aria-label={account.name + ' · ' + account.channel}>
    <div className="account-grid">
      <div className="account-name">
        <strong>{account.name}</strong>
        <span className="channel-label" data-name={account.channel}>{account.channel}</span>
      </div>
      <div className="account-value">
        <small>最新粉丝数</small>
        <strong>{count(latest?.followers)}</strong>
        <time>{latest?.day ?? '尚未记录'}</time>
      </div>
      <div className="account-value">
        <small>期间浏览量</small>
        <strong>{count(totals.count ? totals.views : undefined)}</strong>
      </div>
      <div className="account-value">
        <small>期间互动量</small>
        <strong>{count(totals.count ? totals.interactions : undefined)}</strong>
      </div>
      <div className="account-coverage">
        <span><small>已录天数</small> {totals.count} / {days.length}</span>
        <div aria-hidden="true">
          {days.map(date => <i key={date} data-filled={dates.has(date)}
            title={date + (dates.has(date) ? ' 已记录' : ' 未记录')} />)}
        </div>
      </div>
      <div className="account-actions">
        {!account.archived && <button className="button small" onClick={() => record(account)}>录入</button>}
        <button className="account-history-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
          明细<ChevronDown />
        </button>
        <button className="icon" aria-label="账号设置" title="账号设置" onClick={() => edit(account)}><Settings2 /></button>
      </div>
    </div>
    {open && <History account={account} record={record} />}
  </section>
}

function History({ account, record }: { account: Account; record: Actions['record'] }) {
  const [limit, setLimit] = useState(10)
  const entries = account.entries
  return <div className="account-history">
    {!entries.length ? <p className="muted">还没有每日记录。</p> : <>
      <h3>全部记录 <small>共 {entries.length} 天，按日期从新到旧</small></h3>
      <div className="account-day account-head" aria-hidden="true">
        <span>记录日期</span>
        <span>粉丝总数</span><span>浏览量</span><span>点赞</span><span>评论</span><span>分享</span>
      </div>
      {entries.slice(0, limit).map(entry => <div key={entry.day} className="account-day">
        <time>{entry.day}</time>
        <span><small>粉丝总数</small>{count(entry.followers)}</span>
        <span><small>浏览量</small>{count(entry.views)}</span>
        <span><small>点赞</small>{count(entry.likes)}</span>
        <span><small>评论</small>{count(entry.comments)}</span>
        <span><small>分享</small>{count(entry.shares)}</span>
        {!account.archived && <button className="account-correct" onClick={() => record(account, entry.day)}>
          <PenLine />更正
        </button>}
      </div>)}
      {limit < entries.length && <button className="button small" onClick={() => setLimit(limit + 10)}>
        查看更多日期
      </button>}
    </>}
  </div>
}
