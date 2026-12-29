import { request, responseFor } from '../../shared/api'
import { generate } from '../jobs/api'
import type { Caption, Card, Manuscript } from './api'

export const MAX_IMAGES = 9
export const sizes = {
  square: '方形 1∶1 · 768 × 768',
  portrait: '竖版 3∶4 · 768 × 1024',
  wide: '横版 16∶9 · 1024 × 576',
  vertical: '竖屏 9∶16 · 576 × 1024',
}
export type Shape = keyof typeof sizes
export type Region = { text: string; top: number; bottom: number }
export type Scan = { available: boolean; regions: Region[] }
export type Installation = { enabled: boolean; installed: boolean }

function scope(product: number, id: number) {
  return '/' + product + '/review/' + id
}

// Positions are 1-based within the immutable revision. No global asset IDs cross the API.
function at(position: number) {
  return position === 1 ? '' : '?position=' + position
}

export function coverUrl(product: number, id: number, revision: number, position = 1) {
  return '/api/products' + scope(product, id) + '/versions/' + revision + '/cover' + at(position)
}

function expected(card: Card) {
  return { revision: card.revision, event_id: card.event_id }
}

function json(data: object) {
  return { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }
}

export function download(blob: Blob, filename: string) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

export const covers = {
  status: (product: number, id: number, signal: AbortSignal) =>
    request<Installation>(scope(product, id) + '/cover/status', { signal }),

  generate(product: number, card: Card, prompt: string, shape: Shape) {
    return generate(product, scope(product, card.id) + '/cover/generate',
      { ...expected(card), prompt, shape }, response => response.blob())
  },

  async original(product: number, card: Card, signal: AbortSignal, position = 1) {
    const url = scope(product, card.id) + '/versions/' + card.revision + '/cover?original=true&position=' + position
    return (await responseFor(url, { signal })).blob()
  },

  scan(product: number, id: number, image: Blob, signal: AbortSignal) {
    const body = new FormData()
    body.set('file', image, 'image')
    return request<Scan>(scope(product, id) + '/cover/scan', { method: 'POST', body, signal })
  },

  typeset(product: number, card: Card, file: Blob, layout: Caption[], source?: Blob, position = 1) {
    const body = new FormData()
    body.set('file', file, 'cover.png')
    if (source) body.set('source', source, 'original')
    body.set('layout', JSON.stringify(layout))
    body.set('revision', String(card.revision))
    body.set('event_id', String(card.event_id))
    return request<Manuscript>(scope(product, card.id) + '/cover/typeset' + at(position), { method: 'POST', body })
  },

  restore: (product: number, card: Card, position = 1) =>
    request<Manuscript>(scope(product, card.id) + '/cover/restore' + at(position), json(expected(card))),

  attach(product: number, card: Card, image: Blob, position = 1) {
    const body = new FormData()
    body.set('file', image, 'image')
    body.set('revision', String(card.revision))
    body.set('event_id', String(card.event_id))
    return request<Manuscript>(scope(product, card.id) + '/cover' + at(position), { method: 'POST', body })
  },

  batch(product: number, card: Card, files: Blob[]) {
    const body = new FormData()
    body.set('revision', String(card.revision))
    body.set('event_id', String(card.event_id))
    files.forEach(file => body.append('files', file, 'image'))
    return request<Manuscript>(scope(product, card.id) + '/cover/batch', { method: 'POST', body })
  },

  reorder: (product: number, card: Card, order: number[]) =>
    request<Manuscript>(scope(product, card.id) + '/cover/order', json({ ...expected(card), order })),

  remove: (product: number, card: Card, position = 1) =>
    request<Manuscript>(scope(product, card.id) + '/cover/remove' + at(position), json(expected(card))),

  async export(product: number, card: Card, position = 1) {
    const response = await responseFor(scope(product, card.id) + '/cover/export' + at(position), json(expected(card)))
    const blob = await response.blob()
    const extension = blob.type === 'image/jpeg' ? 'jpg' : blob.type === 'image/webp' ? 'webp' : 'png'
    const suffix = card.image_count > 1 ? '-' + String(position).padStart(2, '0') : ''
    const filename = 'marketflow-' + card.id + '-v' + card.revision + suffix + '.' + extension
    download(blob, filename)
    return filename
  },
}
