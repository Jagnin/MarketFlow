import { useState } from 'react'
import { Cpu, ShieldCheck } from 'lucide-react'
import type { ProviderId, ProviderInfo } from '../providers/types'
import type { Overview } from './api'
import type { Draft } from './PreferencesForm'
import { ProviderDialog } from './ProviderDialog'
import '../../styles/settings-providers.css'

type Props = {
  saved: Overview
  draft: Draft
  busy: boolean
  change: (patch: Partial<Draft>) => void
}

// Older local servers expose just two choices, without rates or a verification endpoint.
type Choice = Pick<ProviderInfo, 'id' | 'name' | 'configured' | 'local' | 'model' | 'problem'>
function choices(saved: Overview): Choice[] {
  return saved.providers ?? [
    { id: 'mock', name: '本机模板', configured: true, local: true, model: '', problem: '' },
    { id: 'deepseek', name: 'DeepSeek', configured: saved.defaults.generator === 'deepseek',
      local: false, model: saved.model, problem: '本机未配置或未授权' },
  ]
}

export function providerName(saved: Overview, id: ProviderId) {
  return choices(saved).find(provider => provider.id === id)?.name ?? id
}

function rateLabel(provider: ProviderInfo) {
  if (provider.local) return '本机推理，不计 API 费用'
  return '每百万 tokens · 输入 ¥' + provider.input_rate + ' · 输出 ¥' + provider.output_rate
}

export function ProviderOptions({ saved, draft, busy, change }: Props) {
  const providers = choices(saved)
  return <section className="panel settings-block settings-models">
    <div className="settings-row">
      <h2><Cpu />模型供应商</h2>
      <small>写稿默认方式</small>
    </div>
    <div className="settings-choices" role="radiogroup" aria-label="文本生成方式">
      {providers.map(item => <ProviderRow key={item.id} item={item} saved={saved} busy={busy}
        selected={item.id === draft.generator} select={() => change({ generator: item.id })} />)}
    </div>
    <p className="form-hint"><ShieldCheck />保存设置不会调用模型。每次外发都需确认内容和费用。</p>
  </section>
}

export function PlanningChoice({ saved, draft, busy, change }: Props) {
  const planning = draft.planning_generator ?? draft.generator
  const current = saved.providers?.find(p => p.id === planning)
  if (!current) return null
  return <div className="settings-planning">
    <label>图文策划、智能选题与每日简报
      <select aria-label="图文策划模型" disabled={busy} value={draft.planning_generator ?? ''}
        onChange={event => change({ planning_generator: (event.target.value || null) as ProviderId | null })}>
        <option value="">跟随写稿（{providerName(saved, draft.generator)}）</option>
        {choices(saved).map(item => <option key={item.id} value={item.id} disabled={!item.configured}>
          {item.name}{item.configured ? '' : '（未配置）'}
        </option>)}
      </select>
    </label>
    <small>{planning === 'mock' ? '本机编辑方案和模板选题，无需模型调用。' :
      current.name + ' · ' + current.model + ' · ' + (current.local ? '本机推理' : '外发至 ' + current.destination)}</small>
  </div>
}

function ProviderRow({ item, saved, selected, busy, select }: {
  item: Choice; saved: Overview; selected: boolean; busy: boolean; select: () => void
}) {
  const [open, show] = useState(false)
  const [result, mark] = useState<{ snapshot: Overview; ok: boolean }>()
  const provider = saved.providers?.find(p => p.id === item.id)
  const template = item.id === 'mock'
  const canCheck = item.configured && !!provider
  const action = canCheck ? '查询模型' : '配置说明'
  const checked = result?.snapshot === saved
  const status = checked ? result.ok ? '已在模型列表中找到' : '上次查询失败' :
    item.local ? '已配置，未检查' : '已配置，未联网验证'
  const tone = checked ? result.ok ? 'settings-ok' : 'settings-warn' : ''
  return <div className="settings-choice">
    <label>
      <input type="radio" name="model" aria-label={item.name} checked={selected} onChange={select}
        disabled={busy || !item.configured} />
      <span>
        <span className="provider-name">
          <strong>{item.name}</strong>
          {!template && <span className="provider-tag">{item.local ? '本机' : '云端'}</span>}
        </span>
        {template ? <small>离线写稿，无需 API 密钥。</small> : item.configured ? <>
          <small>{item.model} · <span className={tone}>{status}</span></small>
          {provider && <small>{provider.destination}<br />{rateLabel(provider)}</small>}
        </> : <small>{item.problem || '本机未配置或未授权'}</small>}
      </span>
    </label>
    {!template && <button className="provider-action" type="button" disabled={busy}
      aria-label={item.name + ' ' + action} onClick={() => show(true)}>{action}</button>}
    {open && item.id !== 'mock' && <ProviderDialog id={item.id} name={item.name} provider={provider} version={saved.version}
      onResult={ok => mark({ snapshot: saved, ok })} close={() => show(false)} />}
  </div>
}
