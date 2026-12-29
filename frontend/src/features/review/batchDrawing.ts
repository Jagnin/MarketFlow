import type { Snapshot } from './api'
import type { Shape } from './coverApi'

const shots = [
  '以一件最有代表性的物品为主体，画面简洁，有清晰的视觉中心',
  '用开阔的环境交代使用场景，远处有柔和的窗光',
  '俯拍正在使用的物件，突出关键步骤和摆放顺序',
  '从侧面近看主要工具，突出材质与光影',
  '用前后景对比表现准备过程，主体轮廓分明',
  '从使用者的视角展现操作细节，背景保持简洁',
  '用低视角表现工作环境，突出物件的空间关系',
  '近距离描绘完成后的成果，以少量绿植作点缀',
  '以收拾整齐的物品表现结束时刻，光线温暖柔和',
]

// Extract visual cues locally. The full manuscript is never sent to a writing model.
function cues(text: string) {
  const words = new Intl.Segmenter('zh-CN', { granularity: 'word' }).segment(text.slice(0, 300))
  const terms = new Set<string>()
  for (const { segment, isWordLike } of words) {
    if (!isWordLike || segment.length < 2 || segment.length > 16 ||
      /^(使用|可以|一个|我们|你们|怎么|如何|这个|这样|如果|需要|还是|也能|已经|关于|没有|不好|记得|只要|打开|进行|然后|之前|以后)$/.test(segment)) continue
    terms.add(segment)
    if (terms.size === 4) break
  }
  return [...terms]
}

export type Frame = {
  prompt: string
  preview?: { prompt: string; shape: Shape; image: Blob }
}

export function planFrames(item: Snapshot, topic: string, remaining: number): Frame[] {
  const theme = cues(item.title || topic)
  if (!theme.length) theme.push('日常生活中的物件')
  const paragraphs = item.body.split(/\n+/).map(line => line.trim())
    .filter(line => line && !line.startsWith('#') && line !== item.title && line !== topic)
  return Array.from({ length: remaining }, (_, index) => {
    const offset = item.images.length + index
    const detail = offset && paragraphs.length ? cues(paragraphs[(offset - 1) % paragraphs.length]) : []
    const subject = [...new Set([...theme, ...detail])].join('、')
    return { prompt: '无字生活插画。用具体物件表现' + subject + '。' + shots[offset] +
      '。浅米色与松绿色，顶部四分之一留白。画面不出现文字、数字、标志或水印。' }
  })
}

export function matchingImage(frame: Frame, shape: Shape) {
  if (frame.preview?.shape === shape && frame.preview.prompt === frame.prompt.trim()) return frame.preview.image
}

export async function validateBatch(files: File[], remaining: number) {
  if (files.length > remaining) throw new Error('本次还可选择 ' + remaining + ' 张图片。')
  // Decode one at a time so a large group does not consume nine full-size bitmaps at once.
  for (const file of files) {
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
      throw new Error(file.name + ' 格式不支持，请选择 PNG、JPEG 或 WebP。')
    }
    if (file.size > 10 * 1024 * 1024) throw new Error(file.name + ' 超过 10 MiB。')
    const bitmap = await createImageBitmap(file).catch(() => { throw new Error('无法读取图片 ' + file.name) })
    const pixels = bitmap.width * bitmap.height
    bitmap.close()
    if (pixels > 16_000_000) throw new Error(file.name + ' 超过 1600 万像素。')
  }
}
