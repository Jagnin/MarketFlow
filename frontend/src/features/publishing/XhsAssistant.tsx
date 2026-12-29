import { useEffect, useState } from 'react'
import {
  ArrowLeft, Check, ChevronRight, CircleCheck, Copy, ExternalLink, FileArchive, ImageDown,
  ImagePlus, Link2, PackageOpen, ShieldCheck,
} from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { review, type Card, type Snapshot } from '../review/api'
import { hasReviewNotes, missingXhsMaterials } from '../review/checks'
import { coverUrl, covers, download } from '../review/coverApi'
import { Channel } from '../review/Workbench'
import { PhotoGallery, PhotoZoom } from './PhotoGallery'
import { publishing, type Destination, type Item } from './api'

export type AssistantActions = {
  target?: Destination
  setDirty: (dirty: boolean) => void
  reviewDraft: () => void
  register: (url: string, checked: boolean) => Promise<string | undefined>
}

type Props = {
  product: number
  item: Item
  approved: Card
  snapshot: Snapshot
  actions: AssistantActions
  disabled: boolean
  position: number
  select: (position: number) => void
}

export function XhsAssistant(props: Props) {
  const [open, show] = useState(false)
  return <>
    <button className="xhs-launch" disabled={props.disabled} aria-label="小红书发布助手" aria-haspopup="dialog"
      onClick={() => show(true)}>
      <PackageOpen /><span><strong>小红书发布助手</strong><small>分开复制标题和正文 · 下载素材包 · 登记笔记链接</small></span>
      <ChevronRight />
    </button>
    {open && <Studio {...props} close={() => show(false)} />}
  </>
}

type Asset = 'title' | 'body' | 'image' | 'bundle'

function Studio({ product, approved, item, snapshot, actions, disabled, close, position, select }: Props & { close: () => void }) {
  const { target, setDirty } = actions
  const { title, body, images } = snapshot
  const [zoom, show] = useState(false)
  const selected = images[position - 1]
  const multiple = images.length > 1
  const gallery = { product, item, position, select, zoom: show }
  const [working, work] = useState(false)
  const [notice, notify] = useState('')
  const [error, warn] = useState('')
  const [registering, register] = useState(false)
  const [link, enter] = useState('')
  const [checked, check] = useState(false)
  const dirty = !!link || checked
  const busy = disabled || working
  const missing = missingXhsMaterials(snapshot)
  const ready = missing.length === 0
  const url = coverUrl(product, item.id, item.revision)
  const address = link.replace(/^https:\/\/www\.xiaohongshu\.com\//i, prefix => prefix.toLowerCase())
  const match = /^https:\/\/www\.xiaohongshu\.com\/(?:explore|discovery\/item)\/([a-fA-F0-9]{24})\/?$/.exec(address)
  const canonical = match && 'https://www.xiaohongshu.com/explore/' + match[1].toLowerCase()

  useEffect(() => {
    setDirty(dirty)
    return () => setDirty(false)
  }, [dirty, setDirty])

  function leave(next: () => void) {
    if (!busy && (!dirty || window.confirm('笔记链接还未保存，确定放弃登记？'))) next()
  }

  function switchView(next: boolean) {
    register(next)
    warn('')
    notify('')
    enter('')
    check(false)
  }

  async function take(asset: Asset) {
    if (busy) return
    work(true)
    warn('')
    notify('')
    try {
      if (asset === 'bundle') {
        download(await publishing.bundle(product, item), 'marketflow-xhs-' + item.id + '-v' + item.revision + '.zip')
        notify('已请求下载素材包，内含标题、正文和 ' + images.length + ' 张配图。')
      } else if (asset === 'image') {
        notify('已请求下载 ' + await covers.export(product, approved, position))
      } else {
        // Validate the current approval before copying the exact field from this immutable revision.
        await review.export(product, approved)
        try { await navigator.clipboard.writeText(snapshot[asset]) }
        catch { throw new Error('浏览器未允许复制，请下载素材包或手动选中文字。') }
        notify(asset === 'title' ? '已复制标题。' : '已复制正文，保留原有换行和话题。')
      }
    } catch (err) { warn((err as Error).message) }
    finally { work(false) }
  }

  async function save() {
    if (!ready || busy || !canonical || !checked || !target) return
    warn('')
    const reason = await actions.register(canonical, checked)
    if (reason) warn(reason)
  }

  if (zoom) return <PhotoZoom {...gallery} />
  return <Dialog title={registering ? '登记笔记链接' : '小红书发布助手'} busy={busy} close={() => leave(close)}>
    <div className="xhs-studio">
      <div className="xhs-byline">
        <Channel name="小红书" /><strong>{target?.name || '未选择账号'}</strong>
        <small>稿件 #{item.id} · v{item.revision}</small>
        <span className="pub-approved"><CircleCheck />{ready ? '素材齐全' : '已批准'}</span>
      </div>
      {registering ? <>
        <div className="pub-summary">
          <span className="pub-thumb"><img alt="登记配图" src={url} /></span>
          <div><h3>{title}</h3><small>{multiple ? '共 ' + images.length + ' 张配图，请核对发布账号、图文、顺序和版本。' :
            '请核对实际发布的账号、图文和版本。'}</small></div>
        </div>
        <div className="xhs-link">
          <label htmlFor="xhs-note">笔记链接</label>
          <input id="xhs-note" type="text" inputMode="url" autoComplete="off" spellCheck={false} autoFocus
            placeholder="https://www.xiaohongshu.com/explore/…" value={link} disabled={busy}
            aria-invalid={!!link && !canonical} aria-describedby="xhs-note-help"
            onChange={e => { enter(e.target.value.trim().split(/[?#]/, 1)[0]); check(false); warn('') }} />
          <small id="xhs-note-help">{link && !canonical ?
            '请粘贴小红书笔记完整网址，支持 /explore/ 和 /discovery/item/ 后接 24 位笔记编号。短链接请先自行打开核对。' :
            '只保存笔记主地址，自动去除分享参数。本机记录登记时间，不核验线上状态。'}</small>
        </div>
        <label className="xhs-check">
          <input type="checkbox" checked={checked} disabled={!canonical || busy} onChange={e => check(e.target.checked)} />
          我已用上述账号在小红书手动发布此版本，确认链接与笔记一致。
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="pub-actions">
          <button className="button" disabled={busy} onClick={() => leave(() => switchView(false))}>
            <ArrowLeft />返回素材</button>
          <button className="button primary" disabled={busy || !canonical || !checked} onClick={save}>
            <Check />保存登记</button>
        </div>
      </> : <>
        <div className="xhs-assets">
          <div className="xhs-art">
            {selected ? <>
              <PhotoGallery {...gallery} alt="小红书批准版配图" />
              <div className="xhs-details"><small>{selected.width} × {selected.height}</small>
                <button className="button small" disabled={busy} onClick={() => take('image')}>
                  <ImageDown />{multiple ? '下载第 ' + position + ' 张' : '下载配图'}</button></div>
            </> : <div className="xhs-missing"><ImagePlus />尚未添加配图</div>}
          </div>
          <div className="xhs-text">
            {(['title', 'body'] as const).map(field => {
              const label = field === 'title' ? '标题' : '正文'
              const content = snapshot[field]
              return <div key={field}>
                <div className="xhs-field">
                  <strong>{label}</strong><small>{Array.from(content).length} 字符</small>
                  <button className="button small" disabled={busy || !content.trim()} onClick={() => take(field)}>
                    <Copy />复制{label}</button>
                </div>
                <div className={'xhs-' + field}>{content || '未填写'}</div>
              </div>
            })}
          </div>
        </div>
        {!ready && <div className="source-change">缺少{missing.join('、')}，请补齐后重新提审并批准。
          <button className="setup-link" disabled={busy} onClick={actions.reviewDraft}>去编辑稿件</button></div>}
        {hasReviewNotes(body) && <div className="source-change">正文含待核对标记，复制和打包都会保留。请核对内部批注。
          {ready && <button className="setup-link" disabled={busy} onClick={actions.reviewDraft}>去编辑稿件</button>}</div>}
        {snapshot.latest !== snapshot.number && <p className="source-change">
          本版依据资料 v{snapshot.number}，最新资料为 v{snapshot.latest}。请核对是否仍然适用。</p>}
        {!target && <p className="source-change">可先在本机准备素材。打开平台或登记前，请返回预览，点「＋」添加小红书账号。</p>}
        <div className="xhs-info"><ShieldCheck /><span>
          {multiple && <strong>素材包内共 {images.length} 张配图，按编号上传，01 为封面。</strong>}
          请核对登录账号、素材使用权、图片定位信息和 AI 标注。
          打开平台后需自行上传、预览并发布，MarketFlow 不会发送稿件。</span></div>
        {error && <p className="error" role="alert">{error}</p>}
        {notice && <p className="success" role="status">{notice}</p>}
        <div className="pub-actions">
          <button className="button" disabled={!ready || busy} onClick={() => take('bundle')}>
            <FileArchive />下载素材包</button>
          {ready && target && !busy ?
            <a className="button primary" href="https://creator.xiaohongshu.com/" target="_blank"
              rel="noopener noreferrer" referrerPolicy="no-referrer">打开创作服务平台<ExternalLink /></a> :
            <button className="button primary" disabled>打开创作服务平台<ExternalLink /></button>}
          <button className="button" disabled={!ready || !target || busy} onClick={() => switchView(true)}>
            <Link2 />登记笔记链接</button>
        </div>
      </>}
    </div>
  </Dialog>
}
