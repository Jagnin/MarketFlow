import { useCallback, useState } from 'react'
import { Copy, Download, ImageDown, Send } from 'lucide-react'
import { AsyncView } from '../../shared/AsyncView'
import { review, type Card, type Snapshot } from '../review/api'
import { covers, download } from '../review/coverApi'
import { PhotoGallery, PhotoZoom } from './PhotoGallery'
import { XhsAssistant, type AssistantActions } from './XhsAssistant'
import type { Item } from './api'

type Props = {
  product: number
  item: Item
  confirm?: () => void
  busy: boolean
  done?: () => void
  assistant?: AssistantActions
}

export function Preview(props: Props) {
  const { product, item } = props
  const load = useCallback((signal: AbortSignal) => review.get(product, item.id, signal), [product, item.id])
  return <AsyncView load={load}>{data => {
    const snapshot = data.history.find(v => v.revision === item.revision)
    const current = data.card.status === 'approved' && data.card.revision === item.revision &&
      data.card.event_id === item.event_id
    if (!snapshot || (!current && !item.record)) return <p className="error" role="alert">
      当前版本已变化，请刷新发布中心后重新核对。</p>
    return <Content {...props} snapshot={snapshot} approved={current ? data.card : undefined} />
  }}</AsyncView>
}

function Content({ product, item, snapshot, approved, confirm, busy, done, assistant }: Props & {
  snapshot: Snapshot; approved?: Card
}) {
  const [zoom, show] = useState(false)
  const [working, work] = useState(false)
  const [notice, notify] = useState('')
  const [error, warn] = useState('')
  const [position, select] = useState(1)
  const gallery = { product, item, position, select, zoom: show }
  const disabled = busy || working

  async function take(action: 'copy' | 'file' | 'image') {
    if (disabled || !approved) return
    work(true)
    warn('')
    notify('')
    try {
      if (action === 'image') {
        notify('已请求下载 ' + await covers.export(product, approved, position))
      } else {
        const result = await review.export(product, approved)
        if (action === 'file') {
          download(new Blob([result.content], { type: 'text/plain;charset=utf-8' }), result.filename)
          notify('已请求下载 ' + result.filename)
        } else {
          try { await navigator.clipboard.writeText(result.content) }
          catch { throw new Error('浏览器未允许复制，请使用「导出文案」。') }
          notify('已复制批准版文案。')
        }
      }
    } catch (err) { warn((err as Error).message) }
    finally { work(false) }
  }

  return <>
    <div className={'pub-preview' + (item.has_cover ? ' with-art' : '')}>
      {item.has_cover && <PhotoGallery {...gallery} alt="发布配图" />}
      <div className="pub-copy">
        {snapshot.title && <h3>{snapshot.title}</h3>}
        <div>{snapshot.body}</div>
        {!item.has_cover && <small>此版本未附配图</small>}
      </div>
    </div>
    {snapshot.number !== snapshot.latest && <p className="source-change">
      本版依据资料 v{snapshot.number}，最新资料为 v{snapshot.latest}。请核对是否仍然适用。</p>}
    {!approved && <small>这是当时的版本。只有最新批准版支持复制和导出。</small>}
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="success" role="status">{notice}</p>}
    {assistant && approved && <XhsAssistant actions={assistant} product={product} approved={approved}
      snapshot={snapshot} item={item} disabled={disabled} position={position} select={select} />}
    <div className="pub-actions">
      {approved && <>
        <button className="button small" onClick={() => take('copy')} disabled={disabled}><Copy />复制文案</button>
        <button className="button small" onClick={() => take('file')} disabled={disabled}><Download />导出文案</button>
        {item.has_cover && <button className="button small" onClick={() => take('image')} disabled={disabled}>
          <ImageDown />{item.image_count > 1 ? '下载第 ' + position + ' 张' : '下载配图'}</button>}
      </>}
      {done ? <button className="button small primary" onClick={done}>返回记录</button> :
        <button className={assistant ? 'button small' : 'button small primary'} disabled={!confirm || disabled || !approved} onClick={confirm}>
          <Send />模拟发布</button>}
    </div>
    {zoom && <PhotoZoom {...gallery} />}
  </>
}
