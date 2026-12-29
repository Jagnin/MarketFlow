import { useEffect, useRef, useState } from 'react'
import type { Card } from './api'
import { covers } from './coverApi'
import type { Plan } from './planApi'
import { designFor, type Brand } from './brand'
import { drawPrompt, renderPage, type RenderedPage } from './planDrawing'

type Frame = {
  art: string
  source: Blob
  result?: { text: string; page: RenderedPage }
}

// A caption change invalidates the PNG only. A prompt or aspect change invalidates the source too.
export function usePlanArt(product: number, card: Card, { pages, style, shape, brand }: Plan & { brand: Brand }) {
  const [frames, setFrames] = useState<(Frame | undefined)[]>([])
  const [drawing, focus] = useState<number>()
  const [stopping, setStopping] = useState(false)
  const stop = useRef(false)
  useEffect(() => () => { stop.current = true }, [])

  const slots = pages.map((page, i) => {
    const prompt = drawPrompt(page, style, i)
    const art = JSON.stringify([shape, prompt])
    const design = designFor(page, i, pages.length, brand)
    const text = JSON.stringify([page.heading.trim(), page.caption.trim(), design])
    const frame = frames[i]?.art === art ? frames[i] : undefined
    const ready = frame?.result?.text === text ? frame.result.page : undefined
    return { prompt, art, text, source: frame?.source, ready, design }
  })
  const ready = slots.flatMap(slot => slot.ready ? [slot.ready] : [])

  function update(index: number, frame: Frame) {
    setFrames(previous => {
      const next = previous.slice()
      next[index] = frame
      return next
    })
  }

  async function draw(select: (index: number) => void, redraw?: number, reuse = false) {
    stop.current = false
    setStopping(false)
    let i = 0
    try {
      for (; i < pages.length && !stop.current; i++) {
        const { prompt, art, text, source, ready, design } = slots[i]
        if (!reuse && (redraw === undefined ? !!ready : i !== redraw)) continue
        focus(i)
        select(i)
        const raw = reuse ? await covers.original(product, card, new AbortController().signal, i + 1) :
          source && redraw === undefined ? source : await covers.generate(product, card, prompt, shape)
        update(i, { art, source: raw })
        const page = await renderPage(raw, pages[i], i, design)
        update(i, { art, source: raw, result: { text, page } })
      }
    } catch (err) {
      throw new Error('第 ' + (i + 1) + ' 张未完成。' + (err as Error).message + ' 已完成的图片仍在本窗口内。')
    } finally {
      focus(undefined)
      setStopping(false)
    }
  }

  return {
    draw, drawing, stopping, ready,
    images: slots.map(slot => slot.ready?.file),
    sources: slots.map(slot => slot.source),
    needsArt: slots.filter(slot => !slot.source).length,
    hasPreview: frames.some(Boolean),
    pause() { stop.current = true; setStopping(true) },
    clear() { setFrames([]) },
  }
}
