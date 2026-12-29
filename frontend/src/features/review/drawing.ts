import { useSyncExternalStore } from 'react'
import type { Card } from './api'
import { covers, type Shape } from './coverApi'

// One transient preview per browser tab. Navigating within the app keeps the
// pending request alive without sending the prompt to storage or another server.
type Drawing = {
  product: number
  id: number
  revision: number
  position: number
  started: number
  prompt: string
  shape: Shape
  state: 'drawing' | 'ready' | 'failed'
  image?: Blob
  error?: string
}
let current: Drawing | undefined
const listeners = new Set<() => void>()
function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}
function beforeUnload(e: BeforeUnloadEvent) {
  e.preventDefault()
  e.returnValue = true
}
function publish(job?: Drawing) {
  current = job
  if (job && job.state !== 'failed') window.addEventListener('beforeunload', beforeUnload)
  else window.removeEventListener('beforeunload', beforeUnload)
  listeners.forEach(listener => listener())
}

export function useDrawing() {
  return useSyncExternalStore(subscribe, () => current)
}

export function forCard(job: Drawing | undefined, product: number, card: Card) {
  return job?.product === product && job.id === card.id && job.revision === card.revision ? job : undefined
}

export function discard(job?: Drawing) {
  if (job && job === current && job.state !== 'drawing') publish()
}

export async function draw(product: number, card: Card, prompt: string, shape: Shape, position: number) {
  if (current?.state === 'drawing') return
  if (current?.image && !forCard(current, product, card)
    && !window.confirm('另一份稿件有未采用的配图预览，继续将替换预览。已保存的稿件不受影响。继续吗？')) return
  const job: Drawing = { product, id: card.id, revision: card.revision, prompt, shape, position,
    started: Date.now(), state: 'drawing' }
  publish(job)
  try {
    const image = await covers.generate(product, card, prompt, shape)
    publish({ ...job, state: 'ready', image })
  } catch (err) {
    publish({ ...job, state: 'failed', error: (err as Error).message })
  }
}
