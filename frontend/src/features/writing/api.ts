import { request, type Imported } from '../../shared/api'
import { generateJson, type Monitor } from '../jobs/api'
import type { ProviderInfo } from '../providers/types'

export type Selection = Imported & {
  topic: string
  audience: string
  kind: '短帖' | '短文'
  channel: string
  blocks: number[]
  project_revision?: number
}

type Budget = {
  daily_limit: number
  monthly_limit: number
  today: number
  month: number
  held: number
}

export type DraftInfo = Pick<Selection, 'topic' | 'kind' | 'channel'> & {
  id: number
  model: string
  prompt_versions?: { writing: number; platform: number; project?: number } | null
  created_at: string
}

export type Draft = DraftInfo & {
  audience: string
  filename: string
  number: number
  latest: number
  source: string
  excerpts: { line: number; text: string }[]
  body: string
  input_tokens: number | null
  output_tokens: number | null
  cost_micro: number
}

export type Desk = { enabled: boolean; provider?: ProviderInfo; budget: Budget; drafts: DraftInfo[] }

export type Preview = {
  ticket: string
  prompt_labels?: string[]
  provider?: ProviderInfo
  model: string
  messages: { role: string; content: string }[]
  estimate_micro: number
  budget: Budget
  max_tokens: number
  additional?: Preview['messages'][]
}

export type Target = Pick<Selection, 'channel' | 'kind'>
export type Batch = Omit<Selection, 'channel' | 'kind'> & { targets: Target[] }
export type BatchResult = { drafts: Draft[]; error: string; skipped: number }

function post<T>(product: number, action: string, data: object) {
  return request<T>('/' + product + '/drafts/' + action, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  })
}

export const writing = {
  checkKey: (id: number) => post<{ model: string }>(id, 'check-key', {}),
  desk: (id: number, signal?: AbortSignal) => request<Desk>('/' + id + '/drafts', { signal }),
  detail: (id: number, draft: number, signal: AbortSignal) =>
    request<Draft>('/' + id + '/drafts/' + draft, { signal }),
  template: (id: number, data: Selection, monitor?: Monitor) =>
    generateJson<Draft>(id, `/${id}/drafts/template`, data, monitor),
  preview: (id: number, data: Selection) => post<Preview>(id, 'preview', data),
  confirm: (id: number, ticket: string, monitor?: Monitor) =>
    generateJson<Draft>(id, `/${id}/drafts/confirm`, { ticket, confirm_charge: true }, monitor),
  batchTemplate: (id: number, data: Batch, monitor?: Monitor) =>
    generateJson<BatchResult>(id, `/${id}/drafts/batch/template`, data, monitor),
  batchPreview: (id: number, data: Batch) => post<Preview>(id, 'batch/preview', data),
  batchConfirm: (id: number, ticket: string, monitor?: Monitor) =>
    generateJson<BatchResult>(id, `/${id}/drafts/batch/confirm`, { ticket, confirm_charge: true }, monitor),
}

export function yuan(micro: number) {
  return '¥' + (micro / 1_000_000).toLocaleString('zh-CN', {
    minimumFractionDigits: 2, maximumFractionDigits: 6,
  })
}
