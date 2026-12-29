import { request, responseFor } from '../../shared/api'
import type { Card, Manuscript } from '../review/api'

export type Asset = {
  id: number
  version: number
  name: string
  category: string
  origin: 'local' | 'upload'
  size: number
  width: number
  height: number
  typeset: boolean
  used: boolean
  created_at: string
}

export type Reference = {
  run_id: number
  revision: number
  title: string
  current: boolean
  position: number
  original: boolean
}
export type Detail = Asset & { references: Reference[] }
export type AssetPage = {
  total: number
  total_bytes: number
  unused: number
  categories: string[]
  matches: number
  page: number
  pages: number
  items: Asset[]
}

export type Filters = {
  q: string
  origin: Asset['origin'] | ''
  usage: 'used' | 'unused' | ''
  kind: 'typeset' | 'plain' | ''
  category?: string
  page: number
}

const library = (product: number) => '/' + product + '/assets/images'
const path = (product: number, item: Asset) => library(product) + '/' + item.id

export function assetUrl(product: number, item: Asset, thumbnail = false) {
  return '/api/products' + path(product, item) + '/preview' + (thumbnail ? '?thumbnail=true' : '')
}

function json(body: object) {
  return { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
}

export const assets = {
  list(product: number, values: Filters, signal: AbortSignal) {
    const params = new URLSearchParams()
    for (const [key, value] of Object.entries(values)) {
      if (value || (key === 'category' && value === '')) params.set(key, String(value))
    }
    return request<AssetPage>(library(product) + '?' + params, { signal })
  },
  inspect: (product: number, item: Asset, signal: AbortSignal) =>
    request<Detail>(path(product, item), { signal }),
  import(product: number, file: File, name: string, category: string) {
    const body = new FormData()
    body.set('file', file, 'image')
    body.set('name', name.trim())
    body.set('category', category.trim())
    return request<Detail>(library(product), { method: 'POST', body })
  },
  edit: (product: number, item: Asset, name: string, category: string) =>
    request<Detail>(path(product, item) + '/edit',
      json({ name: name.trim(), category: category.trim(), version: item.version })),
  remove: (product: number, item: Asset) =>
    responseFor(path(product, item) + '/delete', json({ version: item.version, confirmed: true })),
  reuse: (product: number, card: Card, item: Asset, position: number) =>
    request<Manuscript>(path(product, item) + '/reuse', json({
      version: item.version, run_id: card.id, revision: card.revision, event_id: card.event_id, position,
    })),
}
