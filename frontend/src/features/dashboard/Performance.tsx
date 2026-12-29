import { ArrowUpRight, Send, UsersRound } from 'lucide-react'
import { count } from '../accounts/stats'
import { Channel } from '../review/Workbench'
import type { Navigate, Publication } from './api'
import type { AccountSummary } from './statistics'

type Comparison = {
  accounts: AccountSummary[]
  platforms: AccountSummary[]
  days: number
  navigate: Navigate
  individual: boolean
  showAccounts: (enabled: boolean) => void
}

export function AccountsPanel({ platforms, accounts, days, navigate, individual, showAccounts }: Comparison) {
  const rows = individual ? accounts : platforms
  return <section className="panel dash-results" aria-label="账号表现">
    <div className="dash-heading">
      <h2>账号表现</h2>
      <div className="segmented">
        <button aria-pressed={!individual} onClick={() => showAccounts(false)}>按平台</button>
        <button aria-pressed={individual} onClick={() => showAccounts(true)}>按账号</button>
      </div>
      <button className="dash-link" aria-label="前往账号中心" onClick={() => navigate('accounts')}>账号中心<ArrowUpRight /></button>
    </div>
    {rows.length ? <>
      <div className="dash-scroll" tabIndex={0} role="region" aria-label="账号对比表">
        <table>
          <thead><tr>
            <th>{individual ? '平台与账号' : '平台'}</th>
            {!individual && <th>已填账号 / 使用中</th>}
            <th>日报 / 最多可填</th><th>期内最新粉丝</th><th>浏览量</th><th>互动量</th>
          </tr></thead>
          <tbody>{rows.map(row => <tr key={row.id}>
            <th scope="row"><span className="dash-account"><Channel name={row.channel} />{row.name}</span></th>
            {!individual && <td>{row.reporting} / {row.accounts}</td>}
            <td>{row.totals.count} / {row.accounts * days}</td>
            <td>{count(row.reporting ? row.followers : undefined)}</td>
            <td>{count(row.reporting ? row.totals.views : undefined)}</td>
            <td>{count(row.reporting ? row.totals.interactions : undefined)}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <p className="dash-note">仅统计使用中账号。粉丝取各账号期内最后一次记录，互动为点赞、评论和分享之和。未录入的数据用「—」表示。</p>
    </> : <div className="dash-empty"><UsersRound /><p>暂无使用中的账号，可在账号中心添加。</p></div>}
  </section>
}

function display(value: string | null) {
  return value === null ? '—' : count(BigInt(value))
}

export function PublicationsPanel({ records, navigate }: { records: Publication[]; navigate: Navigate }) {
  return <section className="panel dash-results" aria-label="发布效果">
    <div className="dash-heading">
      <h2>发布效果</h2>
      <button className="dash-link" aria-label="前往发布中心" onClick={() => navigate('publish')}>发布中心<ArrowUpRight /></button>
    </div>
    {records.length ? <>
      <div className="dash-scroll" tabIndex={0} role="region" aria-label="单篇回填汇总">
        <table>
          <thead><tr>
            <th>平台</th><th>登记方式</th><th>已回填 / 篇数</th><th>已填浏览量</th>
            <th>浏览</th><th>点赞</th><th>评论</th><th>收藏</th>
          </tr></thead>
          <tbody>{records.map(r => <tr key={r.channel + r.kind}>
            <th scope="row"><Channel name={r.channel} /></th>
            <td><span className={'dash-mode ' + r.kind}>{r.kind === 'manual' ? '人工登记' : '模拟发布'}</span></td>
            <td>{r.measured} / {r.posts}</td><td>{r.view_posts} 篇</td>
            <td>{display(r.views)}</td><td>{display(r.likes)}</td>
            <td>{display(r.comments)}</td><td>{display(r.saves)}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <p className="dash-note">按登记日期筛选，包含旧版本和归档账号，排除已撤销记录。各项只合计已回填的单篇累计值，不计入账号日报。人工登记未经平台核验。</p>
    </> : <div className="dash-empty"><Send /><p>这段时间暂无人工登记或模拟发布记录</p></div>}
  </section>
}
