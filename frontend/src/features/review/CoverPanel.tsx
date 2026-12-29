import { imageText, pageOrderChanged } from './brand'
import { useCallback, useContext, useState } from 'react'
import { ArrowLeftRight, Download, FolderOpen, Image as ImageIcon, ImagePlus, Images, Plus, Sparkles, Type, ZoomIn } from 'lucide-react'
import { AsyncView } from '../../shared/AsyncView'
import { Dialog } from '../../shared/Dialog'
import { fileSize } from '../../shared/api'
import { AssetPicker } from '../assets/AssetPicker'
import { active } from '../jobs/api'
import { CurrentJobs } from '../jobs/useJobs'
import { BatchStudio } from './BatchStudio'
import { CaptionEditor } from './CaptionEditor'
import { covers, coverUrl, MAX_IMAGES } from './coverApi'
import { CoverStudio } from './CoverStudio'
import { discard, forCard, useDrawing } from './drawing'
import { PlanStudio } from './PlanStudio'
import { ImageOrder } from './ImageOrder'
import { ImageStrip, imageName } from './ImageStrip'
import type { Card, Manuscript, Snapshot } from './api'

type Props = {
  product: number
  card: Card
  item: Snapshot
  disabled: boolean
  guard: (value: boolean) => void
  saved: (data: Manuscript) => void
}

type Modal = 'plan' | 'studio' | 'append' | 'batch' | 'order' | 'view' | 'remove' | 'edit' | 'restore' | 'assets'

export function CoverPanel({ product, card, item, disabled, guard, saved }: Props) {
  const [modal, show] = useState<Modal>()
  const [busy, setBusy] = useState(false)
  const [error, warn] = useState('')
  const [notice, notify] = useState('')
  const [selected, choose] = useState(1)
  const count = item.images.length
  const position = Math.max(1, Math.min(selected, count))
  const multi = count > 1
  const gallery = item.channel === '小红书'
  const job = useDrawing()
  const mine = forCard(job, product, card)
  const stale = job?.product === product && job.id === card.id && !mine
  const target = mine?.position ?? (modal === 'append' ? count + 1 : position)
  const action = mine?.state === 'ready' ? '查看生成结果' : mine ? '查看绘图任务' :
    multi ? '替换这张' : count ? '更换配图' : '添加配图'
  const image = item.images[position - 1]
  const src = coverUrl(product, card.id, item.revision, position)
  const locked = disabled || busy
  const tasks = useContext(CurrentJobs)
  const generating = tasks?.items?.some(task => task.product_id === product && task.run_id === card.id
    && task.revision === card.revision && (task.kind === 'image' || task.kind === 'plan') && active(task))
  const pickerLocked = locked || item.revision !== card.revision || !!generating
    || mine?.state === 'drawing' || mine?.state === 'ready'
  const load = useCallback((signal: AbortSignal) =>
    covers.original(product, card, signal, position), [product, card, position])

  function close() {
    show(undefined)
    warn('')
    notify('')
  }

  function apply(data: Manuscript, next = position) {
    choose(Math.max(1, Math.min(next, data.card.image_count)))
    saved(data)
    close()
  }

  async function confirmChange() {
    setBusy(true)
    try {
      apply(await (modal === 'restore' ? covers.restore : covers.remove)(product, card, position))
    } catch (err) { warn((err as Error).message) }
    finally { setBusy(false) }
  }

  async function download() {
    setBusy(true)
    warn('')
    notify('')
    try { notify('已请求下载 ' + await covers.export(product, card, position)) }
    catch (err) { warn((err as Error).message) }
    finally { setBusy(false) }
  }

  return <section className="cover-panel" aria-label="稿件配图">
    <div className="writing-row gallery-heading">
      <h3><ImageIcon />稿件配图{gallery && <small>{count} / {MAX_IMAGES}</small>}</h3>
      <div className="desk-buttons">
        {gallery && !mine && <button className="button small primary" disabled={locked}
          onClick={() => show('plan')}><Sparkles />AI 图文策划</button>}
        {gallery && count < MAX_IMAGES && !mine && <>
          <button className="button small" disabled={locked} onClick={() => show('batch')}><Images />批量制图</button>
          {count > 0 && <button className="button small" disabled={locked} onClick={() => show('append')}>
            <Plus />追加配图</button>}
        </>}
        {(!image || mine) && <button className="button small" disabled={locked} onClick={() => show('studio')}>
          <ImagePlus />{action}</button>}
        <button className="button small" disabled={pickerLocked} onClick={() => show('assets')}>
          <FolderOpen />从素材库选择</button>
      </div>
    </div>
    {pageOrderChanged(item.images) && <p className="source-change">图片顺序或张数已变，请核对图中页码。可用「AI 图文策划」重新排版。</p>}
    {generating && !mine && <small role="status">本版有后台任务正在生成内容，完成后可从素材库选择配图。</small>}
    {stale && <p className="source-change">
      绘图时使用的是旧稿 v{job.revision}，结果不能应用于本版。
      {job.state !== 'drawing' && <button className="setup-link" onClick={() => discard(job)}>清除旧预览</button>}
    </p>}
    {mine && <p className={mine.error ? 'error' : 'success'} role="status">
      {gallery && imageName(target) + ' · '}
      {mine.state === 'drawing' ? '正在本机绘图。可以切换页面，请不要刷新标签页。' :
        mine.error || '配图预览已生成，等待你确认采用。'}
    </p>}
    {image ? <>
      {multi && <ImageStrip product={product} id={card.id} revision={item.revision} count={count}
        selected={position} choose={n => { choose(n); warn(''); notify('') }} disabled={locked} />}
      <button className="cover-zoom" aria-label="查看大图" onClick={() => show('view')}>
        <img key={src} src={src} alt="当前稿件配图" /><ZoomIn />
      </button>
      <div className="writing-row gallery-heading">
        <small>{multi && imageName(position) + ' · '}{image.origin === 'local' ? '本地 AI 生成' : '本机导入'}
          {' · '}{image.width} × {image.height} · {fileSize(image.size)}</small>
        {multi && <button className="button small" disabled={locked} onClick={() => show('order')}>
          <ArrowLeftRight />调整顺序</button>}
      </div>
      {image.layout && <p className="caption-text">{imageName(position)}文字 · {imageText(image.layout)}</p>}
      <div className="gallery-tools">
        <button className="button small" disabled={locked} onClick={() => show('edit')}><Type />校正文字</button>
        {!mine && <button className="button small" disabled={locked} onClick={() => show('studio')}>
          <ImagePlus />{action}</button>}
        {multi && card.status === 'approved' && <button className="button small" disabled={locked} onClick={download}>
          <Download />导出这张</button>}
        {image.layout && <button className="setup-link" disabled={locked} onClick={() => show('restore')}>恢复底图</button>}
        <button className="setup-link" disabled={locked} onClick={() => show('remove')}>移除</button>
      </div>
      {notice && <p className="success" role="status">{notice}</p>}
      {!modal && error && <p className="error" role="alert">{error}</p>}
    </> : <small>{gallery ? '第一张用作封面。可逐张添加，也可批量生成或导入。' : '可用本机 AI 绘图，也可以导入已有图片。'}</small>}

    {modal === 'assets' && <AssetPicker product={product} card={card} position={position}
      disabled={pickerLocked} close={close} saved={apply} />}
    {(modal === 'studio' || modal === 'append') && <CoverStudio product={product} card={card} position={target}
      close={close} saved={data => apply(data, target)} />}
    {modal === 'plan' && <PlanStudio product={product} card={card} item={item} close={close} guard={guard}
      saved={data => apply(data, 1)} />}
    {modal === 'batch' && <BatchStudio product={product} card={card} item={item} close={close}
      saved={data => apply(data, count + 1)} />}
    {modal === 'order' && <ImageOrder product={product} card={card} position={position} close={close} saved={apply} />}
    {modal === 'view' && <Dialog title={imageName(position) + '预览 · 稿件 v' + item.revision} close={close}>
      <img className="cover-full" src={src} alt="稿件配图大图" />
    </Dialog>}
    {modal === 'edit' && image && <Dialog title="校正文字" close={close} busy={busy}>
      <AsyncView load={load}>{original => <CaptionEditor product={product} card={card} image={original}
        position={position} existing={image.layout} busy={busy} work={setBusy} back={close} saved={apply} />}</AsyncView>
    </Dialog>}
    {(modal === 'remove' || modal === 'restore') && <Dialog
      title={modal === 'restore' ? '恢复底图' : '移除本版配图'} close={close} busy={busy}>
      <p>{modal === 'restore' ? '恢复' + imageName(position) + '的底图会撤去排版，原图里的错字也会重新出现。' :
        multi ? '将移除第 ' + position + ' 张配图。' + (position === 1 ? '下一张将成为封面。' : '') : '将移除本版配图。'}
        操作后生成新版草稿，需要重新审核。旧版及其配图仍保留在历史记录里。</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="form-actions">
        <button className="button" disabled={busy} onClick={close}>取消</button>
        <button className="button primary" disabled={busy} onClick={confirmChange}>{modal === 'restore' ? '确认恢复' : '确认移除'}</button>
      </div>
    </Dialog>}
  </section>
}
