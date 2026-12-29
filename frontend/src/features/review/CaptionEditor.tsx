import { useEffect, useLayoutEffect, useRef, useState, type PointerEvent } from 'react'
import { Check, Plus, ScanText, Scan, Trash2 } from 'lucide-react'
import { covers, type Scan as ScanResult } from './coverApi'
import { band, locate, overlaps, paint, png, themes } from './lettering'
import type { Caption, Card, Manuscript } from './api'
import { variants } from './brand'

type Props = {
  product: number
  card: Card
  image: Blob
  position: number
  existing?: Caption[] | null
  busy: boolean
  work: (busy: boolean) => void
  back: () => void
  saved: (data: Manuscript) => void
}

type Point = { x: number; y: number }
function point(e: PointerEvent<HTMLCanvasElement>): Point {
  const rect = e.currentTarget.getBoundingClientRect()
  const percent = (ratio: number) => Math.min(100, Math.max(0, Math.round(ratio * 100)))
  return { x: percent((e.clientX - rect.left) / rect.width), y: percent((e.clientY - rect.top) / rect.height) }
}

export function CaptionEditor({ product, card, image, position, existing, busy, work, back, saved }: Props) {
  const label = position === 1 ? '封面文字' : '第 ' + position + ' 张文字'
  const canvas = useRef<HTMLCanvasElement>(null)
  const [bitmap, decode] = useState<ImageBitmap>()
  const [scan, report] = useState<ScanResult>()
  const [layout, set] = useState<Caption[]>(() => existing ?? [
    { text: position === 1 ? card.title || card.topic : '', theme: 'paper', ...band() },
  ])
  const [active, focus] = useState(0)
  const [original, show] = useState(false)
  const [selecting, select] = useState(false)
  const [start, from] = useState<Point>()
  const [end, to] = useState<Point>()
  const [invalid, explain] = useState('')
  const [error, warn] = useState('')
  const c = layout[active]
  const design = layout[0]?.design
  const limit = design ? active === 0 ? 24 : 40 : 60
  const raw = original || selecting
  const empty = layout.length === 1 && !c.text.trim()
  // OCR returns vertical bounds only. Partial-width masks always need a visual check.
  const unchecked = scan?.regions.filter(region => !layout.some(item =>
    item.width === 100 && item.y <= region.top && item.y + item.height >= region.bottom))

  const rect = start && end && {
    x: Math.min(start.x, end.x), y: Math.min(start.y, end.y),
    width: Math.abs(start.x - end.x), height: Math.abs(start.y - end.y),
  }

  useEffect(() => {
    const ctrl = new AbortController()
    let opened: ImageBitmap | undefined
    createImageBitmap(image).then(result => {
      if (ctrl.signal.aborted) result.close()
      else { opened = result; decode(result) }
    }).catch(() => { if (!ctrl.signal.aborted) warn('无法读取底图。') })
    if (!existing?.[0]?.design) covers.scan(product, card.id, image, ctrl.signal).then(result => {
      if (!ctrl.signal.aborted) report(result)
    }).catch(() => { if (!ctrl.signal.aborted) report({ available: false, regions: [] }) })
    return () => { ctrl.abort(); opened?.close() }
  }, [image, product, card.id, existing])

  useLayoutEffect(() => {
    if (!bitmap || !canvas.current) return
    try { paint(canvas.current, bitmap, raw || empty ? [] : layout); explain('') }
    catch (err) { explain((err as Error).message) }
  }, [bitmap, raw, layout, empty])

  function reset() {
    show(false); select(false); from(undefined); to(undefined); warn('')
  }
  function update(patch: Partial<Caption>) {
    reset()
    set(layout.map((item, index) => index === active ? { ...item, ...patch } : item))
  }
  function add() {
    reset()
    const space = [80, 40, 0].map(y => band(y, 20)).find(area => !layout.some(item => overlaps(area, item)))
    focus(layout.length)
    set([...layout, { text: '', theme: c.theme, ...(space ?? band(80, 20)) }])
  }
  function finish(e: PointerEvent<HTMLCanvasElement>) {
    if (!start) return
    const p = point(e)
    const width = Math.abs(start.x - p.x), height = Math.abs(start.y - p.y)
    if (width < 12 || height < 8 || height > 50) {
      from(undefined); to(undefined)
      warn('请重新拖选，宽度至少占图片的 12%，高度为 8% 至 50%。')
      return
    }
    update({ x: Math.min(start.x, p.x), y: Math.min(start.y, p.y), width, height })
  }
  async function apply() {
    if (!canvas.current || !bitmap || invalid || busy || raw || empty) return
    work(true); warn('')
    try {
      const file = await png(canvas.current)
      const captions = layout.map(item => ({ ...item, text: item.text.trim() }))
      saved(await covers.typeset(product, card, file, captions, existing === undefined ? image : undefined, position))
    } catch (err) { warn((err as Error).message) }
    finally { work(false) }
  }

  return <div className="letter-editor">
    <div className="letter-layout">
      <div className="letter-preview">
        <div className="letter-stage">
          <div className="letter-frame">
            <canvas ref={canvas} aria-label={raw ? '原始底图' : '中文排版预览'} className={selecting ? 'selecting' : ''}
              onPointerDown={e => {
                if (!selecting || !e.isPrimary) return
                e.currentTarget.setPointerCapture(e.pointerId)
                from(point(e)); to(point(e)); warn('')
              }}
              onPointerMove={e => { if (start && e.isPrimary) to(point(e)) }}
              onPointerCancel={() => { from(undefined); to(undefined) }}
              onPointerUp={e => { if (e.isPrimary) finish(e) }} />
            {rect && <div className="letter-box" style={{ left: rect.x + '%', top: rect.y + '%',
              width: rect.width + '%', height: rect.height + '%' }} />}
          </div>
        </div>
        <div className="writing-row">
          <small>{selecting ? '在原图上拖出矩形，框住全部旧字' : original ? '原始底图' :
            bitmap ? bitmap.width + ' × ' + bitmap.height + ' · PNG' : '读取底图中…'}</small>
          <button className="setup-link" disabled={busy} onClick={() => { reset(); show(!raw) }}>
            {raw ? '返回预览' : '对照原图'}
          </button>
        </div>
      </div>
      <fieldset disabled={busy} className="letter-controls">
        <div className="writing-row">
          <strong>{label}</strong>
          <div className="letter-tabs">
            {layout.length > 1 && layout.map((_, i) => <button key={i} aria-label={'第 ' + (i + 1) + ' 处文字'}
              aria-pressed={active === i} onClick={() => { reset(); focus(i) }}>{i + 1}</button>)}
            {!design && layout.length < 3 && <button onClick={add} aria-label="添加文字"><Plus /></button>}
            {!design && layout.length > 1 && <button aria-label="删除此处文字" onClick={() => {
              reset(); set(layout.filter((_, i) => i !== active)); focus(0)
            }}><Trash2 /></button>}
          </div>
        </div>
        <textarea rows={2} aria-label={label} placeholder="输入核对过的文字" value={c.text}
          onChange={e => update({ text: e.target.value })} />
        <div className="writing-row">
          <button className="setup-link" onClick={() => update({ text: card.title || card.topic })}>使用稿件标题</button>
          <small>{Array.from(c.text.trim()).length} / {limit}</small>
        </div>
        {design ? <div className="design-note">
          <strong>{variants[design.variant]} · {active === 0 ? '图上标题' : '图上短句'}</strong>
          <small>本次沿用原图的品牌、要点和页码。要整组调整，请在图文策划中沿用本版底图。</small>
          <button className="setup-link" onClick={() => {
            if (!window.confirm('改用普通排版会移除本张的品牌、要点和页码。确认切换？')) return
            reset()
            set(layout.map((item, i) => ({
              ...band(i ? 82 : 0, 18), theme: i ? 'pine' : 'paper', text: item.text,
            })))
          }}>转为普通排版</button>
        </div> : <>
        <div className="letter-themes">
          {Object.entries(themes).map(([key, theme]) => <button key={key} aria-pressed={c.theme === key}
            style={{ background: theme.bg, color: theme.ink, fontFamily: theme.font }}
            onClick={() => update({ theme: key as Caption['theme'] })}>{theme.name}</button>)}
        </div>
        <div className="letter-positions">
          {['顶部', '中部', '底部'].map((text, i) => {
            const pos = band(Math.round((100 - c.height) * i / 2), c.height)
            return <button key={text} aria-pressed={pos.y === c.y && c.width === 100 && !selecting}
              onClick={() => update(pos)}>{text}</button>
          })}
          <button aria-pressed={selecting} onClick={() => { reset(); select(!selecting) }}><Scan />框选旧字</button>
        </div>
        <label className="letter-height">高度
          <input type="range" min="8" max="50" value={c.height} onChange={e => {
            const height = Number(e.target.value)
            const y = c.y + c.height === 100 ? 100 - height : Math.abs(c.y * 2 + c.height - 100) <= 1 ?
              Math.round((100 - height) / 2) : Math.min(c.y, 100 - height)
            update({ height, y })
          }} />
          <span>{c.height}%</span>
        </label>
        <div className="letter-scan">
          <strong><ScanText />本机识别</strong>
          {existing?.[0]?.design ? <small>请对照原图检查文字，转为普通排版后可以手动框选。</small> :
            !scan ? <small>正在定位底图中的文字…</small> : !scan.available ?
            <small>识别不可用，可手动框选旧字。</small> : scan.regions.length ?
              <><small>点击定位疑似文字，只移动色块，不改文案。</small>
                {!!unchecked?.length && <small className="letter-warning">还有 {unchecked.length} 处疑似文字，请对照原图确认覆盖范围。</small>}
                <div>{scan.regions.map(r => <button className="setup-link" key={r.top}
                  onClick={() => update(locate(r))}>{r.text} · {r.top}–{r.bottom}%</button>)}</div></> :
              <small>未检测到文字。若有遗漏，可手动框选。</small>}
        </div>
        </>}
      </fieldset>
    </div>
    {(error || invalid) && <p role="alert" className="error">{error || invalid}</p>}
    <small>请核对输入的文字和整张图，识别可能漏字。采用后保留底图，并生成待重审的新版草稿。</small>
    <div className="form-actions">
      <button className="button" disabled={busy} onClick={back}>{existing === undefined ? '返回底图' : '取消'}</button>
      <button className="button primary" disabled={busy || !bitmap || !!invalid || raw || empty} onClick={apply}>
        <Check />{busy ? '保存中…' : '采用排版'}
      </button>
    </div>
  </div>
}
