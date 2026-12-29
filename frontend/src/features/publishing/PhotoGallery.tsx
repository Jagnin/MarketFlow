import { useEffect } from 'react'
import { ChevronLeft, ChevronRight, Maximize2 } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { coverUrl } from '../review/coverApi'
import type { Item } from './api'

type Props = {
  product: number
  item: Item
  position: number
  select: (position: number) => void
  zoom: (open: boolean) => void
}

function label(position: number, count: number) {
  return (position === 1 ? '封面 · ' : '') + position + ' / ' + count
}

export function PhotoGallery({ product, item, position, select, zoom, alt }: Props & { alt: string }) {
  const count = item.image_count
  const src = (n: number) => coverUrl(product, item.id, item.revision, n)
  return <div className="pub-gallery">
    <button className="pub-cover" onClick={() => zoom(true)} aria-haspopup="dialog"
      aria-label={count > 1 ? '查看第 ' + position + ' 张大图' : '查看封面大图'}>
      <img key={position} src={src(position)} alt={alt} />
      {count > 1 && <span>{label(position, count)}</span>}
      <Maximize2 />
    </button>
    {count > 1 && <div className="pub-filmstrip" role="group" aria-label="按发布顺序查看配图">
      {Array.from({ length: count }, (_, i) => i + 1).map(n =>
        <button key={n} aria-label={'查看第 ' + n + ' 张配图'} aria-pressed={position === n}
          title={n === 1 ? '封面' : '第 ' + n + ' 张'} onClick={() => select(n)}>
          <img src={src(n)} alt="" /><span>{n}</span>
        </button>)}
    </div>}
  </div>
}

export function PhotoZoom({ product, item, position, select, zoom }: Props) {
  const count = item.image_count
  useEffect(() => {
    function step(e: KeyboardEvent) {
      if (e.key === 'ArrowLeft' && position > 1) select(position - 1)
      if (e.key === 'ArrowRight' && position < count) select(position + 1)
    }
    window.addEventListener('keydown', step)
    return () => window.removeEventListener('keydown', step)
  }, [position, count, select])

  return <Dialog title={'配图预览 · v' + item.revision} close={() => zoom(false)}>
    <img className="cover-full" key={position} src={coverUrl(product, item.id, item.revision, position)} alt="发布配图大图" />
    {count > 1 && <div className="pub-flip">
      <button className="button small" disabled={position === 1} onClick={() => select(position - 1)}>
        <ChevronLeft />上一张</button>
      <span aria-live="polite">{label(position, count)}</span>
      <button className="button small" disabled={position === count} onClick={() => select(position + 1)}>
        下一张<ChevronRight /></button>
    </div>}
  </Dialog>
}
