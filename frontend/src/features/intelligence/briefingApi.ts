import { request } from '../../shared/api'
import type { ProviderInfo } from '../providers/types'
import type { Preview, Target } from '../writing/api'
import type { Signal } from './api'

type Reference = { signal_ids: number[] }
export type Finding = Reference & { text: string }
export type Recommendation = Reference & {
  topic: string
  angle: string
  reason: string
  priority: '优先' | '关注' | '备选'
}
export type Report = {
  id: number | null
  day: string
  created_at: string
  automatic?: boolean
  model: string
  fingerprint: string
  focus: Target & { name: string; scene: string; goal: string; audience: string }
  signals: Signal[]
  content: { changes: Finding[]; needs: Finding[]; ideas: Recommendation[]; action: Finding }
  idea_ids: (number | null)[]
}
export type SavedReport = Report & { id: number }
export type BriefingDesk = {
  day: string
  today: string
  collected: number
  pending: number
  counts: Record<Signal['category'], number>
  local: Report | null
  history: SavedReport[]
  provider: ProviderInfo | null
}

const root = (id: number) => '/' + id + '/intelligence/briefings'
function post<T = SavedReport>(id: number, action: string, body: object) {
  return request<T>(root(id) + '/' + action, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
}

export const briefings = {
  get: (id: number, day: string | undefined, signal: AbortSignal) =>
    request<BriefingDesk>(root(id) + (day ? '?day=' + encodeURIComponent(day) : ''), { signal }),
  save: (id: number, { day, fingerprint }: Report) => post(id, 'save', { day, fingerprint }),
  preview: (id: number, { day, fingerprint }: Report) => post<Preview>(id, 'preview', { day, fingerprint }),
  confirm: (id: number, ticket: string) => post(id, 'confirm', { ticket, confirm_charge: true }),
  adopt: (id: number, report_id: number, index: number) => post(id, 'adopt', { report_id, index }),
}

export function sourceLabel(report: Report) {
  if (report.automatic) return '自动留存'
  return report.model === 'mock' ? '本地整理' : 'AI · ' + report.model
}
