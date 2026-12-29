import type { Brand } from './brand'

type Context = CanvasRenderingContext2D
export type Box = { x: number; y: number; w: number; h: number }
type Type = {
  size: number
  family: Brand['font']
  ink: string
  weight?: number
  align?: 'left' | 'center' | 'right'
  nowrap?: boolean
}

const fonts = {
  sans: '"Microsoft YaHei", "PingFang SC", "Noto Sans SC", sans-serif',
  serif: '"Georgia", "Noto Serif SC", "STSong", "SimSun", serif',
}
const graphemes = new Intl.Segmenter('zh-CN')
const words = new Intl.Segmenter('zh-CN', { granularity: 'word' })

// Balance the lengths by rendered width. Prefer phrase or word boundaries
// while keeping punctuation, emoji and combining marks with their neighbours.
function split(ctx: Context, text: string) {
  const ends = new Set(Array.from(words.segment(text), part => part.index))
  const chars = Array.from(graphemes.segment(text))
  const widths = chars.map(({ segment }) => ctx.measureText(segment).width)
  const total = widths.reduce((a, b) => a + b, 0)
  let best = Infinity, splitAt = 0, sum = 0
  for (let i = 1; i < chars.length; i++) {
    sum += widths[i - 1]
    const prev = chars[i - 1].segment, next = chars[i].segment
    const offset = chars[i].index
    if (/^[，。！？；：、…）》」』】,.!?:;)\]]/.test(next) || /[（《「『【(\[]$/.test(prev)) continue
    const penalty = /[，。！？、；：,.:;!?]$/.test(prev) ? -.11
      : /[a-z0-9]$/i.test(prev) && /^[a-z0-9]/i.test(next) ? .55 : ends.has(offset) ? 0 : .11
    const score = Math.abs(total - sum * 2) / total + penalty
    if (score < best) { best = score; splitAt = offset }
  }
  return splitAt ? [text.slice(0, splitAt), text.slice(splitAt)] : undefined
}

export function textBox(ctx: Context, text: string, box: Box, style: Type) {
  const setFont = (size: number) => { ctx.font = (style.weight ?? 700) + ' ' + size + 'px ' + fonts[style.family] }
  const measure = (line: string) => {
    const metrics = ctx.measureText(line)
    const left = Math.max(0, metrics.actualBoundingBoxLeft)
    const right = Math.max(metrics.width, metrics.actualBoundingBoxRight)
    return { left, width: left + right, ascent: metrics.actualBoundingBoxAscent, descent: metrics.actualBoundingBoxDescent }
  }
  const fit = (lines: string[]) => {
    let min = 0, max = Math.floor(style.size)
    while (max > min) {
      const px = Math.ceil((min + max) / 2)
      setFont(px)
      const metrics = lines.map(measure)
      const height = Math.max(...metrics.map(m => m.ascent)) + Math.max(...metrics.map(m => m.descent))
      const gap = (lines.length - 1) * px * .26
      if (height * lines.length + gap <= box.h && metrics.every(m => m.width <= box.w)) min = px
      else max = px - 1
    }
    return min
  }
  ctx.textAlign = 'left'
  ctx.textBaseline = 'alphabetic'
  let lines = [text], size = fit(lines)
  if (!style.nowrap && size < style.size * .90) {
    setFont(64)
    const two = split(ctx, text)
    const larger = two && fit(two)
    if (two && larger && larger > size * 1.12) { size = larger; lines = two }
  }
  if (size < 9) throw new Error('排版空间不足，请缩短文字或使用大图。')
  setFont(size)
  const metrics = lines.map(measure)
  const ascent = Math.max(...metrics.map(m => m.ascent))
  const descent = Math.max(...metrics.map(m => m.descent))
  const lineHeight = ascent + descent + size * .26
  const baseline = box.y + (box.h + ascent - descent - (lines.length - 1) * lineHeight) / 2
  const anchor = style.align === 'center' ? .5 : style.align === 'right' ? 1 : 0
  ctx.fillStyle = style.ink
  lines.forEach((line, i) => {
    const x = box.x + metrics[i].left + (box.w - metrics[i].width) * anchor
    ctx.fillText(line, x, baseline + i * lineHeight)
  })
  return Math.max(...metrics.map(m => m.width))
}
