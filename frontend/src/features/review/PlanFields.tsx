import { useEffect, useRef } from 'react'
import { Check, CircleAlert, LoaderCircle, Sparkles } from 'lucide-react'
import { PreviewImage } from './BatchPreview'
import { MAX_IMAGES, sizes, type Shape } from './coverApi'
import type { PlanPage } from './planApi'
import { drawPrompt, pageProblem, styleProblem } from './planDrawing'
import { designFor, pointProblem, suggestPoints, templateFor, variants, type Brand } from './brand'
import { PlanPreview } from './PlanPreview'

type Props = {
  busy: boolean
  enabled: boolean
  providerName: string
  pages: PlanPage[]
  brand: Brand
  source?: Blob
  style: string
  shape: Shape
  current: number
  drawing?: number
  images: (Blob | undefined)[]
  select: (index: number) => void
  change: (page: PlanPage) => void
  resize: (count: number) => void
  restyle: (text: string) => void
  reshape: (shape: Shape) => void
  preview: () => void
}

export function PlanFields(props: Props) {
  const { pages, current, select, style, images, drawing, busy, enabled } = props
  const page = pages[current]
  const image = images[current]
  const variant = templateFor(page, current, pages.length)
  const design = designFor(page, current, pages.length, props.brand)
  const list = useRef<HTMLDivElement>(null)
  useEffect(() => {
    list.current?.children[current]?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }, [current])

  function field(name: 'heading' | 'caption' | 'prompt', label: string, max: number) {
    const value = page[name]
    const count = Array.from(value).length
    const input = {
      'aria-label': label, disabled: busy, value,
      onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
        props.change({ ...page, [name]: e.target.value }),
    }
    return <label>
      <span className="writing-row">{label}<small data-over={count > max}>{count} / {max}</small></span>
      {name === 'heading' ? <input {...input} /> : <textarea rows={name === 'caption' ? 2 : 4} {...input} />}
    </label>
  }

  return <>
    <div className="plan-options">
      <label>图片总数
        <select aria-label="图片总数" disabled={busy} value={pages.length} onChange={e => props.resize(Number(e.target.value))}>
          {Array.from({ length: MAX_IMAGES }, (_, i) => <option key={i} value={i + 1}>{i + 1} 张</option>)}
        </select>
      </label>
      <label>画幅
        <select disabled={busy} value={props.shape} onChange={e => props.reshape(e.target.value as Shape)}>
          {Object.entries(sizes).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
        </select>
      </label>
      <label>整组画面风格
        <input aria-label="整组画面风格" disabled={busy} value={style} onChange={e => props.restyle(e.target.value)} />
      </label>
      <button className="button" disabled={busy || !enabled || !!styleProblem(style)}
        onClick={props.preview}><Sparkles />预览 {props.providerName} 策划请求</button>
    </div>
    <div className="plan-work">
      <div className="plan-index">
        <div className="writing-row"><strong>页面顺序</strong><small>共 {pages.length} 张</small></div>
        <div className="plan-list" ref={list} aria-label="逐页策划">
          {pages.map((entry, i) => {
            const file = images[i]
            const problem = pageProblem(entry)
            return <button key={i} aria-pressed={current === i} aria-label={'编辑第 ' + (i + 1) + ' 张'}
              onClick={() => select(i)} title={problem || entry.heading}>
              <span className="plan-num">{file ? <PreviewImage file={file} alt="" /> : String(i + 1).padStart(2, '0')}</span>
              <span><small>{variants[templateFor(entry, i, pages.length)]}
                {drawing === i ? <LoaderCircle className="spin" /> : problem ? <CircleAlert /> : file && <Check />}</small>
                <span className="truncate">{entry.heading || '未填写标题'}</span>
              </span>
            </button>
          })}
        </div>
      </div>
      <div className="plan-fields">
        <div className="writing-row">
          <strong>第 {current + 1} 张 · 版式</strong>
          <select className="variant-choice" aria-label="本页版式" disabled={busy} value={page.variant ?? 'auto'}
            onChange={e => {
              const next = e.target.value as PlanPage['variant']
              props.change({ ...page, variant: next,
                points: next === 'knowledge' && !page.points?.length ? suggestPoints(page.caption) : page.points })
            }}>
            <option value="auto">自动 · {variants[templateFor({ ...page, variant: 'auto' }, current, pages.length)]}</option>
            {Object.entries(variants).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </div>
        {field('heading', '图上标题', 24)}
        {field('caption', '图上短句', 40)}
        {(variant === 'knowledge' || pointProblem(page.points)) &&
          <PointFields page={page} change={props.change} disabled={busy} />}
        {field('prompt', '画面描述', 480)}
        <details><summary>查看完整绘图提示词</summary>
          <p>{drawPrompt(page, style, current) || '请检查画面描述和风格。'}</p>
        </details>
      </div>
      <section className="plan-preview" aria-label="当前页预览">
        <div className="writing-row"><strong>{image ? '配图预览' : '版式预览'}</strong>
          <small>{variants[variant]} · {current + 1} / {pages.length}</small></div>
        <div className="plan-stage">
          {drawing === current ? <div><LoaderCircle className="spin" />正在制作第 {current + 1} 张…</div> :
            image ? <PreviewImage file={image} alt={'第 ' + (current + 1) + ' 张排版预览'} /> :
            <PlanPreview key={current} page={page} design={design} shape={props.shape} source={props.source} />}
        </div>
      </section>
    </div>
  </>
}

function PointFields({ page, change, disabled }: { page: PlanPage; change: Props['change']; disabled: boolean }) {
  const suggested = suggestPoints(page.caption)
  return <div className="point-fields">
    <div className="writing-row">
      <span>卡片要点 <small>选填 2–3 项，每项最多 10 字</small></span>
      <button className="setup-link" disabled={disabled || !suggested.length}
        onClick={() => change({ ...page, points: suggested })}>从短句提取</button>
    </div>
    <div>{[0, 1, 2].map(n => <input key={n} disabled={disabled} value={page.points?.[n] ?? ''}
      aria-label={'要点 ' + (n + 1)} placeholder={'要点 ' + (n + 1)}
      onChange={e => {
        const points = [0, 1, 2].map(i => i === n ? e.target.value : page.points?.[i] ?? '')
        while (points.length && !points.at(-1)) points.pop()
        change({ ...page, points })
      }} />)}</div>
  </div>
}
