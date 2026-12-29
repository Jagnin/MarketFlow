import { useCallback, useEffect, useState } from 'react'
import { Check, ImagePlus, LoaderCircle, Sparkles, Type, Upload } from 'lucide-react'
import { CaptionEditor } from './CaptionEditor'
import { Dialog } from '../../shared/Dialog'
import { AsyncView } from '../../shared/AsyncView'
import { jobs } from '../jobs/api'
import { JobResults } from './JobResults'
import { covers, sizes, type Installation, type Shape } from './coverApi'
import { discard, draw, forCard, useDrawing } from './drawing'
import type { Card, Manuscript } from './api'

type Props = { product: number; card: Card; position: number; close: () => void; saved: (data: Manuscript) => void }

function defaultShape(channel: string): Shape {
  if (channel === '小红书') return 'portrait'
  if (channel === '抖音') return 'vertical'
  if (channel === '通用') return 'square'
  return 'wide'
}

function suggested(card: Card) {
  // Suggest visual cues, never ask the diffusion model to typeset the headline.
  const words = Array.from(new Intl.Segmenter('zh-CN', { granularity: 'word' }).segment(card.topic))
    .filter(s => s.isWordLike && !/^(从|到|的|和|在|有|与|是|了|你|我|用|如何|什么|为什么|哪些|怎样|一个|我们|你的|使用|分享|可以)$/.test(s.segment))
    .map(s => s.segment)
  const cues = [...new Set(words)].slice(0, 5).join('、') || '清晨的书桌和窗边绿植'
  return '无字生活场景插画。用具体物件表现这些元素：' + cues +
    '。清晨柔光，明快配色，主体放在画面中下部，顶部四分之一干净留白，纸面空白。画面不出现文字、数字、标志或海报排版。'
}

function Timer({ start }: { start: number }) {
  const [seconds, set] = useState(() => Math.floor((Date.now() - start) / 1000))
  useEffect(() => {
    const timer = setInterval(() => set(Math.floor((Date.now() - start) / 1000)), 1000)
    return () => clearInterval(timer)
  }, [start])
  return <div className="cover-wait" role="status"><LoaderCircle className="spin" />
    <strong>本机绘图中 · 已用 {seconds} 秒</strong>
    <small>收起窗口后可在任务中心查看进度。刷新后可回到本版稿件载入临时底图。</small>
  </div>
}

function LocalHelp({ status }: { status: Installation }) {
  return <div className="source-change">
    {status.enabled ? <>
      <p>未检测到完整的本地模型。首次安装需下载约 6.7 GB，程序不会自动下载。</p>
      <p>如需安装，在项目根目录运行</p>
      <code>py -3.15 backend/app/art/install.py --download</code>
    </> : <p>本机绘图已关闭。请在「系统设置」中查看绘图开关。本机配置需允许 MARKETFLOW_LOCAL_ART=auto。</p>}
  </div>
}

export function CoverStudio({ product, card, position, close, saved }: Props) {
  const job = useDrawing()
  const active = forCard(job, product, card)
  const mine = active?.position === position ? active : undefined
  const drawing = mine?.state === 'drawing'
  const [mode, setMode] = useState<'generate' | 'upload'>('generate')
  const [prompt, describe] = useState(() => mine?.prompt ?? suggested(card))
  const [shape, resize] = useState<Shape>(() => mine?.shape ?? defaultShape(card.channel))
  const [file, preview] = useState<Blob>()
  const image = mode === 'generate' ? mine?.image ?? file : file
  const [lettering, edit] = useState(true)
  const [url, show] = useState('')
  const [error, warn] = useState('')
  const [operation, work] = useState<'saving' | 'reading'>()
  const busy = !!operation || drawing
  const load = useCallback((signal: AbortSignal) => covers.status(product, card.id, signal), [product, card.id])
  useEffect(() => {
    if (!image) { show(''); return }
    const src = URL.createObjectURL(image)
    show(src)
    return () => URL.revokeObjectURL(src)
  }, [image])
  useEffect(() => {
    if (!file && !operation) return
    function leave(e: BeforeUnloadEvent) { e.preventDefault(); e.returnValue = true }
    window.addEventListener('beforeunload', leave)
    return () => window.removeEventListener('beforeunload', leave)
  }, [file, operation])

  function generate() {
    if (busy || !prompt.trim()) return
    warn('')
    preview(undefined)
    edit(true)
    void draw(product, card, prompt.trim(), shape, position)
  }

  async function resume(id: number) {
    if (busy || (image && !window.confirm('用后台底图替换当前预览？已保存的配图不受影响。'))) return
    work('reading')
    warn('')
    try {
      const response = await jobs.result(product, id)
      const source = await response.blob()
      if (source.type !== 'image/png') throw new Error('临时底图格式异常，请重新查看任务。')
      discard(mine)
      preview(source)
      edit(true)
    } catch (err) {
      warn((err as Error).message)
    } finally { work(undefined) }
  }

  async function pick(file?: File) {
    if (busy || !file) return
    work('reading')
    preview(undefined)
    warn('')
    try {
      if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) throw new Error('请选择 PNG、JPEG 或 WebP 文件。')
      if (file.size > 10 * 1024 * 1024) throw new Error('图片不能超过 10 MiB。')
      const bitmap = await createImageBitmap(file)
      const pixels = bitmap.width * bitmap.height
      bitmap.close()
      if (pixels > 16_000_000) throw new Error('图片不能超过 1600 万像素。')
      preview(file)
    } catch (err) {
      warn(err instanceof DOMException ? '无法读取图片，请选择有效的静态图片。' : (err as Error).message)
    } finally { work(undefined) }
  }

  async function apply() {
    if (busy || !image) return
    warn('')
    work('saving')
    try {
      const next = await covers.attach(product, card, image, position)
      discard(mine)
      saved(next)
    }
    catch (err) { warn((err as Error).message) }
    finally { work(undefined) }
  }

  function switchTo(next: typeof mode) {
    if (next === mode || busy) return
    if (image && !window.confirm('切换方式将清除当前预览，继续吗？')) return
    discard(mine)
    edit(next === 'generate')
    setMode(next)
    preview(undefined)
    warn('')
  }

  function dismiss() {
    discard(mine)
    close()
  }

  if (image && lettering) return <Dialog title="中文排版" close={dismiss} busy={!!operation}>
    <CaptionEditor product={product} card={card} position={position} image={image} busy={!!operation}
      work={saving => work(saving ? 'saving' : undefined)} back={() => edit(false)}
      saved={data => { discard(mine); saved(data) }} />
  </Dialog>

  return <Dialog title={position > 1 ? (position > card.image_count ? '添加' : '更换') + '第 ' + position + ' 张配图' :
    card.has_cover ? '更换配图' : '添加配图'} close={dismiss} busy={!!operation}>
    <div className="cover-studio">
      <div className="segmented">
        <button disabled={!!busy} aria-pressed={mode === 'generate'} onClick={() => switchTo('generate')}><Sparkles />本地生成</button>
        <button disabled={!!busy} aria-pressed={mode === 'upload'} onClick={() => switchTo('upload')}><Upload />导入图片</button>
      </div>
      <div className="canvas-layout">
        <div className="cover-controls">
          {mode === 'generate' && <JobResults product={product} card={card} kind="image" busy={busy} load={resume} />}
          {mode === 'generate' ? <AsyncView load={load}>{status => status.installed ? <>
            <div className="writing-row"><strong>Z-Image Turbo</strong><span className="pill">本机运行</span></div>
            <label>画面描述
              <textarea disabled={!!busy} rows={5} maxLength={600} value={prompt}
                onChange={e => describe(e.target.value)} />
            </label>
            <label>画面比例
              <select value={shape} disabled={!!busy} onChange={e => resize(e.target.value as Shape)}>
                {Object.entries(sizes).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
              </select>
            </label>
            <small>只描述场景，不用写标题。生成后自动进入中文排版，用本机字体添加标题。全程在本机运行。</small>
            <button className="button" disabled={busy || job?.state === 'drawing' || !prompt.trim()} onClick={generate}>
              <Sparkles />{drawing ? '生成中…' : job?.state === 'drawing' ? '其他稿件正在绘图' : image ? '重新生成' : '生成预览'}
            </button>
          </> : <LocalHelp status={status} />}</AsyncView> : <>
            <label className="dropzone"><Upload />选择本机图片
              <input type="file" hidden disabled={!!busy} accept="image/png,image/jpeg,image/webp"
                onChange={e => { pick(e.target.files?.[0]); e.target.value = '' }} />
            </label>
            <small>PNG、JPEG、WebP 静态图片，最多 10 MiB、1600 万像素。</small>
            <small>采用后会保存原文件的内容和元数据。请确认你有使用权，且文件没有位置等隐私信息。</small>
          </>}
        </div>
        <div className="cover-canvas">
          {drawing ? <Timer start={mine.started} /> : image && url ?
            <img src={url} alt="待采用的配图预览" /> :
            <div><ImagePlus /><p>配图预览</p><small>采用前不会改动稿件</small></div>}
        </div>
      </div>
      {(error || mine?.error) && <p className="error" role="alert">{error || mine?.error}</p>}
      {!drawing && <p className="muted">请检查错字、产品外观和使用权。采用后将另存为新版草稿，需重新审核。</p>}
      <div className="form-actions">
        <button className="button" disabled={!!operation} onClick={dismiss}>{drawing ? '后台继续' : '取消'}</button>
        {image && <button className="button primary" disabled={!!busy} onClick={() => edit(true)}><Type />校正文字</button>}
        <button className="button" disabled={!!busy || !image} onClick={apply}>
          <Check />{operation === 'saving' ? '保存中…' : '采用配图'}
        </button>
      </div>
    </div>
  </Dialog>
}
