import { request } from '../../shared/api'
import type { ProviderInfo } from '../providers/types'
import type { Preview, Target } from '../writing/api'

export const categories = ['行业动态', '用户需求', '竞品观察', '产品更新'] as const
export type SignalInput = {
  title: string
  summary: string
  source: string
  category: typeof categories[number]
  observed_on: string
}
export type Signal = SignalInput & { id: number; archived: boolean }
export type Brief = Target & { signal_ids: number[]; audience: string }
export type Idea = Brief & {
  id: number
  topic: string
  angle: string
  reason: string
  state: 'candidate' | 'saved' | 'dismissed'
  model: string
  created_at: string
  version: number
  plan_id: number | null
  plan_version: number | null
  planned_at: string | null
}
export type Desk = { signals: Signal[]; ideas: Idea[]; provider: ProviderInfo | null; now: string }

const root = (id: number) => '/' + id + '/intelligence'
function post<T = Desk>(id: number, path: string, data: object) {
  return request<T>(root(id) + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  })
}

export const intelligence = {
  get: (id: number, signal?: AbortSignal) => request<Desk>(root(id), { signal }),
  add: (id: number, data: SignalInput) => post(id, '/signals', data),
  archive: (id: number, item: Signal) => post(id, '/signals/' + item.id + '/archive', { archived: !item.archived }),
  template: (id: number, data: Brief) => post(id, '/template', data),
  preview: (id: number, data: Brief) => post<Preview>(id, '/preview', data),
  confirm: (id: number, ticket: string) => post(id, '/confirm', { ticket, confirm_charge: true }),
  move: (id: number, idea: Idea, state: Idea['state']) =>
    post(id, '/ideas/' + idea.id + '/state', { version: idea.version, state }),
  schedule: (id: number, idea: Idea, planned_at: string) =>
    post(id, '/ideas/' + idea.id + '/schedule', { version: idea.version, planned_at }),
}
