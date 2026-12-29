import { Image, Wallet } from 'lucide-react'
import { yuan } from '../writing/api'
import type { Overview, Preferences } from './api'
import { PlanningChoice, ProviderOptions } from './ProviderOptions'

export type Draft = Pick<Preferences, 'generator' | 'planning_generator' | 'local_art'> & { daily: string; monthly: string }
type Props = { saved: Overview; draft: Draft; change: (patch: Partial<Draft>) => void; busy: boolean }

export function fromSaved({ generator, planning_generator, local_art, daily_limit, monthly_limit }: Preferences): Draft {
  return { generator, planning_generator, local_art, daily: (daily_limit / 1e6).toFixed(2), monthly: (monthly_limit / 1e6).toFixed(2) }
}

// Parse decimal digits as cents, without rounding user input through a floating point amount.
function micro(value: string) {
  if (!/^\d{1,6}(?:\.\d{1,2})?$/.test(value)) return null
  const [whole, cents = ''] = value.split('.')
  return Number(whole) * 1e6 + Number(cents.padEnd(2, '0')) * 1e4
}

export function convert(draft: Draft, limits: Preferences): Preferences | null {
  const daily = micro(draft.daily)
  const monthly = micro(draft.monthly)
  if (daily === null || monthly === null || daily > limits.daily_limit || monthly > limits.monthly_limit) return null
  return {
    generator: draft.generator, planning_generator: draft.planning_generator,
    local_art: draft.local_art, daily_limit: daily, monthly_limit: monthly,
  }
}

export function PreferencesForm(props: Props) {
  const { saved, draft, busy, change } = props
  const { defaults, installed, budget } = saved
  const paused = micro(draft.daily) === 0 || micro(draft.monthly) === 0
  return <div className="settings-grid">
    <ProviderOptions {...props} />
    <section className="panel settings-block">
      <PlanningChoice {...props} />
      <div className="settings-row">
        <h2><Wallet />费用与预算</h2><small>北京时间 · 人民币</small>
      </div>
      <p className="muted">所有项目和供应商的付费写稿与策划共用预算。</p>
      <Usage label="今日估算" used={budget.today} limit={budget.daily_limit} />
      <Usage label="本月估算" used={budget.month} limit={budget.monthly_limit} />
      {budget.held > 0 && <small className="settings-warn">本月含待核对预留 {yuan(budget.held)}，实际费用以官方账单为准。</small>}
      <div className="settings-limits">
        <Limit label="每日上限" value={draft.daily} ceiling={defaults.daily_limit}
          disabled={busy} onChange={daily => change({ daily })} />
        <Limit label="每月上限" value={draft.monthly} ceiling={defaults.monthly_limit}
          disabled={busy} onChange={monthly => change({ monthly })} />
      </div>
      <small className={paused ? 'settings-warn' : ''}>
        {paused ? '上限为 0 时，系统会阻止新的付费生成。' : '上限不得超过本机配置。任一项设为 0 可暂停新的付费生成。'}
      </small>
      <div className="settings-art">
        <div className="settings-row">
          <h2><Image />本机绘图</h2>
          <button type="button" className="settings-switch" role="switch" aria-checked={draft.local_art}
            aria-label="启用本机绘图" disabled={busy || !defaults.local_art}
            onClick={() => change({ local_art: !draft.local_art })} />
        </div>
        <p className="muted">Z-Image Turbo · {!defaults.local_art ? '本机配置已关闭' :
          installed ? '已检测到绘图文件' : '未检测到完整模型'}</p>
        <small>{!defaults.local_art ? '在 .env 设置 MARKETFLOW_LOCAL_ART=auto 后刷新设置。' :
          '使用本机显卡。开启后不会自动下载模型或启动绘图。'}</small>
      </div>
    </section>
  </div>
}

function Usage({ label, used, limit }: { label: string; used: number; limit: number }) {
  return <div className="settings-usage">
    <div className="settings-row">
      <span>{label}</span>
      <span><strong>{yuan(used)}</strong><small> / {yuan(limit)}</small></span>
    </div>
    <progress aria-label={label} max={limit || 1} value={Math.min(used, limit)}
      aria-valuetext={yuan(used) + ' / ' + yuan(limit)} />
    {limit > 0 && used >= limit && <small className="settings-warn">已达到预算上限</small>}
  </div>
}

function Limit({ label, value, ceiling, disabled, onChange }: {
  label: string; value: string; ceiling: number; disabled: boolean; onChange: (value: string) => void
}) {
  const money = micro(value)
  const error = money === null ? '请输入非负金额，最多两位小数' : money > ceiling ? '不能超过 ' + yuan(ceiling) : ''
  return <label>{label}（元）
    <input aria-label={label + '（元）'} aria-invalid={!!error} aria-describedby={label + '说明'} inputMode="decimal"
      disabled={disabled} value={value} onChange={event => onChange(event.target.value)} />
    <small id={label + '说明'}>{error || '最高 ' + yuan(ceiling)}</small>
  </label>
}
