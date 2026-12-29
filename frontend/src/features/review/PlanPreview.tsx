import { useEffect, useRef, useState } from 'react'
import { paint } from './lettering'
import { layoutFor, pageProblem } from './planDrawing'
import { brandProblem, type Design } from './brand'
import type { PlanPage } from './planApi'
import type { Shape } from './coverApi'

const sizes: Record<Shape, [number, number]> = {
  portrait: [768, 1024], square: [768, 768], wide: [1024, 576], vertical: [576, 1024],
}

function paper(shape: Shape) {
  const canvas = document.createElement('canvas')
  const [width, height] = sizes[shape]
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = '#e9efef'
  ctx.fillRect(0, 0, width, height)
  ctx.fillStyle = '#5a6f75'
  ctx.font = '500 24px "Microsoft YaHei", sans-serif'
  ctx.textAlign = 'center'
  ctx.fillText('底图预留区', width / 2, height * .52)
  return createImageBitmap(canvas)
}

// Previews use the final renderer. Typing or switching palettes never runs the image model.
export function PlanPreview({ source, page, design, shape }: {
  source?: Blob; page: PlanPage; design?: Design; shape: Shape
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [error, warn] = useState('')
  const key = JSON.stringify(design)
  useEffect(() => {
    let active = true
    const timer = window.setTimeout(async () => {
      const problem = pageProblem(page) || (design && brandProblem(design.brand))
      if (problem) { warn(problem); return }
      let bitmap: ImageBitmap | undefined
      try {
        bitmap = await (source ? createImageBitmap(source) : paper(shape))
        if (!active || !canvas.current) return
        paint(canvas.current, bitmap, layoutFor(page, bitmap.width > bitmap.height, design))
        warn('')
      } catch (err) { if (active) warn((err as Error).message) }
      finally { bitmap?.close() }
    }, 100)
    return () => { active = false; clearTimeout(timer) }
  }, [source, page, key, shape])
  return <>
    <canvas ref={canvas} hidden={!!error} aria-label="实时版式预览" />
    {error && <small className="sample-hint">{error}</small>}
  </>
}
