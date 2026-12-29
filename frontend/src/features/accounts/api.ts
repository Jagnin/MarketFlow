import { request } from '../../shared/api'

export const platforms = ['小红书', '抖音', 'B站', '微信公众号', 'X'] as const
export type Platform = (typeof platforms)[number]
export type Entry = {
  day: string
  followers: number
  views: number
  likes: number
  comments: number
  shares: number
}

export type Account = {
  id: number
  name: string
  channel: Platform
  archived: boolean
  entries: Entry[]
}
export type Overview = { today: string; accounts: Account[] }

function endpoint(product: number) {
  return '/' + product + '/accounts'
}

function save(product: number, path: string, data: object) {
  return request<Overview>(endpoint(product) + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  })
}

export const accountsApi = {
  load: (product: number, signal: AbortSignal) => request<Overview>(endpoint(product), { signal }),
  create: (product: number, channel: Platform, name: string) => save(product, '', { channel, name }),
  edit: (product: number, id: number, name: string, archived: boolean) =>
    save(product, '/' + id + '/edit', { name, archived }),
  record: (product: number, id: number, data: Entry, previous: Entry | null) =>
    save(product, '/' + id + '/entries', { ...data, previous }),
}
