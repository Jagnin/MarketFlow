import { useState } from 'react'
import { ChartNoAxesCombined } from 'lucide-react'
import { count } from '../accounts/stats'
import type { DailyPoint } from './statistics'
import type { Navigate } from './api'

const measures = { views: '浏览量', interactions: '互动量', drafts: '新增稿件' }
export type Measure = keyof typeof measures

export function Trend({ points, accounts, navigate, selectedMetric, choose }: {
  points: DailyPoint[]; accounts: number; navigate: Navigate
  selectedMetric?: Measure; choose: (metric: Measure) => void
}) {
  const metric = selectedMetric ?? (points.some(d => d.count) ? 'views' : 'drafts')
  const [selected, select] = useState(points.length - 1)
  const values = points.map(d => metric === 'drafts' || d.count ? BigInt(d[metric]) : undefined)
  const max = values.reduce<bigint>((peak, n) => n !== undefined && n > peak ? n : peak, 0n)
  const empty = metric === 'drafts' ? max === 0n : !values.some(n => n !== undefined)
  const dayLabel = (day: string) => day.slice(5).replace('-', '/')
  const unit = metric === 'drafts' ? '份' : '次'
  const item = points[selected]
  return <section className="panel dash-trend" aria-label="每日趋势">
    <div className="dash-heading">
      <h2>每日趋势</h2>
      <div className="segmented">
        {(Object.keys(measures) as Measure[]).map(key =>
          <button key={key} aria-pressed={metric === key} onClick={() => choose(key)}>{measures[key]}</button>)}
      </div>
    </div>
    {empty ? <div className="dash-empty"><ChartNoAxesCombined />
      <p>{metric === 'drafts' ? '这段时间还没有新增稿件' : '这段时间还没有账号日报'}</p>
      <button className="button small" onClick={() => navigate(metric === 'drafts' ? 'board' : 'accounts')}>
        {metric === 'drafts' ? '打开工作台' : '去录入日报'}
      </button>
    </div> : <>
      <div className="dash-readout" aria-live="polite">
        <span>{dayLabel(item.day)} · {measures[metric]}</span>
        <strong>{values[selected] === undefined ? '未录入' : count(values[selected]) + ' ' + unit}</strong>
        {metric !== 'drafts' && <span>{item.count} / {accounts} 个账号已记录</span>}
        <span>峰值 {count(max)}</span>
      </div>
      <div className="dash-plot" role="group" aria-label={measures[metric] + '逐日数据'}>
        {points.map((point, i) => {
          const n = values[i]
          const label = n === undefined ? '未录入' : count(n) + ' ' + unit
          const height = n && max ? Number(n * 10000n / max) / 100 : 0
          const tick = points.length === 7 || i % 5 === 0 || i === points.length - 1
          return <button key={point.day} type="button" aria-pressed={selected === i}
            aria-label={point.day + ' ' + measures[metric] + ' ' + label} title={point.day + ' · ' + label}
            onMouseEnter={() => select(i)} onClick={() => select(i)} onFocus={() => select(i)}>
            <span className={n === undefined ? 'unreported' : n === 0n ? 'reported-zero' : 'reported'}
              style={{ height: height + '%' }} />
            {tick && <small>{dayLabel(point.day)}</small>}
          </button>
        })}
      </div>
      <p className="dash-note">{metric === 'drafts' ? '按首次生成日期计数，同一稿件改版不重复统计。'
        : '数据来自使用中账号的日报。短横线表示未录入，圆点表示已录入 0。'}</p>
    </>}
  </section>
}
