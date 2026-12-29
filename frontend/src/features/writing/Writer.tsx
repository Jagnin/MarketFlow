import { useCallback, useState, type SubmitEvent } from 'react'
import { FilePenLine, Files, FolderOpen, LoaderCircle, PenLine, Sparkles } from 'lucide-react'
import { api, type DocumentInfo, type Imported, type Product } from '../../shared/api'
import { AsyncView } from '../../shared/AsyncView'
import type { Focus, Origin } from '../calendar/api'
import { useJobMonitor } from '../jobs/useJobMonitor'
import { projects, type Profile } from '../projects/api'
import { writing, type Desk, type BatchResult, type Preview, type Selection, type Target } from './api'
import { ProjectPreferences, useWritingProfile } from './ProjectPreferences'
import { SourcePicker } from './SourcePicker'
import { BudgetNote, ReviewCost, SetupGuide } from './ReviewCost'
import { DraftShelf } from './DraftShelf'
import { targetFor, Targets } from './Targets'

export type Seed = Partial<Imported & Pick<Selection, 'topic' | 'audience' | 'kind' | 'channel'>> & { origin?: Origin }
type Props = { product: Product; initialSource?: Seed; library: () => void; open: (id: number) => void; schedule: (target: Focus) => void }

export function Writer({ product, initialSource, library, open, schedule }: Props) {
  const load = useCallback(async (signal: AbortSignal) => {
    const [docs, desk, profile] = await Promise.all([
      api.documents(product.id, signal), writing.desk(product.id, signal), projects.get(product.id, signal),
    ])
    return { docs, desk, profile }
  }, [product.id])
  return <div className="content writer">
    <AsyncView load={load}>{({ docs, desk, profile }) => docs.length
      ? <Studio docs={docs} profile={profile} initial={desk} product={product} initialSource={initialSource} open={open} schedule={schedule} />
      : <section className="empty panel">
        <FolderOpen /><h1>先添加写稿依据</h1><p>当前项目还没有资料。导入一份 Markdown 后即可选段写稿。</p>
        <button className="button primary" onClick={library}>前往项目资料</button>
      </section>}
    </AsyncView>
  </div>
}

type StudioProps = Omit<Props, 'library'> & { docs: DocumentInfo[]; initial: Desk; profile: Profile }

function Studio({ docs, initial, product, profile: loaded, initialSource, open, schedule }: StudioProps) {
  const [desk, setDesk] = useState(initial)
  const [tab, setTab] = useState<'compose' | 'drafts'>('compose')
  const [current, setCurrent] = useState<number>()
  const [generated, setGenerated] = useState<number[]>([])
  const origin = initialSource?.origin
  const { profile, profileError, refreshProfile, optIn, setOptIn } = useWritingProfile(product, loaded)
  const primary = targetFor(initialSource?.channel ?? profile.channels[0] ?? '通用')
  const [data, setData] = useState<Selection>({
    topic: initialSource?.topic ?? '', audience: initialSource?.audience ?? (profile.revision ? profile.audience : '大学生'),
    channel: primary.channel, kind: initialSource?.kind ?? primary.kind, blocks: [],
    document_id: initialSource?.document_id ?? docs[0].id,
    number: initialSource?.number ?? docs[0].versions[0].number,
  })
  const [extras, setExtras] = useState<Target[]>([])
  const targets = [{channel: data.channel, kind: data.kind}, ...extras]
  const duplicate = new Set(targets.map(t => t.channel + t.kind)).size !== targets.length
  const [useAI, setUseAI] = useState(initial.enabled)
  const live = useAI && desk.enabled
  const providerName = desk.enabled ? (desk.provider?.name ?? 'DeepSeek') : 'AI 模型'
  const [setup, setSetup] = useState(false)
  const [preview, setPreview] = useState<Preview>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const monitor = useJobMonitor()

  function change(patch: Partial<Selection>) {
    setData(d => ({ ...d, ...patch }))
    setError('')
  }

  function saved({ drafts, error, skipped }: BatchResult) {
    if (error) setError('已保存 ' + drafts.length + ' 份，跳过 ' + skipped + ' 份。' + error)
    if (!drafts.length) return
    setCurrent(drafts[0].id)
    if (origin) setGenerated(previous => [...previous, ...drafts.map(d => d.id)])
    setDesk(prev => ({ ...prev, drafts: [...drafts, ...prev.drafts] }))
    setTab('drafts')
    window.scrollTo(0, 0)
  }

  const ready = !!(data.topic.trim() && data.audience.trim() && data.blocks.length && !duplicate)

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!ready || busy || preview) return
    setBusy(true)
    setError('')
    try {
      const { topic, audience, document_id, number, blocks } = data
      const batch = { topic, audience, document_id, number, blocks, targets }
      if (live) {
        const options = optIn === profile.revision ? { project_revision: optIn } : {}
        setPreview(extras.length ? await writing.batchPreview(product.id, { ...batch, ...options })
          : await writing.preview(product.id, { ...data, ...options }))
      } else {
        const watch = monitor.start()
        const result = extras.length ? await writing.batchTemplate(product.id, batch, watch)
          : { drafts: [await writing.template(product.id, data, watch)], error: '', skipped: 0 }
        if (!watch.signal.aborted) saved(result)
      }
    } catch (err) {
      if ((err as { status?: number }).status === 409) refreshProfile()
      setError((err as Error).message)
    } finally {
      monitor.finish()
      setBusy(false)
    }
  }

  async function confirm() {
    if (!preview || busy) return
    setBusy(true)
    const watch = monitor.start()
    try {
      const result = preview.additional?.length ? await writing.batchConfirm(product.id, preview.ticket, watch)
        : { drafts: [await writing.confirm(product.id, preview.ticket, watch)], error: '', skipped: 0 }
      if (!watch.signal.aborted) saved(result)
    } catch (err) {
      if ((err as { status?: number }).status === 409) refreshProfile()
      if (!watch.signal.aborted) setError((err as Error).message + ' 再次提交前请先核对任务和生成记录。')
    } finally {
      try {
        if (!watch.signal.aborted) setDesk(await writing.desk(product.id, watch.signal))
      } catch {
        setError(prev => prev + ' 预算数据未更新，请刷新页面。')
      }
      monitor.finish()
      setBusy(false)
      setPreview(undefined)
      setOptIn(undefined)
    }
  }

  return <>
    <div className="page-heading">
      <div>
        <h1>AI 写稿</h1>
        <p>同一选题可生成多份稿件，各自保存依据、单独审核。</p>
      </div>
      <div className="segmented">
        <button disabled={busy} aria-pressed={tab === 'compose'} onClick={() => setTab('compose')}>
          <PenLine />写稿
        </button>
        <button disabled={busy} aria-pressed={tab === 'drafts'} onClick={() => setTab('drafts')}>
          <Files />生成记录 {desk.drafts.length}
        </button>
      </div>
    </div>
    {origin && <div className="writing-row calendar-origin">
      <span>选题计划 · {origin.planned_at.replace('T', ' ')}（北京时间）</span>
      {tab === 'drafts' && current && generated.includes(current)
        ? <button className="button small" onClick={() => schedule({ run: current, revision: 1, origin })}>关联到原排期</button>
        : <small>生成后可选择一份新稿，核对后再关联原排期。</small>}
    </div>}
    {tab === 'drafts' ? <>
      {error && <p className="error" role="alert">{error}</p>}
      <DraftShelf open={open} drafts={desk.drafts} product={product.id} current={current}
        choose={id => { setCurrent(id); if (!id) setTab('compose') }} />
    </> : <form className="composer" onSubmit={submit}>
      <section className="panel instructions">
        <h2><FilePenLine />创作要求</h2>
        <label>写作主题
          <textarea required rows={3} maxLength={120} placeholder="例如，断网时如何记录课堂笔记？"
            value={data.topic} onChange={e => change({ topic: e.target.value })} />
        </label>
        <label>目标读者
          <input required maxLength={60} value={data.audience} placeholder="这次想写给谁看？"
            onChange={e => change({ audience: e.target.value })} />
        </label>
        {profileError && <p role="alert" className="error">项目设置读取失败，已保留当前输入。
          <button type="button" className="setup-link" onClick={refreshProfile}>重新读取</button>
        </p>}
        <Targets list={targets} preferred={profileError ? [] : profile.channels} update={([first, ...rest]) => { change(first); setExtras(rest) }} />
        {duplicate && <p className="error" role="alert">平台与稿件类型重复，请修改后继续。</p>}
        <div className="engine">
          <div className="writing-row">
            <strong>生成方式</strong>
            <div className="segmented">
              <button type="button" disabled={busy} aria-pressed={!live} onClick={() => { setUseAI(false); setOptIn(undefined); setError('') }}>本地模板</button>
              <button type="button" disabled={busy} aria-pressed={live}
                onClick={() => { if (desk.enabled) { setUseAI(true); setError('') } else setSetup(true) }}>{providerName}</button>
            </div>
          </div>
          {live ? <>
            <p className="muted">{desk.provider?.model ?? 'DeepSeek Flash'} · {desk.provider?.local
              ? '确认后调用本机服务，平台按零元记录。' : '付费生成，确认后才会外发。'}</p>
            {!desk.provider?.local && <BudgetNote budget={desk.budget} />}
            {!profileError && <ProjectPreferences profile={profile} busy={busy} optIn={optIn} setOptIn={setOptIn} />}
            <div><button type="button" disabled={busy} className="setup-link" onClick={() => setSetup(true)}>模型配置与验证</button></div>
          </> : <p className="muted">用平台模板整理选段，不调用 AI，不产生费用。
            {!desk.enabled && <button type="button" disabled={busy} className="setup-link" onClick={() => setSetup(true)}>如何启用模型</button>}
          </p>}
        </div>
      </section>
      <SourcePicker docs={docs} product={product.id} data={data} change={change} />
      <div className="compose-actions panel">
        {!preview && monitor.job && <small role="status">任务 #{monitor.job.id} · {monitor.job.message}
          {' '}可在「任务中心」查看进度。</small>}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="writing-row">
          <small>{!data.topic.trim() ? '请填写写作主题' : !data.audience.trim() ? '请填写目标读者'
            : !data.blocks.length ? '请选择至少一段资料' : '已选 ' + data.blocks.length + ' 段 · 保存至当前项目的工作台'}</small>
          <button className="button primary" disabled={busy || !ready}>
            {busy ? <LoaderCircle className="spin" /> : live ? <Sparkles /> : <PenLine />}
            {live ? '预览内容与费用' : extras.length ? '生成 ' + targets.length + ' 份模板草稿' : '生成模板草稿'}
          </button>
        </div>
      </div>
    </form>}
    {setup && <SetupGuide product={product.id} desk={desk} close={() => setSetup(false)}
      refresh={next => { setDesk(next); setUseAI(next.enabled); setSetup(false); setError('') }} />}
    {preview && <ReviewCost preview={preview} busy={busy} close={() => setPreview(undefined)} confirm={confirm}
      job={monitor.job} background={() => { window.location.hash = '#jobs' }} />}
  </>
}
