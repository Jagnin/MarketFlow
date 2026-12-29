import type { Snapshot } from './api'

export function hasReviewNotes(body: string) {
  return /待核对|待确认|待补充|待核实/.test(body)
}

export function missingXhsMaterials({ title, body, cover }: Snapshot) {
  const missing: string[] = []
  if (!title.trim()) missing.push('独立标题')
  if (!body.trim()) missing.push('正文')
  if (!cover) missing.push('配图')
  return missing
}
