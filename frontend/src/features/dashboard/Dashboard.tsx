import { useCallback, useMemo, useState } from 'react'
import { Eye, Files, MessageCircle, RefreshCw, Wallet } from 'lucide-react'
import { AsyncView } from '../../shared/AsyncView'
import { count } from '../accounts/stats'
import { yuan } from '../writing/api'
import { Activity, CostsPanel } from './Activity'
import { loadDashboard, type DashboardData, type Interval, type Navigate } from './api'
import { AccountsPanel, PublicationsPanel } from './Performance'
import { statistics } from './statistics'
import { Trend, type Measure } from './Trend'
import '../../styles/dashboard.css'

export function Dashboard({ product, navigate }: { product: number; navigate: Navigate }) {
  const [days, setDays] = useState<Interval>(7)
  const [version, refresh] = useState(0)
  const [metric, choose] = useState<Measure>()
  const [individual, showAccounts] = useState(false)
  const load = useCallback((signal: AbortSignal) => loadDashboard(product, days, signal), [product, days])
  return <div className="content dashboard">
    <div className="page-heading">
      <div><h1>运营概览</h1><p>当前产品 · 本机记录 · 按北京时间统计</p></div>
      <div className="desk-buttons">
        <div className="segmented" role="group" aria-label="统计周期">
          {([7, 30] as const).map(n =>
            <button key={n} aria-pressed={days === n} onClick={() => setDays(n)}>近 {n} 天</button>)}
        </div>
        <button className="button" aria-label="刷新运营概览" title="刷新运营概览" onClick={() => refresh(v => v + 1)}>
          <RefreshCw />
        </button>
      </div>
    </div>
    <AsyncView key={[product, days, version].join('-')} load={load}>
      {data => <Report data={data} navigate={navigate}
        trendOptions={{ selectedMetric: metric, choose }} comparison={{ individual, showAccounts }} />}
    </AsyncView>
  </div>
}

type ReportProps = {
  data: DashboardData
  navigate: Navigate
  trendOptions: { selectedMetric?: Measure; choose: (key: Measure) => void }
  comparison: { individual: boolean; showAccounts: (value: boolean) => void }
}

function Report({ data, navigate, trendOptions, comparison }: ReportProps) {
  const stats = useMemo(() => statistics(data), [data])
  const { totals, accounts, platforms, drafts, trend } = stats
  const { operations, channels } = data
  const { costs } = operations
  const estimated = costs.reduce((n, c) => n + c.estimated_micro, 0)
  const held = costs.reduce((n, c) => n + c.held_micro, 0)
  const activeDays = trend.filter(point => point.drafts > 0).length
  const tiles = [
    { icon: Eye, label: '账号浏览量', value: totals.count ? count(totals.views) : '—',
      note: accounts.length ? `已录 ${totals.count} / ${accounts.length * trend.length} 份日报` : '暂无使用中的账号' },
    { icon: MessageCircle, label: '账号互动量', value: totals.count ? count(totals.interactions) : '—',
      note: totals.count ? '点赞、评论和分享' : '暂无账号日报' },
    { icon: Files, label: '新增稿件', value: count(drafts), note: activeDays ? `共 ${activeDays} 天有新稿` : '期内未生成新稿' },
    { icon: Wallet, label: 'AI 费用估算', value: costs.length ? yuan(estimated) : '—',
      note: costs.length ? '待核对预留 ' + yuan(held) : '暂无模型费用记录' },
  ]
  return <>
    <div className="dash-window"><time>{data.start} 至 {data.end}</time>
      <span role="status">更新于 {data.generated_at.slice(11, 19)}</span></div>
    <section className="metrics" aria-label="周期汇总">
      {tiles.map(({ icon: Icon, label, value, note }) =>
        <div className={'panel stat' + (Icon === Wallet ? ' cost' : '')} key={label}>
          <div><span className="stat-symbol"><Icon /></span>{label}</div>
          <strong>{value}</strong><small>{note}</small>
        </div>)}
    </section>
    <div className="dash-row">
      <Trend points={trend} accounts={accounts.length} navigate={navigate} {...trendOptions} />
      <Activity operations={operations} navigate={navigate} />
    </div>
    <AccountsPanel accounts={accounts} platforms={platforms} days={trend.length} navigate={navigate} {...comparison} />
    <PublicationsPanel records={channels.publications} navigate={navigate} />
    <CostsPanel operations={operations} navigate={navigate} />
  </>
}
