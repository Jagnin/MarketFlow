import { useEffect, useRef, useState } from 'react'
import { Check, Images, LoaderCircle, Pause, RotateCw, Save } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { jobs } from '../jobs/api'
import { useJobMonitor } from '../jobs/useJobMonitor'
import { localModel, modelLabel } from '../providers/labels'
import { ReviewCost } from '../writing/ReviewCost'
import { yuan, type Preview } from '../writing/api'
import type { Card, Manuscript, Snapshot } from './api'
import { hasReviewNotes } from './checks'
import { covers, MAX_IMAGES, type Installation } from './coverApi'
import { arrange, brandProblem, snapshot, type Brand, type BrandSettings } from './brand'
import { BrandBar } from './BrandBar'
import { useDrawing } from './drawing'
import { planning, type Plan, type Planning, type Suggestion } from './planApi'
import { DEFAULT_STYLE, localPlan, pageProblem, resizePlan, styleProblem } from './planDrawing'
import { PlanFields } from './PlanFields'
import { JobResults } from './JobResults'
import { usePlanArt } from './usePlanArt'

type Props = {
  product: number
  card: Card
  item: Snapshot
  close: () => void
  guard: (value: boolean) => void
  saved: (data: Manuscript) => void
}
type Setup = { workspace: Planning; local: Installation; defaults: BrandSettings }
type StyledPlan = Plan & { brand: Brand }
type Operation = 'preview' | 'confirm' | 'resume' | 'save' | 'adopt' | 'draw' | 'reuse' | 'defaults'

export function PlanStudio(props: Props) {
  const { product, card } = props
  const [setup, setSetup] = useState<Setup>()
  const [error, warn] = useState('')
  const [retry, reload] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    Promise.all([planning.load(product, card, signal), covers.status(product, card.id, signal), planning.brand(product, signal)])
      .then(([workspace, local, defaults]) => { if (!signal.aborted) setSetup({ workspace, local, defaults }) })
      .catch(err => { if (!signal.aborted) warn(err.message) })
    return () => controller.abort()
  }, [product, card, retry])

  if (setup) return <Workspace {...props} {...setup} />
  return <Dialog title="AI 图文策划" close={props.close}>
    {error ? <div className="writing-row"><p className="error" role="alert">{error}</p>
      <button className="button" onClick={() => { warn(''); reload(retry + 1) }}>重试</button>
    </div> : <span role="status"><LoaderCircle className="spin" /> 正在读取方案…</span>}
  </Dialog>
}

function initialPlan(stored: Plan | null, defaults: BrandSettings, item: Snapshot, topic: string): StyledPlan {
  if (!stored) return { style: DEFAULT_STYLE, version: 0, shape: 'portrait',
    brand: snapshot(defaults), pages: arrange(localPlan(item, topic, 4)) }
  if (stored.brand) return { ...stored, brand: stored.brand }
  // Older layouts stay as they were until the author explicitly reflows them.
  return { ...stored, brand: snapshot(defaults), pages: stored.pages.map(page => ({ ...page, variant: 'classic' })) }
}

function Workspace({ product, card, item, close, saved, workspace, local, defaults, guard }: Props & Setup) {
  const [standard, setStandard] = useState(defaults)
  const [plan, setPlan] = useState(() => initialPlan(workspace.plan, defaults, item, card.topic))
  const [dirty, mark] = useState(false)
  const [current, select] = useState(0)
  const [replace, consent] = useState(false)
  const [preview, setPreview] = useState<Preview>()
  const monitor = useJobMonitor()
  const [receipt, setReceipt] = useState('')
  const [error, warn] = useState('')
  const [operation, work] = useState<Operation>()
  const lock = useRef(false)
  const busy = !!operation
  const { pages, style, shape, version, brand } = plan
  const art = usePlanArt(product, card, plan)
  const singleBusy = useDrawing()?.state === 'drawing'
  const invalid = pages.findIndex(page => pageProblem(page))
  const setupError = brandProblem(brand) || styleProblem(style)
  const problem = setupError || (invalid >= 0 ? pageProblem(pages[invalid]) : '')
  const complete = art.ready.length === pages.length
  const replacing = item.images.length > 0
  const ratio = { square: 1, portrait: 3/4, wide: 16/9, vertical: 9/16 }[shape]
  const reusable = item.images.length === pages.length &&
    item.images.every(img => Math.abs(img.width / img.height - ratio) < .005)
  const making = operation === 'draw' || operation === 'reuse'
  const unsaved = dirty || art.hasPreview
  const ready = art.ready.length + ' / ' + pages.length
  const planner = workspace.provider
  const plannerName = workspace.enabled ? (planner?.name ?? 'DeepSeek') : 'AI'

  useEffect(() => {
    if (!busy && !unsaved) return
    function leave(e: BeforeUnloadEvent) { e.preventDefault(); e.returnValue = true }
    guard(true)
    window.addEventListener('beforeunload', leave)
    return () => { guard(false); window.removeEventListener('beforeunload', leave) }
  }, [busy, unsaved, guard])

  function dismiss() {
    if (!busy && (!unsaved || window.confirm('关闭会丢失未保存的修改和未采用的配图预览。确定关闭？'))) close()
  }

  function edit(fields: Partial<StyledPlan>) {
    setPlan({ ...plan, ...fields })
    mark(true)
    consent(false)
    warn('')
  }

  function resize(count: number) {
    if (count < pages.length && !window.confirm('将移除第 ' + (count + 1) + ' 张及之后的策划内容。继续吗？')) return
    edit({ pages: resizePlan(item, card.topic, pages, count) })
    select(count > pages.length ? pages.length : Math.min(current, count - 1))
  }

  async function persist() {
    if (version && !dirty) return version
    const stored = await planning.save(product, card, plan)
    setPlan({ ...stored, brand: stored.brand ?? brand })
    mark(false)
    return stored.version
  }

  function applySuggestion(result: Suggestion, receipt: string) {
    if (!result.pages?.length || result.pages.length > MAX_IMAGES || result.pages.some(pageProblem)) {
      throw new Error('策划建议不完整，已保留当前方案。')
    }
    const pages = arrange(result.pages)
    const prompt = result.prompt_version ? 'v' + result.prompt_version : '内置'
    setReceipt(receipt + ' · 图文策划 · ' + prompt)
    art.clear()
    edit({ pages })
    select(0)
  }

  async function run(action: Operation, jobId?: number) {
    if (lock.current) return
    if (action === 'resume' && !window.confirm('载入任务 #' + jobId +
      ' 的建议将替换所有逐页内容，并清空未采用的配图预览。保存前不会修改本机方案。确定载入？')) return
    lock.current = true
    work(action)
    warn('')
    try {
      if (action === 'preview') {
        setPreview(await planning.preview(product, card, pages.length, style))
      } else if (action === 'confirm' && preview) {
        const watch = monitor.start()
        const result = await planning.confirm(product, card, preview.ticket, watch)
        if (watch.signal.aborted) return
        const amount = result.input_tokens === null || result.output_tokens === null
          ? '用量待核对，预留 ' + yuan(preview.estimate_micro) : '本次估算 ' + yuan(result.cost_micro)
        applySuggestion(result, modelLabel(result.model) + ' · ' + (localModel(result.model) ? '本机推理' : amount))
      } else if (action === 'resume' && jobId !== undefined) {
        const { signal } = monitor.start()
        const result: Suggestion = await (await jobs.result(product, jobId, signal)).json()
        if (!signal.aborted) applySuggestion(result, '已载入任务 #' + jobId + ' 的建议 · ' + modelLabel(result.model))
      } else if (action === 'defaults') {
        setStandard(await planning.defaults(product, { ...snapshot(brand), version: standard.version }))
      } else if (action === 'draw' || action === 'reuse') {
        if (action === 'reuse' && art.hasPreview && !window.confirm('放弃窗口内的预览，重新用本版底图排版？')) return
        consent(false)
        await art.draw(select, complete && action === 'draw' ? current : undefined, action === 'reuse')
      } else if (action === 'save') {
        await persist()
      } else if (action === 'adopt' && complete && (!replacing || replace)) {
        const selected = await persist()
        saved(await planning.adopt(product, card, art.ready, selected, replace))
      }
    } catch (err) {
      if (action !== 'confirm' || (err as Error).name !== 'AbortError') warn((err as Error).message)
    } finally {
      if (action === 'confirm' || action === 'resume') monitor.finish()
      if (action === 'confirm') setPreview(undefined)
      work(undefined)
      lock.current = false
    }
  }

  if (preview) return <ReviewCost planning preview={preview} busy={busy} job={monitor.job}
    background={() => { monitor.detach(); setReceipt('已转入后台 · 可在任务中心预览') }}
    close={() => setPreview(undefined)} confirm={() => run('confirm')} />

  return <Dialog title="AI 图文策划" close={dismiss} busy={busy}>
    <div className="plan-studio">
      <div className="plan-meta">
        <span className="pill">{receipt || (version ? '本机方案' : '本机模板')}</span>
        <span className="truncate">{item.title || card.topic}</span>
        <details><summary>对照原稿</summary><p>{item.body}</p></details>
        <small>稿件 v{card.revision} · {dirty ? '方案未保存' : version ? '方案已保存' : '模板可直接编辑'}</small>
      </div>
      {card.latest !== card.number && <p className="source-change">本稿基于资料 v{card.number}，最新为 v{card.latest}。请先核对事实。</p>}
      {hasReviewNotes(item.body) && <p className="source-change">正文仍有待办标记，请先核对并清理内部批注。</p>}
      <JobResults product={product} card={card} kind="plan" busy={busy} load={id => run('resume', id)} />
      <BrandBar busy={busy} pages={pages} brand={brand} defaults={standard} update={brand => edit({ brand })}
        save={() => run('defaults')} arrangeAll={() => edit({ pages: arrange(pages) })} />
      <PlanFields busy={busy} enabled={workspace.enabled} providerName={plannerName}
        pages={pages} style={style} shape={shape} brand={brand}
        source={art.sources[current]}
        current={current} drawing={art.drawing} select={select} images={art.images}
        restyle={style => edit({ style })} reshape={shape => edit({ shape })} resize={resize}
        change={page => edit({ pages: pages.map((p, i) => i === current ? page : p) })}
        preview={() => run('preview')} />
      {workspace.enabled && planner && <small>策划使用 {planner.name} · {planner.model}。
        {planner.local ? '确认后才调用本机模型。' : '请在预览中核对接收地址、稿件内容和费用。'}</small>}
      {!workspace.enabled && <small>策划模型未启用。可在本机编辑和保存方案，或在「系统设置」选择策划模型。</small>}
      {!local.installed && <small>{local.enabled ? '未检测到完整的本地绘图模型。' : '本机绘图已关闭。'}仍可策划图文。</small>}
      {replacing && !!art.needsArt && !making && <div className="reuse-row">
        <button className="button small" disabled={busy || !!problem || !reusable} onClick={() => run('reuse')}>
          沿用本版底图排版</button>
        <small>{reusable ? '按现有顺序读取原图，不重画。画面描述和画风只在重新绘图时生效。' :
          '复用底图需要张数和画幅与本版相同。'}</small>
      </div>}
      {problem && <div className="source-change" role="status">
        {!setupError && <button className="setup-link" onClick={() => select(invalid)}>第 {invalid + 1} 张</button>}
        {' '}{problem}
      </div>}
      {error && <p role="alert" className="error">{error}</p>}
      {replacing && complete && <label className="consent">
        <input type="checkbox" checked={replace} disabled={busy} onChange={e => consent(e.target.checked)} />
        我确认用这组图替换现有 {item.images.length} 张配图，原图保留在历史版本。
      </label>}
      <div className="plan-actions">
        <small role="status">{making ? '正在本机制作，已完成 ' + ready + ' 张。请保留此窗口。' :
          complete ? '已完成 ' + ready + ' 张。采用会保存方案并生成新版草稿，需重新审核。' :
          '已完成 ' + ready + ' 张。保存方案仅保存文字和设置，配图预览只保留在本窗口。'}</small>
        <button className="button" disabled={busy || !!problem || (!!version && !dirty)}
          onClick={() => run('save')}><Save />{operation === 'save' ? '保存中…' : '保存方案'}</button>
        {making ? <button className="button" disabled={art.stopping} onClick={art.pause}>
          <Pause />{art.stopping ? '等待本张完成…' : '本张完成后停止'}</button> :
          <button className={'button' + (complete ? '' : ' primary')}
            disabled={busy || !!problem || ((complete || !!art.needsArt) && (!local.installed || singleBusy))}
            onClick={() => run('draw')}>
            {complete ? <RotateCw /> : <Images />}
            {singleBusy ? '已有绘图任务' : complete ? '重画本页' : !art.needsArt ? '更新文字排版' :
              art.hasPreview ? '继续生成配图' : '本机生成整组配图'}
          </button>}
        {complete && <button className="button primary" disabled={busy || !!problem || (replacing && !replace)}
          onClick={() => run('adopt')}><Check />{operation === 'adopt' ? '采用中…' : '采用整组配图'}</button>}
      </div>
    </div>
  </Dialog>
}
