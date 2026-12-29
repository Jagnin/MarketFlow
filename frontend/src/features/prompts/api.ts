import { request } from '../../shared/api'

export type Scope = 'writing' | 'platform' | 'planning'
export type Version = { number: number; name: string; content: string; created_at: string }
export type Slot = {
  scope: Scope
  channel: string | null
  revision: number
  active: number
  versions: Version[]
}

const path = (product: number) => '/' + product + '/prompts'

function body(data: object, method = 'POST') {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }
}

export const prompts = {
  list: (product: number, signal?: AbortSignal) => request<Slot[]>(path(product), { signal }),
  update(product: number, { scope, channel, revision }: Slot,
    change: { name: string; content: string } | { number: number }) {
    return request<Slot>(path(product), body({ scope, channel, revision, ...change },
      'number' in change ? 'PUT' : 'POST'))
  },
  example(product: number, scope: Scope, channel: string, content: string, signal: AbortSignal) {
    return request<{ role: string; content: string }[]>(path(product) + '/example', {
      ...body({ scope, channel, content }), signal,
    })
  },
}
