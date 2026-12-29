import type { PlanPage } from './planApi'
import type { Caption, Cover } from './api'
import { hasReviewNotes } from './checks'

export const palettes = {
  pine: { label: '松林', ink: '#133E34', paper: '#FFF9EA', accent: '#D98639', tint: '#DDEDE0' },
  ocean: { label: '海湾', ink: '#153655', paper: '#F4FAFF', accent: '#1989A6', tint: '#D4EEF5' },
  clay: { label: '陶土', ink: '#682F26', paper: '#FFF6ED', accent: '#D75431', tint: '#F6E0D0' },
  plum: { label: '暮紫', ink: '#402944', paper: '#FFF8F9', accent: '#AC5783', tint: '#ECDDEE' },
} as const
export const variants = {
  cover: '封面', step: '步骤', knowledge: '知识卡片', summary: '总结', classic: '经典上下栏',
}
export type Variant = Exclude<keyof typeof variants, 'classic'>
export type Brand = { name: string; font: 'sans' | 'serif'; palette: keyof typeof palettes }
export type BrandSettings = Brand & { version: number }
export type Design = { brand: Brand; variant: Variant; index: number; total: number; points: string[] }

export function snapshot({ name, font, palette }: Brand): Brand {
  return { name: name.trim(), font, palette }
}

export function sameBrand(a: Brand, b: Brand) {
  return a.name.trim() === b.name.trim() && a.font === b.font && a.palette === b.palette
}

function invalid(value: string) {
  return /[<>\u0000-\u001f\u007f-\u009f\u2028\u2029\u202a-\u202e\u2066-\u2069]/.test(value) || hasReviewNotes(value)
}

export function brandProblem(brand: Brand) {
  return invalid(brand.name) || Array.from(brand.name).length > 16 ?
    '品牌名称限 16 字，请去掉尖括号、控制符或待办标记。' : ''
}

export function pointProblem(points: string[] = []) {
  if (!points.length) return ''
  if (points.length < 2 || points.length > 3 || points.some(p =>
    !p.trim() || invalid(p) || Array.from(p).length > 10)) return '请填写 2 至 3 个单行要点，每项 1 至 10 字。'
  if (new Set(points.map(p => p.trim())).size < points.length) return '知识卡片的要点不能重复。'
  return ''
}

// Pull only explicit list items from the caption. Never invent missing points.
export function suggestPoints(caption: string): string[] {
  const items = caption.replace(/[。！.!]+$/u, '').replace(/^.{1,12}[：:]/u, '')
    .replace(/(?:各占一块|各记一栏|各写一段)$/u, '').split(/[、；;｜|]/u).map(s => s.trim())
  return pointProblem(items) ? [] : items
}

export function templateFor(page: PlanPage, i: number, count: number): keyof typeof variants {
  if (page.variant && page.variant !== 'auto') return page.variant
  if (i === 0) return 'cover'
  if (i === count - 1) return 'summary'
  return page.points?.length ? 'knowledge' : 'step'
}

export function arrange(pages: PlanPage[]) {
  return pages.map((page, i): PlanPage => {
    const middle = i > 0 && i < pages.length - 1
    const points = page.points?.length ? page.points : middle ? suggestPoints(page.caption) : []
    const variant = middle && !points.length && i % 2 === 0 ? 'knowledge' : 'auto'
    return { ...page, variant, points }
  })
}

export function designFor(page: PlanPage, i: number, count: number, brand: Brand): Design | undefined {
  const variant = templateFor(page, i, count)
  if (variant === 'classic') return
  return { brand: snapshot(brand), index: i, total: count, variant,
    points: variant === 'knowledge' ? (page.points ?? []).map(s => s.trim()) : [] }
}

export function imageText(layout: Caption[]) {
  const design = layout[0]?.design
  return [design?.brand.name, ...layout.map(c => c.text), ...design?.points ?? []].filter(Boolean).join(' / ')
}

export function pageOrderChanged(images: Cover[]) {
  return images.some(({ layout }, i) => {
    const design = layout?.[0]?.design
    return design && (design.index !== i || design.total !== images.length)
  })
}
