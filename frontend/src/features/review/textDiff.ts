export type DiffPart = { kind: 'same' | 'add' | 'remove'; text: string }

const graphemes = typeof Intl.Segmenter === 'function' ? new Intl.Segmenter('zh-CN', { granularity: 'grapheme' }) : undefined
const maxEdits = 128
const foldLimit = 160

/** Preserve surrounding graphemes when hiding a long unchanged passage. */
export function foldContext(part: DiffPart) {
  if (!graphemes || part.kind !== 'same' || part.text.length <= foldLimit) return
  const chars = Array.from(graphemes.segment(part.text), s => s.segment)
  if (chars.length <= foldLimit) return
  return { first: chars.slice(0, 32).join(''), last: chars.slice(-32).join('') }
}

type Match = { x: number; y: number; size: number; previous?: Match }
type Cursor = { x: number; last?: Match }

// Bounded Myers search. Each diagonal x - y keeps the furthest reachable
// position and shares its earlier equal runs with other paths.
function align(a: string[], b: string[]): Match | undefined {
  if (!a.length || !b.length) return
  if (Math.abs(a.length - b.length) > maxEdits) return middleAnchor(a, b)
  let frontier = new Map<number, Cursor>([[0, { x: 0 }]])
  for (let edits = 1; edits <= maxEdits; edits++) {
    const next = new Map<number, Cursor>()
    for (let k = -edits; k <= edits; k += 2) {
      const remove = frontier.get(k - 1)
      const add = frontier.get(k + 1)
      if (!remove && !add) continue
      const inserting = !remove || (add && add.x > remove.x)
      const from = inserting ? add! : remove!
      const x = from.x + (inserting ? 0 : 1)
      const y = x - k
      if (x > a.length || y > b.length) continue
      let size = 0
      while (x + size < a.length && a[x + size] === b[y + size]) size++
      const last = size ? { x, y, size, previous: from.last } : from.last
      if (x + size === a.length && y + size === b.length) return last
      next.set(k, { x: x + size, last })
    }
    frontier = next
  }
  return middleAnchor(a, b)
}

// Extensive rewrites get coarser highlights. Keep a shared passage near
// the middle without constructing a document-sized comparison matrix.
function middleAnchor(a: string[], b: string[]): Match | undefined {
  const width = 8
  if (Math.min(a.length, b.length) < width) return
  const positions = new Map<string, number>()
  const center = (a.length - width) / 2
  for (let x = 0; x + width <= a.length; x += width) {
    const key = JSON.stringify(a.slice(x, x + width))
    const prior = positions.get(key)
    if (prior === undefined || Math.abs(x - center) < Math.abs(prior - center)) positions.set(key, x)
  }
  const middle = Math.floor((b.length - width) / 2)
  for (let offset = 0; offset <= b.length - width; offset++) {
    let y = middle + (offset % 2 ? (offset + 1) / 2 : -offset / 2)
    let x = positions.get(JSON.stringify(b.slice(y, y + width)))
    if (x === undefined) continue
    let size = width
    while (x > 0 && y > 0 && a[x - 1] === b[y - 1]) { x--; y--; size++ }
    while (x + size < a.length && a[x + size] === b[y + size]) size++
    return { x, y, size }
  }
}

export function diffText(before: string, after: string): DiffPart[] {
  if (before === after) return before ? [{ kind: 'same', text: before }] : []
  if (!graphemes) {
    const parts: DiffPart[] = []
    if (before) parts.push({ kind: 'remove', text: before })
    if (after) parts.push({ kind: 'add', text: after })
    return parts
  }
  const a = Array.from(graphemes.segment(before), s => s.segment)
  const b = Array.from(graphemes.segment(after), s => s.segment)
  let start = 0, endA = a.length, endB = b.length
  while (start < endA && a[start] === b[start]) start++
  while (start < endA && start < endB && a[endA - 1] === b[endB - 1]) { endA--; endB-- }

  const matches: Match[] = []
  let run = align(a.slice(start, endA), b.slice(start, endB))
  while (run) { matches.push(run); run = run.previous }
  const result: DiffPart[] = []
  function push(kind: DiffPart['kind'], text: string) {
    if (text) result.push({ kind, text })
  }
  push('same', a.slice(0, start).join(''))
  let left = start, right = start
  for (const { x, y, size } of matches.reverse()) {
    push('remove', a.slice(left, start + x).join(''))
    push('add', b.slice(right, start + y).join(''))
    left = start + x + size
    right = start + y + size
    push('same', a.slice(start + x, left).join(''))
  }
  push('remove', a.slice(left, endA).join(''))
  push('add', b.slice(right, endB).join(''))
  push('same', a.slice(endA).join(''))
  return result
}
