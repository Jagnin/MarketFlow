import { useCallback, useEffect, useRef, useState } from 'react'
import { Check, Images, Pause, Sparkles, Upload } from 'lucide-react'
import { AsyncView } from '../../shared/AsyncView'
import { Dialog } from '../../shared/Dialog'
import type { Card, Manuscript, Snapshot } from './api'
import { BatchPreview } from './BatchPreview'
import { matchingImage, planFrames, validateBatch } from './batchDrawing'
import { covers, MAX_IMAGES, sizes, type Shape } from './coverApi'
import { useDrawing } from './drawing'

type Props = {
  product: number
  card: Card
  item: Snapshot
  close: () => void
  saved: (data: Manuscript) => void
}

export function BatchStudio({ product, card, item, close, saved }: Props) {
  const offset = item.images.length
  const remaining = MAX_IMAGES - offset
  const singleBusy = useDrawing()?.state === 'drawing'
  const load = useCallback((signal: AbortSignal) => covers.status(product, card.id, signal), [product, card.id])
  const [mode, setMode] = useState<'generate' | 'upload'>('generate')
  const [files, setFiles] = useState<File[]>([])
  const [frames, setFrames] = useState(() => planFrames(item, card.topic, remaining))
  const [count, resize] = useState(Math.min(3, remaining))
  const [shape, setShape] = useState<Shape>('portrait')
  const [current, select] = useState(0)
  const [operation, work] = useState<'reading' | 'saving' | 'drawing'>()
  const [drawing, focus] = useState<number>()
  const [stopping, requestStop] = useState(false)
  const [error, warn] = useState('')
  const stop = useRef(false)
  const list = useRef<HTMLDivElement>(null)
  const picker = useRef<HTMLInputElement>(null)
  const generate = mode === 'generate'
  const plan = frames.slice(0, count)
  const images = generate ? plan.map(frame => matchingImage(frame, shape)) : files
  const ready = images.filter((image): image is Blob => !!image)
  const complete = ready.length > 0 && ready.length === images.length
  const busy = !!operation
  const hasPreview = files.length > 0 || frames.some(frame => frame.preview)

  useEffect(() => () => { stop.current = true }, [])
  useEffect(() => {
    if (!busy && !hasPreview) return
    function leave(event: BeforeUnloadEvent) { event.preventDefault(); event.returnValue = true }
    window.addEventListener('beforeunload', leave)
    return () => window.removeEventListener('beforeunload', leave)
  }, [busy, hasPreview])

  useEffect(() => {
    const group = list.current
    const row = group?.children[current] as HTMLElement | undefined
    if (!row || !group) return
    if (row.offsetTop < group.scrollTop) group.scrollTop = row.offsetTop
    if (row.offsetTop + row.offsetHeight > group.scrollTop + group.clientHeight) {
      group.scrollTop = row.offsetTop + row.offsetHeight - group.clientHeight
    }
  }, [current])

  function canLeave() {
    return !busy && (!hasPreview || window.confirm('本组预览尚未采用，确定放弃这些图片？'))
  }

  function switchMode(next: typeof mode) {
    if (next === mode || !canLeave()) return
    setMode(next)
    setFrames(frames.map(({ prompt }) => ({ prompt })))
    setFiles([])
    select(0)
    warn('')
  }

  async function pick(selected: File[]) {
    if (busy || !selected.length) return
    work('reading')
    warn('')
    try {
      await validateBatch(selected, remaining - files.length)
      select(files.length)
      setFiles([...files, ...selected])
    } catch (err) { warn((err as Error).message) }
    finally { work(undefined) }
  }

  async function drawGroup() {
    if (busy || singleBusy || !generate || plan.some(frame => !frame.prompt.trim())) return
    stop.current = false
    requestStop(false)
    work('drawing')
    warn('')
    // Resume only missing or edited frames. An explicit redraw replaces one existing preview.
    let index = 0
    try {
      for (; index < count && !stop.current; index++) {
        if (complete ? index !== current : images[index]) continue
        focus(index)
        select(index)
        const prompt = plan[index].prompt.trim()
        const image = await covers.generate(product, card, prompt, shape)
        const slot = index
        setFrames(previous => previous.map((frame, i) => i === slot ?
          { ...frame, preview: { image, shape, prompt } } : frame))
      }
    } catch (err) {
      warn('第 ' + (offset + index + 1) + ' 张生成失败。' + (err as Error).message + ' 已生成的预览仍然保留。')
    } finally {
      focus(undefined)
      work(undefined)
      requestStop(false)
    }
  }

  async function adopt() {
    if (busy || !complete) return
    work('saving')
    warn('')
    try { saved(await covers.batch(product, card, ready)) }
    catch (err) { warn((err as Error).message) }
    finally { work(undefined) }
  }

  return <Dialog title="批量制图" close={() => { if (canLeave()) close() }} busy={busy}>
    <div className="batch-studio">
      <div className="writing-row">
        <div className="segmented">
          <button aria-pressed={generate} disabled={busy} onClick={() => switchMode('generate')}><Sparkles />整组生成</button>
          <button aria-pressed={!generate} disabled={busy} onClick={() => switchMode('upload')}><Upload />批量导入</button>
        </div>
        <small>{offset ? '保留已有 ' + offset + ' 张，向后追加' : '第 1 张作为封面'} · 还可添加 {remaining} 张</small>
      </div>
      <div className="batch-layout">
        <div className="batch-controls">
          {generate ? <AsyncView load={load}>{status => status.installed ? <>
            <div className="batch-options">
              <label>生成张数
                <select disabled={busy} value={count} onChange={e => {
                  const total = Number(e.target.value)
                  resize(total); select(Math.min(current, total - 1)); warn('')
                }}>
                  {frames.map((_, index) => <option key={index} value={index + 1}>{index + 1} 张</option>)}
                </select>
              </label>
              <label>画面比例
                <select disabled={busy} value={shape} onChange={e => { setShape(e.target.value as Shape); warn('') }}>
                  {Object.entries(sizes).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                </select>
              </label>
            </div>
            <small>已从标题和正文提取关键词，可逐张修改画面描述。Z-Image Turbo 会在本机依次绘制无字底图。</small>
            <div className="batch-prompts" ref={list}>
              {plan.map((frame, index) => <label key={index} data-current={current === index}>
                <span className="writing-row">
                  <strong>第 {offset + index + 1} 张 · {offset + index ? '内容图' : '封面'}</strong>
                  <small>{drawing === index ? '绘制中' : images[index] ? '已生成' :
                    frame.preview ? '需重新生成' : !frame.prompt.trim() ? '请填写画面描述' : '待生成'}</small>
                </span>
                <textarea aria-label={'第 ' + (offset + index + 1) + ' 张画面描述'} disabled={busy}
                  rows={3} maxLength={600} value={frame.prompt} onFocus={() => select(index)}
                  onChange={e => { warn(''); setFrames(frames.map((f, i) => i === index ? { ...f, prompt: e.target.value } : f)) }} />
              </label>)}
            </div>
            {drawing !== undefined ? <button className="button" disabled={stopping}
              onClick={() => { stop.current = true; requestStop(true) }}>
              <Pause />{stopping ? '正在等待本张完成…' : '本张完成后停止'}
            </button> : <button className="button" disabled={busy || singleBusy || plan.some(frame => !frame.prompt.trim())}
              onClick={drawGroup}><Sparkles />{singleBusy ? '已有绘图任务运行中' :
                complete ? '重新生成此图' : ready.length ? '继续生成' : '生成整组预览'}</button>}
          </> : <p className="source-change">{status.enabled ? '未检测到完整的本地绘图模型。' : '本机绘图已关闭。'}
            可以切换到「批量导入」选择本机图片。</p>}</AsyncView> : <>
            <button className="dropzone" disabled={busy || files.length >= remaining}
              onClick={() => picker.current?.click()}><Images />
              {files.length >= remaining ? '已达本机张数上限' : files.length ? '继续选择图片' : '选择多张图片'}
            </button>
            <input ref={picker} type="file" aria-label="选择本机图片" multiple hidden disabled={busy || files.length >= remaining}
              accept="image/png,image/jpeg,image/webp" onChange={e => {
                void pick(Array.from(e.target.files ?? []))
                e.target.value = ''
              }} />
            <small>支持 PNG、JPEG 和 WebP 静态图片。单张最多 10 MiB、1600 万像素，不能重复。</small>
            <small>按预览顺序追加，采用后仍可调整顺序。原图会保留拍摄位置等元数据，请先核对隐私和使用权。</small>
          </>}
        </div>
        <BatchPreview images={images} offset={offset} current={current} drawing={drawing} select={select}
          remove={busy ? undefined : () => {
            setFiles(files.filter((_, i) => i !== current))
            select(Math.max(0, Math.min(current, files.length - 2)))
            warn('')
          }} />
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="batch-actions">
        <small role="status">{operation === 'reading' ? '正在检查图片…' : drawing !== undefined ?
          '本机绘图中，已完成 ' + ready.length + ' / ' + count + ' 张。请保留此窗口。' :
          '本组 ' + ready.length + ' 张就绪。采用后生成新版草稿，可逐张校正文字并重新提审。'}</small>
        <button className="button" disabled={busy} onClick={() => { if (canLeave()) close() }}>取消</button>
        <button className="button primary" disabled={busy || !complete} onClick={adopt}>
          <Check />{operation === 'saving' ? '保存中…' : '采用整组配图'}</button>
      </div>
    </div>
  </Dialog>
}
