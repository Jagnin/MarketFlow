import { request, responseFor } from '../../shared/api'
import type { Account } from '../accounts/api'
import type { Card } from '../review/api'

export type Destination = Pick<Account, 'id' | 'channel' | 'name'>
export type Counts = Record<'views' | 'likes' | 'saves' | 'comments', number | null>
export type Post = {
  id: number
  account_id: number
  account_name: string
  note_url: string | null
  created_at: string
  metrics: Counts | null
  version: number
}
export type Item = Pick<Card, 'id' | 'revision' | 'event_id' | 'title' | 'topic' | 'kind' | 'channel' | 'has_cover' | 'image_count'> & {
  previous_id: number | null
  current: boolean
  record: Post | null
}
export type Overview = { queue: Item[]; records: Item[]; accounts: Destination[] }

export const keyOf = (item: Item) => item.id + '-' + item.revision
const endpoint = (product: number) => '/' + product + '/publishing'

function json(body: object) {
  return { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
}

function change(product: number, path: string, body: object) {
  return request<Overview>(endpoint(product) + path, json(body))
}

function assignment(item: Item, account: Destination) {
  return {
    revision: item.revision, event_id: item.event_id, previous_id: item.previous_id,
    account_id: account.id, account_name: account.name,
  }
}

export const publishing = {
  get: (product: number, signal: AbortSignal) => request<Overview>(endpoint(product), { signal }),
  simulate: (product: number, item: Item, account: Destination) =>
    change(product, '/' + item.id + '/simulate', assignment(item, account)),
  manual: (product: number, item: Item, account: Destination, noteUrl: string, checked: boolean) =>
    change(product, '/' + item.id + '/manual', { ...assignment(item, account), note_url: noteUrl, checked }),
  async bundle(product: number, item: Item) {
    const result = await responseFor(endpoint(product) + '/' + item.id + '/bundle',
      json({ revision: item.revision, event_id: item.event_id }))
    return result.blob()
  },
  metrics: (product: number, post: Post, metrics: Counts) =>
    change(product, '/records/' + post.id + '/metrics', { version: post.version, metrics }),
  undo: (product: number, post: Post) =>
    change(product, '/records/' + post.id + '/undo', { version: post.version }),
}
