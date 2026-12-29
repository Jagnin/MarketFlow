import { request } from '../../shared/api'
import { generateJson, type Monitor } from '../jobs/api'
import type { ProviderInfo } from '../providers/types'
import type { Preview } from '../writing/api'
import type { Card, Manuscript } from './api'
import type { Shape } from './coverApi'
import type { Brand, BrandSettings, Variant } from './brand'
import type { RenderedPage } from './planDrawing'

export type PlanPage = {
  heading: string; caption: string; prompt: string
  variant?: Variant | 'classic' | 'auto'
  points?: string[]
}
export type Plan = { version: number; shape: Shape; style: string; pages: PlanPage[]; brand?: Brand }
export type Planning = { enabled: boolean; provider?: ProviderInfo; plan: Plan | null }
export type Suggestion = {
  pages: PlanPage[]
  model: string
  prompt_version?: number
  cost_micro: number
  input_tokens: number | null
  output_tokens: number | null
}

function path(product: number, card: Card) {
  return '/' + product + '/review/' + card.id
}

function expected(card: Card) {
  return { revision: card.revision, event_id: card.event_id }
}

function post<T>(product: number, card: Card, route: string, data: object) {
  return request<T>(path(product, card) + '/plan/' + route, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  })
}

export const planning = {
  brand: (product: number, signal: AbortSignal) => request<BrandSettings>('/' + product + '/brand', { signal }),

  defaults: (product: number, settings: BrandSettings) => request<BrandSettings>('/' + product + '/brand', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(settings),
  }),

  load: (product: number, card: Card, signal: AbortSignal) =>
    request<Planning>(path(product, card) + '/plan?revision=' + card.revision, { signal }),

  save: (product: number, card: Card, plan: Plan) =>
    post<Plan>(product, card, 'save', { ...expected(card), ...plan }),

  preview: (product: number, card: Card, count: number, style: string) =>
    post<Preview>(product, card, 'preview', { ...expected(card), count, style }),

  confirm: (product: number, card: Card, ticket: string, monitor?: Monitor) =>
    generateJson<Suggestion>(product, path(product, card) + '/plan/confirm', { ticket, confirm_charge: true }, monitor),

  adopt(product: number, card: Card, pages: RenderedPage[], version: number, replace: boolean) {
    const body = new FormData()
    body.set('revision', String(card.revision))
    body.set('event_id', String(card.event_id))
    body.set('plan_version', String(version))
    body.set('replace', String(replace))
    body.set('layouts', JSON.stringify(pages.map(page => page.layout)))
    pages.forEach(({ source, file }) => {
      body.append('sources', source, 'source.png')
      body.append('files', file, 'page.png')
    })
    return request<Manuscript>(path(product, card) + '/cover/series', { method: 'POST', body })
  },
}
