import type { Caption } from './api'
import type { Region } from './coverApi'
import { paintDesign } from './brandPaint'

type Area = Omit<Caption, 'text' | 'theme' | 'design'>
export const themes = {
  paper: { name: '米白', bg: '#fff8e8', ink: '#16493f', accent: '#b68c52', font: '"Noto Serif SC", "STSong", SimSun, serif' },
  pine: { name: '松绿', bg: '#123f37', ink: '#fff7e4', accent: '#e9bd80', font: '"Noto Sans SC", "Microsoft YaHei", sans-serif' },
  night: { name: '深蓝', bg: '#17243c', ink: '#ffffff', accent: '#83cbee', font: '"Microsoft YaHei", "PingFang SC", sans-serif' },
}

export function band(y = 0, height = 25): Area {
  return { x: 0, y: Math.min(y, 100 - height), width: 100, height }
}

export function locate({ top, bottom }: Region): Area {
  const y = top <= 10 ? 0 : top - 4
  return band(y, Math.min(50, Math.max(9, (bottom >= 90 ? 100 : bottom + 4) - y)))
}

export function overlaps(a: Area, b: Area) {
  return a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height
}

// Wrap at a grapheme boundary near the midpoint. Neither line may lose a character.
function wrap(text: string): string[] {
  const glyphs = Array.from(new Intl.Segmenter('zh-CN').segment(text), s => s.segment)
  const splits = glyphs.flatMap((s, i) => {
    if (!i || /^[，。！？…：；、）》」】,.!?]/.test(s) || /[（《「【]$/.test(glyphs[i - 1])) return []
    const insideWord = /[a-z0-9]$/i.test(glyphs[i - 1]) && /^[a-z0-9]/i.test(s)
    return [{ i, score: Math.abs(i - glyphs.length / 2) + (insideWord ? glyphs.length / 4 : 0) }]
  })
  const split = splits.sort((a, b) => a.score - b.score)[0]?.i
  return split ? [glyphs.slice(0, split).join(''), glyphs.slice(split).join('')] : [text]
}

function ornament(ctx: CanvasRenderingContext2D, size: number, color: string) {
  ctx.save()
  ctx.scale(size, size)
  ctx.fillStyle = color
  ctx.fillRect(-4.7, -.022, 3.4, .044)
  ctx.fillRect(1.3, -.022, 3.4, .044)
  // Two folds, like a small open book.
  for (const flip of [1, -1]) {
    ctx.scale(flip, 1)
    ctx.beginPath()
    ctx.moveTo(-.06, .46)
    ctx.lineTo(-.74, .12)
    ctx.lineTo(-.9, -.43)
    ctx.lineTo(-.06, -.04)
    ctx.fill()
  }
  ctx.restore()
}

function label(ctx: CanvasRenderingContext2D, caption: Caption) {
  const { bg, ink, accent, font } = themes[caption.theme]
  const w = ctx.canvas.width, h = ctx.canvas.height
  const x = Math.round(w * caption.x / 100), y = Math.round(h * caption.y / 100)
  const width = Math.round(w * (caption.x + caption.width) / 100) - x
  const height = Math.round(h * (caption.y + caption.height) / 100) - y
  // Opaque, even on transparent originals. Old strokes must not bleed through.
  ctx.fillStyle = bg
  ctx.fillRect(x, y, width, height)
  const text = caption.text.trim()
  if (!text || Array.from(text).length > 60 || /[\u0000-\u001f\u007f\u2028\u2029]/.test(text)) {
    throw new Error('请填写 1 至 60 字的单行文字。')
  }
  const fancy = caption.width === 100 && height >= 70 && width >= height * 1.7
  const area = height * (fancy ? .64 : .81)
  const bestSize = (lines: string[]) => {
    let lo = 0, hi = Math.floor(Math.min(width * .13, area / (lines.length * 1.18)))
    while (lo < hi) {
      const px = Math.ceil((lo + hi) / 2)
      ctx.font = '700 ' + px + 'px ' + font
      if (lines.every(line => {
        const m = ctx.measureText(line)
        return Math.max(m.width, m.actualBoundingBoxLeft + m.actualBoundingBoxRight) <= width * .88 &&
          m.actualBoundingBoxAscent + m.actualBoundingBoxDescent <= area / lines.length
      })) lo = px
      else hi = px - 1
    }
    return lo
  }
  let lines = [text], px = bestSize(lines)
  if (px < Math.min(width * .075, area * .52)) {
    const pair = wrap(text), two = bestSize(pair)
    if (two > px * 1.14) { px = two; lines = pair }
  }
  if (px < Math.max(10, Math.min(w, h) * .022)) throw new Error('文字太小，请缩短文字或扩大选区。')

  ctx.save()
  ctx.translate(x + width / 2, y)
  if (fancy) {
    ctx.save()
    ctx.translate(0, height * .18)
    ornament(ctx, Math.min(height * .125, width * .05), accent)
    ctx.restore()
  }
  ctx.font = '700 ' + px + 'px ' + font
  ctx.textAlign = 'center'
  ctx.fillStyle = ink
  lines.forEach((line, i) => {
    const m = ctx.measureText(line)
    const center = height * (fancy ? .60 : .50) + (i - (lines.length - 1) / 2) * px * 1.18
    ctx.fillText(line, 0, center + (m.actualBoundingBoxAscent - m.actualBoundingBoxDescent) / 2)
  })
  ctx.restore()
}

export function paint(canvas: HTMLCanvasElement, image: ImageBitmap, layout: Caption[]) {
  canvas.width = image.width
  canvas.height = image.height
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('当前浏览器无法绘制配图。')
  const design = layout[0]?.design
  if (design) {
    const [heading, caption] = layout.map(c => c.text.trim())
    if (!heading || !caption || Array.from(heading).length > 24 || Array.from(caption).length > 40 ||
      /[\u0000-\u001f\u007f\u2028\u2029]/.test(heading + caption)) {
      throw new Error('请填写单行标题和短句，标题最多 24 字，短句最多 40 字。')
    }
    paintDesign(ctx, image, heading, caption, design)
    return
  }
  ctx.drawImage(image, 0, 0)
  for (const [i, c] of layout.entries()) {
    if (layout.slice(0, i).some(other => overlaps(c, other))) throw new Error('文字区域重叠，请调整位置。')
    try { label(ctx, c) }
    catch (e) { throw new Error('第 ' + (i + 1) + ' 处 · ' + (e as Error).message) }
  }
}

const MAX_PNG = 10 * 1024 * 1024

// Avoid waiting indefinitely for a browser's idle encoder. Only use the
// synchronous fallback on small canvases, and never start another upload.
function encodeSmall(canvas: HTMLCanvasElement) {
  const url = canvas.toDataURL('image/png')
  const prefix = 'data:image/png;base64,'
  if (!url.startsWith(prefix)) throw new Error('生成 PNG 失败，请尝试较小的图片。')
  const raw = atob(url.slice(prefix.length))
  const bytes = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i)
  return new Blob([bytes], { type: 'image/png' })
}

export async function png(canvas: HTMLCanvasElement) {
  const small = canvas.width * canvas.height <= 2_000_000
  const blob = await new Promise<Blob | null>((resolve, reject) => {
    const timer = window.setTimeout(() => resolve(null), small ? 1500 : 20000)
    try {
      canvas.toBlob(result => { clearTimeout(timer); resolve(result) }, 'image/png')
    } catch (err) {
      clearTimeout(timer)
      reject(err)
    }
  })
  const file = blob ?? (small ? encodeSmall(canvas) : null)
  if (!file?.size) throw new Error('生成 PNG 失败，请尝试较小的图片。')
  if (file.size > MAX_PNG) throw new Error('成图超过 10 MiB，请换用较小的底图。')
  return file
}
