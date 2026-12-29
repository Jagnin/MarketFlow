import { request, type Imported } from '../../shared/api'
import type { Selection } from '../writing/api'
import type { Design } from './brand'

export type Status = 'draft' | 'pending' | 'approved'
export type Action = 'submit' | 'approve' | 'return'
export const statusNames = { draft: '草稿', pending: '待审核', approved: '已批准' }
export const actions = { submit: '提交审核', approve: '批准', return: '退回' }
export const channels = ['小红书', '抖音', 'B站', '微信公众号', 'X', '通用']
export type Copy = Pick<Selection, 'channel' | 'kind' | 'audience'> & { title: string; body: string }
export type Card = Omit<Copy, 'body'> & {
  id: number
  has_cover: boolean
  image_count: number
  topic: string
  topic_id: number
  model: string
  status: Status
  revision: number
  event_id: number
  reason: string
  updated_at: string
  created_at: string
  number: number
  latest: number
}
export type Board = { cards: Card[]; today: string; estimated_micro: number; held_micro: number }
export type Caption = {
  design?: Design
  text: string
  theme: 'paper' | 'pine' | 'night'
  x: number
  y: number
  width: number
  height: number
}
export type Cover = {
  /** Only identifies reuse within one manuscript's history. Never use for a download. */
  image_key: number
  layout: Caption[] | null
  width: number
  height: number
  size: number
  mime: string
  origin: 'upload' | 'local'
}
export type Snapshot = Copy & Imported & {
  cover: Cover | null
  images: Cover[]
  revision: number
  created_at: string
  latest: number
  filename: string
  source: string
  excerpts: { text: string; line: number }[]
  events: { action: Action; checked_images: number[] | null; reason: string; created_at: string }[]
}
export type Manuscript = { card: Card; history: Snapshot[]; related: Card[] }
export type Reference = Imported & { blocks: number[] }

function post<T>(product: number, card: Card, route: string, data: object): Promise<T> {
  return request<T>('/' + product + '/review/' + card.id + '/' + route, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...data, revision: card.revision, event_id: card.event_id }),
  })
}

export const review = {
  board: (product: number, signal: AbortSignal) => request<Board>('/' + product + '/review', { signal }),
  get: (product: number, id: number, signal: AbortSignal) =>
    request<Manuscript>('/' + product + '/review/' + id, { signal }),
  save: (product: number, card: Card, data: Copy, reference?: Reference) =>
    post<Manuscript>(product, card, 'edit', { ...data, reference }),
  decide: (product: number, card: Card, action: Action, reason: string, checkedImages?: number[]) =>
    post<Manuscript>(product, card, 'decision', { action, reason, checked_images: checkedImages }),
  export: (product: number, card: Card) =>
    post<{ filename: string; content: string }>(product, card, 'export', {}),
}
