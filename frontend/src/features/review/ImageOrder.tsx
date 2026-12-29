import { useState } from 'react'
import { ArrowLeft, ArrowRight, Check, GalleryHorizontal, GripVertical } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { covers, coverUrl } from './coverApi'
import type { Card, Manuscript } from './api'

type Props = {
  product: number
  card: Card
  position: number
  close: () => void
  saved: (data: Manuscript, position: number) => void
}

// The draft order refers to positions in the saved revision, not positions after each move.
export function ImageOrder({ product, card, position, close, saved }: Props) {
  const [order, arrange] = useState(() => Array.from({ length: card.image_count }, (_, i) => i + 1))
  const [selected, select] = useState(position)
  const [dragging, drag] = useState<number>()
  const [hover, over] = useState<number>()
  const [busy, saving] = useState(false)
  const [error, warn] = useState('')
  const changed = order.some((n, i) => n !== i + 1)
  const index = order.indexOf(selected)
  const src = (n: number) => coverUrl(product, card.id, card.revision, n)

  function move(n: number, to: number) {
    if (busy || to < 0 || to >= order.length) return
    const copy = order.filter(v => v !== n)
    copy.splice(to, 0, n)
    arrange(copy)
    select(n)
    warn('')
  }

  async function submit() {
    if (busy || !changed) return
    saving(true)
    try { saved(await covers.reorder(product, card, order), index + 1) }
    catch (err) { warn((err as Error).message) }
    finally { saving(false) }
  }

  return <Dialog title="调整图片顺序" close={close} busy={busy}>
    <div className="image-order">
      <p className="muted">第一张用作封面。可拖动图片，或选中后使用下方按钮移动。</p>
      <div className="order-grid">
        {order.map((n, i) => <button key={n} disabled={busy} aria-pressed={n === selected}
          data-hover={hover === i} draggable={!busy} onClick={() => select(n)}
          aria-label={'选中原第 ' + n + ' 张，现排第 ' + (i + 1) + ' 张'}
          onDragStart={e => {
            e.dataTransfer.effectAllowed = 'move'
            e.dataTransfer.setData('text/plain', String(n))
            drag(n)
          }}
          onDragOver={e => { if (dragging) { e.preventDefault(); over(i) } }}
          onDrop={e => { e.preventDefault(); if (dragging) move(dragging, i) }}
          onDragEnd={() => { drag(undefined); over(undefined) }}>
          <img src={src(n)} alt="" draggable={false} />
          <span><GripVertical />{i === 0 ? '01 · 封面' : '0' + (i + 1)}{n === selected && <Check />}</span>
        </button>)}
      </div>
      <div className="order-tools">
        <strong aria-live="polite">第 {index + 1} / {order.length} 张</strong>
        <button className="button small" disabled={busy || index === 0} onClick={() => move(selected, 0)}>
          <GalleryHorizontal />设为封面</button>
        <button className="button small" disabled={busy || index === 0} onClick={() => move(selected, index - 1)}>
          <ArrowLeft />前移</button>
        <button className="button small" disabled={busy || index === order.length - 1} onClick={() => move(selected, index + 1)}>
          后移<ArrowRight /></button>
      </div>
      <small>保存会生成新版草稿，需要重新审核。历史版本和已登记的图片顺序保持不变。</small>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="form-actions">
        <button className="button" disabled={busy} onClick={close}>取消</button>
        <button className="button primary" disabled={busy || !changed} onClick={submit}><Check />保存顺序</button>
      </div>
    </div>
  </Dialog>
}
