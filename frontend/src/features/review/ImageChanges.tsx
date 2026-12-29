import { useState } from 'react'
import { ZoomIn, ZoomOut } from 'lucide-react'
import type { Snapshot } from './api'
import { imageText } from './brand'
import { coverUrl } from './coverApi'
import { imageName } from './ImageStrip'

type Props = { product: number; id: number; before: Snapshot; current: Snapshot }

// Match unchanged positions first. A reused image can appear more than once.
function matchImages(previous: Snapshot, current: Snapshot) {
  const free = new Set(previous.images.map((_, i) => i))
  const from = current.images.map((img, i) => {
    if (img.image_key && previous.images[i]?.image_key === img.image_key) {
      free.delete(i)
      return i
    }
    return -1
  })
  current.images.forEach((img, i) => {
    if (from[i] !== -1 || !img.image_key) return
    const index = [...free].find(j => previous.images[j].image_key === img.image_key)
    if (index !== undefined) {
      free.delete(index)
      from[i] = index
    }
  })
  return from
}

export function ImageChanges({ product, id, before, current }: Props) {
  const [expanded, expand] = useState<number>()
  const from = matchImages(before, current)
  const count = Math.max(before.images.length, current.images.length)
  return <div className="compare-images">
    {Array.from({ length: count }, (_, i) => {
      const index = i + 1
      const zoom = expanded === index
      const old = before.images[i], next = current.images[i]
      const status = !next ? '此位置已移除' : from[i] === i ? '未变' : from[i] >= 0
        ? '来自原' + imageName(from[i] + 1) : old ? '更换配图' : '新增位置'
      return <article className="compare-image" key={i}>
        <div className="compare-label">
          <strong>{imageName(index)}</strong>
          <span className={from[i] === i ? 'muted' : 'pill'}>{status}</span>
          <button className="button small" aria-pressed={zoom} onClick={() => expand(zoom ? undefined : index)}>
            {zoom ? <ZoomOut /> : <ZoomIn />}{zoom ? '缩小' : '放大'}
          </button>
        </div>
        <div className="compare-pair">
          {[before, current].map(item => {
            const image = item.images[i]
            const label = 'v' + item.revision + ' · ' + imageName(index)
            return <div className="compare-photo" key={item.revision}>
              <small>{label}</small>
              {image ? <>
                <img className={zoom ? 'expanded' : ''} loading="lazy" alt={label}
                  src={coverUrl(product, id, item.revision, index)} />
                {image.layout && <p>{imageText(image.layout)}</p>}
              </> : <div className="muted">此版无该图</div>}
            </div>
          })}
        </div>
      </article>
    })}
  </div>
}
