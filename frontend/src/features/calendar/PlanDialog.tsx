import { useEffect, useState, type SubmitEvent } from 'react'
import { CircleAlert, Clock3, FileText, Lightbulb, Trash2 } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { projects } from '../projects/api'
import { channels, statusNames } from '../review/api'
import { calendar, type CalendarData, type Draft, type Plan, type PlanInput } from './api'
import '../../styles/calendar-dialog.css'

type Props = {
  product: number
  data: CalendarData
  plan?: Plan
  draft?: Draft
  date: string
  close: () => void
  saved: (data: CalendarData, day: string, notice: string) => void
  guard: (value: boolean) => void
}

function initialTime(day: string, now: string) {
  if (day !== now.slice(0, 10)) return '10:00'
  const hour = Number(now.slice(11, 13))
  return hour >= 23 ? '23:59' : String(hour + 1).padStart(2, '0') + ':00'
}

function choices(data: CalendarData, current?: Plan) {
  const taken = new Set(data.plans.filter(p => p.id !== current?.id && p.run_id !== null)
    .map(p => p.run_id + '/' + p.revision))
  return data.drafts.filter(d => d.record_id === null && !taken.has(d.id + '/' + d.revision))
}

function planLabel(plan: Plan) {
  const source = plan.run_id === null ? '选题' : '稿件 #' + plan.run_id + ' · v' + plan.revision
  return [source, plan.channel, plan.kind, plan.topic].join(' · ')
}

function textError(topic: string, note: string, linked: boolean) {
  if (!linked && Array.from(topic.trim()).length > 120) return '写作主题最多 120 字，请手动缩短后保存。'
  if (Array.from(note.trim()).length > 300) return '备注最多 300 字。'
  const invalid = /[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u
  if (!linked && invalid.test(topic)) return '请使用单行纯文本填写写作主题。'
  if (invalid.test(note.replaceAll('\n', ''))) return '请移除备注中的控制符。'
  return ''
}

export function PlanDialog({ product, data, plan, draft, date, close, saved, guard }: Props) {
  const available = choices(data, plan)
  const previous = available.find(d => d.id === plan?.run_id && d.revision === plan.revision)
  const stale = plan?.run_id != null && !previous
  const completed = plan?.record_id != null
  const [initial] = useState(() => ({
    day: plan?.planned_at.slice(0, 10) ?? date,
    time: plan?.planned_at.slice(11, 16) ?? initialTime(date, data.now),
    note: plan?.note ?? '',
    topic: plan?.topic ?? (draft?.title || draft?.topic || ''),
    kind: plan?.kind ?? draft?.kind ?? '短帖',
    channel: plan?.channel ?? draft?.channel,
    linked: plan?.run_id != null || !!draft,
    choice: plan?.run_id != null ? previous : draft,
  }))
  const [form, edit] = useState(initial)
  const [confirming, confirm] = useState(false)
  const [busy, saving] = useState(false)
  const [error, warn] = useState('')
  const [preferred, setPreferred] = useState<string | null>()
  const { day, time, topic, kind, note, linked, choice } = form
  // A late preference may supply a default, never replace the user's choice or mark the form dirty.
  const defaultChannel = initial.channel ?? preferred ?? '小红书'
  const channel = form.channel ?? defaultChannel
  const needsPreference = !plan && !draft && !linked && !busy && !form.channel && preferred === undefined
  useEffect(() => {
    if (!needsPreference) return
    const controller = new AbortController()
    projects.get(product, controller.signal).then(profile => {
      const first = profile.channels[0]
      if (!controller.signal.aborted) setPreferred(channels.includes(first) ? first : '小红书')
    }).catch(() => {
      if (!controller.signal.aborted) setPreferred(null)
    })
    return () => controller.abort()
  }, [product, needsPreference])

  // Capture the version the user saw. A new revision must never silently inherit a slot.
  const selected = available.find(d => d.id === choice?.id && d.revision === choice.revision &&
    d.event_id === choice.event_id)
  const at = day + 'T' + time
  const validTime = /^20\d\d-\d\d-\d\dT([01]\d|2[0-3]):[0-5]\d$/.test(at)
  const invalid = textError(topic, note, linked) ||
    (day && time && !validTime ? '请选择 2000 至 2099 年间的日期和有效时间。' : '')
  const target = linked ? selected && { run_id: selected.id, revision: selected.revision, event_id: selected.event_id }
    : topic.trim() ? { topic: topic.trim(), channel, kind } : undefined
  const sameTarget = linked ? selected?.id === plan?.run_id && selected?.revision === plan?.revision :
    plan?.run_id === null && plan.topic === topic.trim() && plan.channel === channel && plan.kind === kind
  const unchanged = sameTarget && at === plan?.planned_at && note.trim() === plan.note
  const dirty = (Object.keys(initial) as (keyof typeof initial)[]).some(k =>
    k === 'channel' ? channel !== defaultChannel : form[k] !== initial[k])
  const destination = linked ? selected?.channel : channel
  const conflict = data.plans.some(p => p.id !== plan?.id && p.record_id === null &&
    p.planned_at === at && p.channel === destination)
  const past = validTime && at < data.now.slice(0, 16)
  const disabled = needsPreference || completed || busy || !!invalid || !validTime || !target || unchanged

  useEffect(() => {
    if (!dirty && !busy) return
    const leave = (e: BeforeUnloadEvent) => e.preventDefault()
    guard(true)
    window.addEventListener('beforeunload', leave)
    return () => { guard(false); window.removeEventListener('beforeunload', leave) }
  }, [dirty, busy, guard])

  function change(update: Partial<typeof initial>) {
    edit({ ...form, ...update })
    warn('')
  }

  function dismiss() {
    if (!busy && (!dirty || window.confirm('计划尚未保存，确定放弃修改并关闭？'))) close()
  }

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (disabled || !target) return
    const input: PlanInput = { planned_at: at, note: note.trim(), target }
    await update(() => calendar.save(product, plan, input), day, plan ? '计划已更新。' : '计划已保存。')
  }

  async function update(send: () => Promise<CalendarData>, focus: string, notice: string) {
    if (busy || completed) return
    warn('')
    saving(true)
    try {
      saved(await send(), focus, notice)
    } catch (err) {
      warn((err as Error).message)
      saving(false)
    }
  }

  function showCancel(value: boolean) {
    warn('')
    confirm(value)
  }

  if (confirming && plan) return <Dialog key="cancel" title="取消这条计划？" busy={busy} close={() => showCancel(false)}>
    <div className="calendar-cancel">
      <div className="calendar-original">
        <strong>{plan.planned_at.replace('T', ' ')} · 北京时间</strong>
        <p>{planLabel(plan)}</p>
      </div>
      <p>取消后，计划将从日历移除。稿件和审核记录会保留。{dirty && '本次未保存的修改将丢失。'}</p>
      {plan.campaign_name && <p>「{plan.campaign_name}」也将不再统计这条计划。</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="form-actions">
        <button className="button" data-focus disabled={busy} onClick={() => showCancel(false)}>返回编辑</button>
        <button className="button calendar-danger" disabled={busy} onClick={() =>
          update(() => calendar.cancel(product, plan), plan.planned_at.slice(0, 10), '计划已取消。')}>
          {busy ? '取消中…' : '确认取消计划'}
        </button>
      </div>
    </div>
  </Dialog>

  return <Dialog key="edit" title={plan ? '编辑计划' : '新建计划'} close={dismiss} busy={busy}>
    <form className="calendar-editor" onSubmit={submit}>
      {plan?.campaign_name && <p className="calendar-original">修改后将同步更新「{plan.campaign_name}」的推广计划。</p>}
      <div className="segmented" role="group" aria-label="计划内容">
        <button type="button" aria-pressed={!linked} disabled={busy} onClick={() => change({ linked: false })}>
          <Lightbulb />新选题</button>
        <button type="button" aria-pressed={linked} disabled={busy} onClick={() => change({ linked: true })}>
          <FileText />关联稿件</button>
      </div>
      {plan && !sameTarget && <p className="calendar-original">原计划 · {planLabel(plan)}</p>}
      {linked ? <>
        <label>选择稿件
          <select data-focus aria-label="选择稿件" value={selected?.id ?? ''} required disabled={busy || !available.length}
            onChange={e => change({ choice: available.find(d => d.id === Number(e.target.value)) })}>
            <option value="">{available.length ? '请选择当前稿件版本' : '暂无可关联的稿件'}</option>
            {available.map(d => <option key={d.id} value={d.id}>
              #{d.id} · v{d.revision} · {statusNames[d.status]} · {d.channel} · {d.kind} · {d.title || d.topic}
            </option>)}
          </select>
        </label>
        {selected && <p className="calendar-original">
          <strong>{statusNames[selected.status]} · {selected.channel} · {selected.kind} · v{selected.revision}</strong>
          <br />{selected.title || selected.topic}
        </p>}
        {!selected && (stale || choice) && <p role="status" className="calendar-warning">
          原稿件版本已变化或不可用，请重新选择要关联的稿件。</p>}
        {!available.length && <p className="form-hint">只显示当前项目中尚无发布记录、未安排计划的稿件版本。</p>}
      </> : <>
        <label>写作主题
          <input data-focus required placeholder="用一句话概括要写的内容" value={topic} disabled={busy}
            onChange={e => change({ topic: e.target.value })} />
        </label>
        <div className="calendar-fields">
          <label>目标平台
            <select value={needsPreference ? '' : channel} disabled={busy} onChange={e => change({ channel: e.target.value })}>
              {needsPreference && <option value="" disabled>读取首选平台…</option>}
              {channels.map(name => <option key={name}>{name}</option>)}
            </select>
          </label>
          <label>稿件类型
            <select value={kind} disabled={busy} onChange={e => change({ kind: e.target.value as Plan['kind'] })}>
              <option>短帖</option><option>短文</option>
            </select>
          </label>
        </div>
        {preferred === null && !form.channel &&
          <p className="form-hint" role="status">未能读取项目偏好，已默认选择小红书。可手动切换平台。</p>}
      </>}
      <div className="calendar-fields">
        <label>计划日期
          <input type="date" min="2000-01-01" max="2099-12-31" value={day} required disabled={busy}
            onChange={e => change({ day: e.target.value })} />
        </label>
        <label>计划时间
          <input type="time" value={time} required disabled={busy} onChange={e => change({ time: e.target.value })} />
        </label>
      </div>
      <p className="form-hint"><Clock3 />北京时间 · 仅作本机排期，不会自动发布。</p>
      {(past || conflict) && <p className="calendar-warning" role="status"><CircleAlert /><span>
        {past && '计划时间已过。'}{conflict && destination + '在同一时间已有其他计划。'}请核对后保存。
      </span></p>}
      <label>备注 <small>{Array.from(note.trim()).length} / 300</small>
        <textarea aria-label="备注" rows={2} value={note} placeholder="选填，例如需要补充的资料" disabled={busy}
          onChange={e => change({ note: e.target.value })} />
      </label>
      {(invalid || error) && <p className="error" role="alert">{invalid || error}</p>}
      {completed && <p className="error" role="alert">此计划已有发布记录，不能修改或取消。</p>}
      <div className="form-actions">
        {plan && <button className="calendar-remove" type="button" disabled={busy || completed}
          onClick={() => showCancel(true)}><Trash2 />取消计划</button>}
        <button className="button" type="button" disabled={busy} onClick={dismiss}>放弃</button>
        <button className="button primary" disabled={disabled}>
          {busy ? '保存中…' : plan ? '保存修改' : '保存计划'}
        </button>
      </div>
    </form>
  </Dialog>
}
