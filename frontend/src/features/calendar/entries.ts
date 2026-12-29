import { statusNames } from '../review/api'
import type { CalendarData, Draft, Focus, Plan, Publication } from './api'

export const stages = {
  idea: '选题', ...statusNames, changed: '版本已变', simulation: '模拟发布', manual: '手动登记',
}

export type Stage = keyof typeof stages
export type Entry = {
  key: string
  title: string
  channel: string
  kind: string
  stage: Stage
  at: string
  plan?: Plan
  draft?: Draft
  record?: Publication
}

export type Editing = { plan?: Plan; draft?: Draft }
export type View = 'month' | 'agenda' | 'late' | 'inbox'

const dayMs = 86400000
const dateString = (epoch: number) => new Date(epoch).toISOString().slice(0, 10)
export const beijing = (epoch: number) => new Date(epoch + 8 * 3600000).toISOString().slice(0, 16)
export const dayName = (date: string) => Number(date.slice(5, 7)) + '月' + Number(date.slice(8)) + '日'
  + ' 周' + '日一二三四五六'[new Date(date).getUTCDay()]
export const shiftDay = (date: string, n: number) => dateString(Date.parse(date) + n * dayMs)
export const validDay = (date: string) => date >= '2000-01-01' && date <= '2099-12-31'

// UTC math on date-only values avoids DST and the browser's own time zone.
export function shiftMonth(date: string, n: number) {
  const first = new Date(date.slice(0, 7) + '-01')
  first.setUTCMonth(first.getUTCMonth() + n)
  return dateString(first.getTime())
}

export function cells(month: string) {
  const start = month + '-01'
  const offset = (new Date(start).getUTCDay() + 6) % 7
  const length = (Date.parse(shiftMonth(start, 1)) - Date.parse(start)) / dayMs
  return Array.from({ length: Math.ceil((offset + length) / 7) * 7 }, (_, i) => shiftDay(start, i - offset))
}

export function overdue(entry: Entry, now: string) {
  return !!entry.plan && !entry.record && entry.at < now
}

export function entries(data: CalendarData) {
  const drafts = new Map(data.drafts.map(d => [d.id, d]))
  const linked = new Set<number>()
  const completed = new Map<number, Plan>()
  const dated: Entry[] = []
  for (const plan of data.plans) {
    if (plan.record_id !== null) {
      completed.set(plan.record_id, plan)
      continue
    }
    const draft = plan.run_id === null ? undefined : drafts.get(plan.run_id)
    const current = draft && draft.revision === plan.revision
    if (current) linked.add(draft.id)
    dated.push({
      key: 'p' + plan.id, plan, draft, at: plan.planned_at, title: plan.topic,
      channel: plan.channel, kind: plan.kind,
      stage: plan.run_id === null ? 'idea' : current ? draft.status : 'changed',
    })
  }
  // A completed plan appears once, on the record date, with its intended time attached.
  for (const record of data.records) {
    dated.push({
      key: 'r' + record.id, record, plan: completed.get(record.id), at: beijing(Date.parse(record.created_at)),
      title: record.title || record.topic, channel: record.channel, kind: record.kind,
      stage: record.manual ? 'manual' : 'simulation',
    })
  }
  dated.sort((a, b) => a.at.localeCompare(b.at))
  const inbox: Entry[] = data.drafts.filter(d => d.record_id === null && !linked.has(d.id)).map(draft => ({
    key: 'd' + draft.id, draft, at: '', title: draft.title || draft.topic,
    channel: draft.channel, kind: draft.kind, stage: draft.status,
  }))
  return { dated, inbox }
}

type Start = { day: string; editing?: Editing; message?: string }

export function startAt(data: CalendarData, focus?: Focus): Start {
  const day = beijing(Date.parse(data.now)).slice(0, 10)
  if (!focus) return { day }
  const { run, revision, origin } = focus
  const record = data.records.find(r => r.run_id === run && r.revision === revision)
  if (record) return {
    day: beijing(Date.parse(record.created_at)).slice(0, 10),
    message: '稿件 #' + run + ' · v' + revision + ' 已有发布记录，请在当天查看。',
  }
  const draft = data.drafts.find(d => d.id === run && d.revision === revision)
  if (!draft) return { day, message: '稿件版本已变化，请先到审核页核对最新版本。' }
  const active = data.plans.find(p => p.run_id === run && p.revision === revision)
  if (origin) {
    const plan = data.plans.find(p => p.id === origin.id)
    if (!plan || plan.version !== origin.version || plan.run_id !== null || active) {
      return { day, message: '原排期或稿件状态已变化，未自动关联。请核对后在日历中重新选择。' }
    }
    return { day: plan.planned_at.slice(0, 10), editing: { plan, draft } }
  }
  const plan = active ?? data.plans.find(p => p.run_id === run && p.record_id === null)
  return plan ? { day: plan.planned_at.slice(0, 10), editing: { plan } } : { day, editing: { draft } }
}
