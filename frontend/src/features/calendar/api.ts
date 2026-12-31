import { request } from '../../shared/api'
import type { Card } from '../review/api'

type Topic = Pick<Card, 'topic' | 'channel' | 'kind'>
export type Draft = Pick<Card, 'id' | 'revision' | 'event_id' | 'status' | 'title'> & Topic & {
  record_id: number | null
}
export type Publication = Topic & {
  id: number; run_id: number; revision: number; title: string; account_name: string
  created_at: string; manual: boolean; current: boolean
}
export type Plan = Topic & {
  campaign_name?: string
  id: number; version: number; planned_at: string; note: string
  run_id: number | null; revision: number | null; record_id: number | null
}
export type CalendarData = { now: string; plans: Plan[]; drafts: Draft[]; records: Publication[] }
export type PlanInput = {
  planned_at: string; note: string
  target: Topic | { run_id: number; revision: number; event_id: number }
}

export type Origin = Pick<Plan, 'id' | 'version' | 'planned_at'>
export type Focus = { run: number; revision: number; origin?: Origin }
export type CalendarFocus = Focus | { day: string }

const path = (product: number) => '/' + product + '/calendar'
function change(url: string, method: string, body: object) {
  return request<CalendarData>(url, {
    method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
}

export const calendar = {
  get: (product: number, signal?: AbortSignal) => request<CalendarData>(path(product), { signal }),
  save: (product: number, plan: Plan | undefined, input: PlanInput) => plan
    ? change(path(product) + '/' + plan.id, 'PUT', { ...input, version: plan.version })
    : change(path(product), 'POST', input),
  cancel: (product: number, plan: Plan) => change(path(product) + '/' + plan.id + '/cancel', 'POST',
    { version: plan.version, confirmed: true }),
}
