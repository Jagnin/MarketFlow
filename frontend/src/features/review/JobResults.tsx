import { useContext, useEffect, useState } from 'react'
import { dateText } from '../../shared/api'
import { active } from '../jobs/api'
import { CurrentJobs } from '../jobs/useJobs'
import type { Card } from './api'

type Props = {
  product: number
  card: Card
  kind: 'plan' | 'image'
  busy: boolean
  load: (id: number) => void
}

export function JobResults({ product, card, kind, busy, load }: Props) {
  const tasks = useContext(CurrentJobs)
  const refresh = tasks?.refresh
  useEffect(() => { refresh?.() }, [refresh])
  const [selected, select] = useState<number>()
  if (!tasks) return null
  const { items, error, refreshing } = tasks
  const matching = (items ?? []).filter(job => job.product_id === product && job.kind === kind &&
    job.run_id === card.id && job.revision === card.revision)
  const available = matching.filter(job => job.status === 'succeeded' && job.result_available)
  const current = available.find(job => job.id === selected) ?? available[0]
  const pending = matching.some(active)
  const plan = kind === 'plan'

  if (error) return <div className="reuse-row">
    <small>暂时无法读取本版的后台任务。</small>
    <button className="setup-link" disabled={busy || refreshing} onClick={refresh}>重新读取</button>
  </div>
  if (!current && !pending) return null
  return <div className="reuse-row">
    {current && <>
      <select className="button small" aria-label={plan ? '后台策划任务' : '后台配图任务'}
        disabled={busy} value={current.id} onChange={event => select(Number(event.target.value))}>
        {available.map(job => <option key={job.id} value={job.id}>
          任务 #{job.id} · {dateText(job.finished_at ?? job.created_at)}
        </option>)}
      </select>
      <button className="button small" disabled={busy} onClick={() => load(current.id)}>
        {plan ? '载入后台建议' : '载入后台配图'}
      </button>
      <small>{plan ? '保留当前品牌、画幅和画风，不重复计费。' : '仅载入预览，采用前不会修改稿件。'}</small>
    </>}
    {pending && <small role="status">{plan ? '后台策划中' : '后台绘图中'}，完成后可在这里载入。</small>}
  </div>
}
