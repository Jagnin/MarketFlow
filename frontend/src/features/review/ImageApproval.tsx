import { imageText, pageOrderChanged } from './brand'
import { useState } from 'react'
import { Check, CircleCheck, RotateCcw, ZoomIn, ZoomOut } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import type { Card, Snapshot } from './api'
import { coverUrl } from './coverApi'
import { ImageStrip, imageName } from './ImageStrip'
import { hasReviewNotes } from './checks'

type Props = {
  product: number
  card: Card
  item: Snapshot
  busy: boolean
  close: () => void
  approve: (positions: number[]) => void
  reject: (position: number) => void
}

export function ImageApproval({ product, card, item, busy, close, approve, reject }: Props) {
  const [checked, record] = useState<number[]>([])
  const [position, select] = useState(1)
  const [loaded, ready] = useState(false)
  const [failed, fail] = useState(false)
  const [zoom, enlarge] = useState(false)
  const count = item.images.length
  const image = item.images[position - 1]
  const done = checked.includes(position)
  const complete = checked.length === count

  function choose(n: number) {
    if (n === position || busy) return
    ready(false)
    fail(false)
    enlarge(false)
    select(n)
  }

  function toggle() {
    if (busy || !loaded) return
    if (done) return record(checked.filter(n => n !== position))
    const next = [...checked, position]
    record(next)
    // Wrap around if the reviewer started from a thumbnail in the middle.
    for (let i = 0; i < count - 1; ++i) {
      const n = (position + i) % count + 1
      if (!next.includes(n)) { choose(n); break }
    }
  }

  return <Dialog title="逐张审核配图" close={close} busy={busy}>
    <div className="image-approval">
      <div className="gallery-proof">
        <div className="proof-pictures">
          <button className={'proof-zoom' + (zoom ? ' expanded' : '')} onClick={() => enlarge(!zoom)}
            aria-label={zoom ? '缩小预览' : '放大预览'} disabled={!loaded} key={position}>
            <img alt={'待审核的第 ' + position + ' 张配图'} src={coverUrl(product, card.id, card.revision, position)}
              onLoad={() => ready(true)} onError={() => { ready(false); fail(true) }} />
            {zoom ? <ZoomOut /> : <ZoomIn />}
          </button>
          <ImageStrip product={product} id={card.id} revision={card.revision} count={count} selected={position}
            choose={choose} checked={checked} disabled={busy} />
        </div>
        <div className="proof-details">
          <div>
            <small>小红书 · 稿件 #{card.id} · v{card.revision}</small>
            <h3>{item.title || card.topic}</h3>
          </div>
          <div className="proof-progress">
            <div className="writing-row"><strong>配图核对</strong>
              <span aria-live="polite">已确认 {checked.length} / {count} 张</span></div>
            <progress max={count} value={checked.length} aria-label="已确认图片数" />
          </div>
          <div>
            <div className="writing-row">
              <strong>{imageName(position)}{position === 1 && ' · 第 1 张'}</strong>
              <small>{image.width} × {image.height} · {image.origin === 'local' ? '本地 AI' : '本机导入'}</small>
            </div>
            {image.layout && <p className="caption-text">图中文字 · {imageText(image.layout)}</p>}
          </div>
          {pageOrderChanged(item.images) && <p className="source-change">图中页码与当前排列可能不符，请逐张检查。</p>}
          <p>请核对图片顺序、画面与正文是否相符，检查错字、使用权、隐私和 AI 标注要求。</p>
          {failed && <p className="error" role="alert">图片加载失败，请关闭窗口后重试。</p>}
          <button className={done ? 'button' : 'button primary'} disabled={busy || !loaded} onClick={toggle}>
            {done ? <><RotateCcw />撤销第 {position} 张确认</> : <><CircleCheck />确认第 {position} 张</>}
          </button>
          <button className="setup-link" disabled={busy} onClick={() => reject(position)}>这张有问题，退回稿件</button>
        </div>
      </div>
      {item.latest !== item.number && <p className="source-change">本版仍引用旧资料 v{item.number}，最新为 v{item.latest}。</p>}
      {hasReviewNotes(item.body) && <p className="source-change">正文仍有待核对标记。</p>}
      <div className="proof-end">
        <small>确认批准将同时认可正文、来源和全部配图。不会自动发布。</small>
        <button className="button" disabled={busy} onClick={close}>取消</button>
        <button className="button primary" disabled={!complete || busy || !loaded} onClick={() => approve(checked)}>
          <Check />确认批准</button>
      </div>
    </div>
  </Dialog>
}
