import { request } from '../../shared/api'
import type { SignalInput } from './api'

export type Category = SignalInput['category']
export const intervals = [0, 1, 6, 12, 24] as const
export type Subscription = {
  name: string
  url: string
  category: Category
  interval_hours: typeof intervals[number]
}
export type Feed = Subscription & {
  id: number
  paused: boolean
  version: number
  last_checked_at: string | null
  last_success_at: string | null
  next_at: string | null
  last_error: string | null
  added: number
  skipped: number
  fetching: boolean
}
export type Entry = {
  id: number
  feed_id: number
  title: string
  summary: string
  link: string | null
  published_on: string | null
  collected_at: string
  category: Category
  state: 'pending' | 'saved' | 'dismissed'
  signal_id: number | null
}
export type Inbox = {
  feeds: Feed[]
  items: Entry[]
  total: number
  counts: Record<Entry['state'], number>
}
export type Filter = { state: Entry['state']; feed_id?: number; offset: number }
export const pageSize = 20

const root = (id: number) => '/' + id + '/intelligence/feeds'
function post(id: number, path: string, data: object) {
  return request<{ ok: true }>(root(id) + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  })
}

export const feeds = {
  list(id: number, { state, offset, feed_id }: Filter, signal: AbortSignal) {
    const query = new URLSearchParams({ state, offset: String(offset) })
    if (feed_id) query.set('feed_id', String(feed_id))
    return request<Inbox>(root(id) + '?' + query, { signal })
  },
  add: (id: number, sub: Subscription) => post(id, '', { ...sub, confirmed: true }),
  update: (id: number, feed: Feed, { name, category, interval_hours }: Subscription, paused = feed.paused) =>
    post(id, '/' + feed.id + '/settings', {
      version: feed.version, name, category, interval_hours, paused,
      confirmed: interval_hours > 0 && interval_hours !== feed.interval_hours,
    }),
  collect: (id: number, feed: Feed) => post(id, '/' + feed.id + '/sync', { version: feed.version }),
  remove: (id: number, feed: Feed) => post(id, '/' + feed.id + '/delete', { version: feed.version, confirmed: true }),
  move: (id: number, item: Entry, state: Entry['state'], category: Category) =>
    post(id, '/items/' + item.id + '/state', { state, category }),
}
