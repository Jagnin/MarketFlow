import { useLayoutEffect, useRef, useState } from 'react'
import { ArrowLeft, Check, ZoomIn, ZoomOut } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { fileSize } from '../../shared/api'
import type { Card, Manuscript } from '../review/api'
import { MAX_IMAGES } from '../review/coverApi'
import { imageName } from '../review/ImageStrip'
import { AssetBrowser } from './AssetBrowser'
import { assets, assetUrl, type Asset } from './api'
import '../../styles/asset-picker.css'

type Props = {
  product: number
  card: Card
  position: number
  disabled: boolean
  close: () => void
  saved: (data: Manuscript, position: number) => void
}

export function AssetPicker({ product, card, position, disabled, close, saved }: Props) {
  const [item, select] = useState<Asset>()
  const [busy, saving] = useState(false)
  const [error, warn] = useState('')
  const [revision, refresh] = useState(0)
  const [append, add] = useState(false)
  const [preview, load] = useState<'loading' | 'ready' | 'failed'>('loading')
  const [zoom, enlarge] = useState(false)
  const previous = useRef<HTMLElement | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const count = card.image_count
  const gallery = card.channel === '小红书'
  const canAppend = gallery && count > 0 && count < MAX_IMAGES
  const target = canAppend && append ? count + 1 : position
  const replaceLabel = '替换' + (gallery ? imageName(position) : '当前配图')

  useLayoutEffect(() => {
    if (item) heading.current?.focus()
    else previous.current?.focus()
  }, [item])

  function choose(next: Asset) {
    previous.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    load('loading')
    enlarge(false)
    select(next)
  }

  function back() {
    if (error || preview === 'failed') refresh(n => n + 1)
    select(undefined)
    warn('')
  }

  async function confirm() {
    if (busy || disabled || !item || preview !== 'ready') return
    saving(true)
    warn('')
    try {
      saved(await assets.reuse(product, card, item, target), target)
    } catch (err) {
      warn((err as Error).message)
    } finally {
      saving(false)
    }
  }

  return <Dialog title="从素材库选择" close={close} busy={busy}>
    <div className="asset-picker" aria-busy={busy}>
      <div hidden={!!item}>
        <p className="muted">仅显示当前项目的素材。选择一张图片，预览并确认后才会修改稿件。</p>
        <AssetBrowser product={product} select={choose} revision={revision} />
      </div>
      {item && <div className="asset-pick-preview">
        <button className={'proof-zoom' + (zoom ? ' expanded' : '')} disabled={busy || preview !== 'ready'}
          aria-label={zoom ? '缩小预览' : '放大预览'} onClick={() => enlarge(!zoom)}>
          <img src={assetUrl(product, item)} alt="待采用的素材预览"
            onLoad={() => load('ready')} onError={() => load('failed')} />
          {zoom ? <ZoomOut /> : <ZoomIn />}
        </button>
        <div className="asset-pick-details">
          <div>
            <h3 ref={heading} tabIndex={-1}>{item.name}</h3>
            <small>{item.width} × {item.height} · {fileSize(item.size)} ·
              {item.origin === 'local' ? ' 本地 AI 生成' : ' 本机导入'}{item.typeset && ' · 已排版'}</small>
          </div>
          <div className="asset-pick-target">
            <small>稿件 #{card.id} · v{card.revision} · {card.channel}</small>
            {canAppend ? <div className="segmented" role="group" aria-label="采用位置">
              <button disabled={busy} aria-pressed={!append} onClick={() => add(false)}>{replaceLabel}</button>
              <button disabled={busy} aria-pressed={append} onClick={() => add(true)}>
                追加为第 {count + 1} 张</button>
            </div> : <strong>{count ? replaceLabel : gallery ? '设为封面' : '添加为稿件配图'}</strong>}
            {gallery && count === MAX_IMAGES && <small>已达 {MAX_IMAGES} 张上限，只能替换。</small>}
          </div>
          <p>请核对画面、文字、页码和使用权。</p>
          <p className="source-change">采用后生成新版草稿，需要重新审核。原版本和配图仍保留在历史记录中。</p>
        </div>
      </div>}
      {preview === 'loading' && item && <p className="muted" role="status">正在读取图片…</p>}
      {preview === 'failed' && item && <p className="error" role="alert">图片加载失败，请返回素材列表重新选择。</p>}
      {disabled && <p className="error" role="alert">当前稿件暂时无法采用素材，请核对稿件版本与任务状态。</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="form-actions">
        {item && <button className="setup-link" disabled={busy} onClick={back}>
          <ArrowLeft />返回素材列表</button>}
        <button className="button" disabled={busy} onClick={close}>取消</button>
        {item && <button className="button primary" disabled={disabled || busy || preview !== 'ready'}
          onClick={confirm}><Check />{busy ? '保存中…' : '确认采用'}</button>}
      </div>
    </div>
  </Dialog>
}
