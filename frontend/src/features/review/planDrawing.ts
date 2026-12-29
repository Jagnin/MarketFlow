import type { Caption, Snapshot } from './api'
import { hasReviewNotes } from './checks'
import { band, paint, png } from './lettering'
import type { PlanPage } from './planApi'
import { pointProblem, type Design } from './brand'
import { designBands } from './brandPaint'

export const DEFAULT_STYLE = '松绿与米白配色的水彩，细腻纸纹，柔和的自然光，简洁通透'
export type RenderedPage = { source: Blob; file: Blob; layout: Caption[] }

const length = (text: string) => Array.from(text).length

function problem(value: string, name: string, max: number) {
  if (!value.trim()) return '请填写' + name + '。'
  if (/[<>\u0000-\u001f\u007f-\u009f\u2028\u2029\u202a-\u202e\u2066-\u2069]/.test(value)) {
    return name + '请使用单行文字，去掉尖括号和控制字符。'
  }
  if (length(value) > max) return name + '最多 ' + max + ' 字。'
  if (hasReviewNotes(value)) return '请先处理' + name + '中的待办标记。'
  return ''
}

export function styleProblem(style: string) {
  return problem(style, '画面风格', 80)
}

export function pageProblem(page: PlanPage) {
  return problem(page.heading, '标题', 24) || problem(page.caption, '短句', 40) ||
    problem(page.prompt, '画面描述', 480) || pointProblem(page.points)
}

const sentenceBreak = /(?<=[。！？；!?;])(?![！？!?」』”])\s*|(?<=\.)\s+/u
const singleLine = (value: string) => value.replace(/\s+/gu, ' ').trim()

// Keep the sequence independent of page count. Adding pages can then preserve
// the edited prefix without reusing a sentence from a previously merged page.
function passages(item: Snapshot, topic: string) {
  const lines = item.body.split(/\r\n?|\n|[\u2028\u2029]/u)
    .map(line => singleLine(line).replace(/^(?:[-*+>]|\d+[.)、])\s+/, ''))
    .filter(line => line && !line.startsWith('#') && line !== item.title && line !== topic)
  return [...new Set(lines.flatMap(line => {
    // Keep short labelled passages such as "第一步，…" together when they fit.
    if (/^.{2,6}[，：:]/u.test(line) && splitCopy(line)) return [line]
    return line.split(sentenceBreak).filter(sentence => sentence && !sentence.startsWith('#'))
  }))]
}

function splitCopy(text: string) {
  // Preserve question marks and avoid splitting times, URLs and digit groups.
  for (const match of text.matchAll(/[，：。！？；!?;]|[,:](?![\d/])/gu)) {
    const end = match.index + 1
    const heading = text.slice(0, end).replace(/[，,：:。；;]$/, '').trim()
    const caption = text.slice(end).trim()
    if (length(heading) > 24) break
    if (length(heading) >= 2 && caption && length(caption) <= 40) return { heading, caption }
  }
}

function innerCopy(text: string | undefined, index: number) {
  const fallback = '要点 ' + String(index).padStart(2, '0')
  if (!text) return { heading: fallback, caption: '【待补充】请从原稿提炼一句话' }
  // Never silently cut off a qualification or a negation to fit the text area.
  const pair = splitCopy(text)
  if (pair) return pair
  return { heading: fallback, caption: length(text) <= 40 ? text : '【待补充】请精简原稿中的长句' }
}

const shots = [
  '选择最有代表性的物件作特写，轮廓鲜明',
  '用窗边的开阔环境交代使用场景',
  '俯拍使用中的物品，表现摆放顺序',
  '从侧面近看主要工具，突出材质与光影',
  '用前后景对比表现准备过程',
  '从使用者视角展现操作细节',
  '用低视角突出物件的空间关系',
  '近距离描绘完成后的成果，以绿植作点缀',
  '用收拾整齐的物品表现结束时刻',
]

// Use keywords instead of asking the image model to reproduce the copy.
function scene(title: string, detail: string, index: number) {
  const words = new Intl.Segmenter('zh-CN', { granularity: 'word' })
  const terms = new Set<string>()
  for (const text of [title, detail]) {
    if (hasReviewNotes(text)) continue
    const limit = detail && text === title ? 2 : 5
    for (const { segment, isWordLike } of words.segment(text.slice(0, 300))) {
      if (!isWordLike || segment.length < 2 || segment.length > 16 ||
        /^(可以|如何|一个|使用|已经|自己|我们|记得|需要|没有|这样|然后|也能|这个|打开|不好|一份)$|[和与的]$/.test(segment)) continue
      terms.add(segment)
      if (terms.size >= limit) break
    }
  }
  const subject = [...terms].join('、') || '日常生活'
  return '用具体物件表现' + subject + '。' + shots[index]
}

// Keep style outside the editable scene so changing it updates every drawing.
export function localPlan(item: Snapshot, topic: string, count: number): PlanPage[] {
  const total = Math.max(1, Math.min(9, Math.trunc(count) || 1))
  const theme = singleLine(topic)
  const title = singleLine(item.title) || theme
  const parts = passages(item, topic)
  const pair = length(title) > 24 ? splitCopy(title) : undefined
  const heading = pair?.heading || [title, theme].find(text => text && length(text) <= 24)
    || '【待补充】请精简封面标题'
  const audience = singleLine(item.audience)
  const caption = pair?.caption || [title, theme, audience && '写给' + audience]
    .find(text => text && text !== heading && length(text) <= 40) || '【待补充】请填写封面短句'
  return Array.from({ length: total }, (_, index) => {
    if (!index) return { heading, caption, prompt: scene(title, '', 0) }
    const text = parts[index - 1]
    return { ...innerCopy(text, index), prompt: scene(title, text || '', index) }
  })
}

export function resizePlan(item: Snapshot, topic: string, pages: PlanPage[], count: number) {
  if (count <= pages.length) return pages.slice(0, count)
  const template = localPlan(item, topic, count)
  // Don't guess which facts are missing after an author or a model has rewritten the outline.
  const custom = pages.some((page, i) => page.heading !== template[i].heading || page.caption !== template[i].caption)
  const additions = template.slice(pages.length).map((page, i) => custom ? {
    heading: '要点 ' + String(pages.length + i).padStart(2, '0'),
    caption: '【待补充】请从原稿提炼新的要点',
    prompt: '【待补充】请描述这一页的画面',
  } : page)
  return [...pages, ...additions]
}

export function drawPrompt(page: PlanPage, style: string, index: number) {
  if (styleProblem(style) || problem(page.prompt, '画面描述', 480)) return ''
  // 80 style + 480 scene + 34 fixed characters fit the 600-character endpoint.
  return style.trim() + (index === 0 ? '。封面插画，' : '。内页插画，') +
    page.prompt.trim() + '。主体居中，上下各留白两成，禁止文字、数字、标志和水印。'
}

export function layoutFor(page: PlanPage, wide: boolean, design?: Design): Caption[] {
  const [top, bottom] = design ? designBands(design.variant, wide) : wide ? [20, 19] : [18, 16]
  return [
    { ...band(0, top), theme: 'paper', text: page.heading.trim(), design },
    { ...band(100 - bottom, bottom), theme: 'pine', text: page.caption.trim() },
  ]
}

export async function renderPage(source: Blob, page: PlanPage, index: number, design?: Design): Promise<RenderedPage> {
  const prefix = '第 ' + (index + 1) + ' 张 · '
  const error = pageProblem(page)
  if (error) throw new Error(prefix + error)
  const image = await createImageBitmap(source).catch(() => {
    throw new Error(prefix + '无法读取底图，请重新生成。')
  })
  try {
    const layout = layoutFor(page, image.width > image.height, design)
    const canvas = document.createElement('canvas')
    paint(canvas, image, layout)
    return { source, file: await png(canvas), layout }
  } catch (err) {
    throw new Error(prefix + (err as Error).message)
  } finally {
    image.close()
  }
}
