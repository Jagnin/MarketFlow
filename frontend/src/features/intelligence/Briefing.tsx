import { useEffect, useState } from 'react'
import { ArrowLeft, CheckCircle2, ChevronLeft, ChevronRight, Download, History, LoaderCircle, Newspaper, RefreshCw, Save, Sparkles } from 'lucide-react'
import type { Preview } from '../writing/api'
import { ReviewCost } from '../writing/ReviewCost'
import { briefings, sourceLabel, type BriefingDesk, type SavedReport } from './briefingApi'
import { exportBriefing } from './briefingExport'
import { BriefingReport, DayOverview } from './BriefingReport'
import '../../styles/briefing.css'

type Props = {
  product: number
  day?: string
  guard: (value: boolean) => void
  back: (adopted: boolean) => void
  feeds: (day: string) => void
}

function shift(day: string, offset: number) {
  return new Date(Date.parse(day) + offset * 86400000).toISOString().slice(0, 10)
}

function versions(desk: BriefingDesk, report: SavedReport): BriefingDesk {
  const history = [report, ...desk.history.filter(v => v.id !== report.id)].sort((a, b) => b.id - a.id)
  const same = desk.local?.fingerprint === report.fingerprint
  return { ...desk, history, local: same && report.model === 'mock' ? report : desk.local }
}

export function Briefing({ product, day, guard, back, feeds }: Props) {
  const [query, load] = useState({ day })
  const [data, update] = useState<BriefingDesk>()
  const [version, select] = useState<number | null>(null)
  const [preview, review] = useState<Preview>()
  const [loading, read] = useState(true)
  const [action, wait] = useState('')
  const [error, fail] = useState('')
  const [notice, notify] = useState('')
  const [adopted, mark] = useState(false)
  const busy = loading || !!action
  const live = version === null
  const report = live ? data?.local : data?.history.find(row => row.id === version)
  const ai = data?.history.find(row => row.model !== 'mock' && row.fingerprint === data.local?.fingerprint)
  const full = !!data && data.history.length >= 20

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    briefings.get(product, query.day, signal).then(next => {
      if (!signal.aborted) update(next)
    }).catch(err => {
      if (!signal.aborted) fail(err.message)
    }).finally(() => { if (!signal.aborted) read(false) })
    return () => controller.abort()
  }, [query, product])

  useEffect(() => {
    if (!action) return
    const leave = (event: BeforeUnloadEvent) => event.preventDefault()
    guard(true)
    window.addEventListener('beforeunload', leave)
    return () => { guard(false); window.removeEventListener('beforeunload', leave) }
  }, [action, guard])

  function changeVersion(id: number | null) {
    fail('')
    notify('')
    select(id)
  }

  function openDay(next?: string) {
    changeVersion(null)
    update(undefined)
    read(true)
    load({ day: next })
  }

  async function run(kind: 'save' | 'preview' | 'confirm' | 'adopt', index = 0) {
    if (!report || !data || busy) return
    fail('')
    notify('')
    wait(kind)
    try {
      if (kind === 'preview') {
        review(await briefings.preview(product, report))
      } else if (kind === 'confirm' && preview) {
        const saved = await briefings.confirm(product, preview.ticket)
        update(versions(data, saved))
        select(saved.id)
        notify('AI 简报已保存，请核对分析结果和引用。')
      } else {
        const saved = data.history.find(v => v.id === report.id) ?? await briefings.save(product, report)
        const next = versions(data, saved)
        update(next)
        if (kind === 'adopt') {
          const result = await briefings.adopt(product, saved.id, index)
          update(versions(next, result))
          mark(true)
          notify('已关联选题库。相同选题会保留原有状态。')
        } else notify('本地简报已保存，可在简报版本中回看。')
      }
    } catch (err) {
      const note = kind === 'confirm' ? ' 请先刷新并核对简报版本和模型用量。' : ''
      fail((err as Error).message + note)
    } finally {
      if (kind === 'confirm') review(undefined)
      wait('')
    }
  }

  return <>
    <div className="page-heading brief-heading">
      <div><h1>每日简报</h1><p>按北京时间整理已入库的情报，分析读者需求与选题机会。</p></div>
      <div className="intel-actions">
        <button className="icon" title="刷新简报" aria-label="刷新简报" disabled={busy}
          onClick={() => openDay(query.day)}><RefreshCw className={loading ? 'spin' : ''} /></button>
        <button className="button" disabled={!!action} onClick={() => back(adopted)}><ArrowLeft />返回情报库</button>
        <button className="button" disabled={!report || busy} onClick={() => report && exportBriefing(report)}
          title="包含情报摘要和来源，仅供内部使用"><Download />导出 Markdown</button>
      </div>
    </div>
    {error && <p className="error brief-message" role="alert">{error}</p>}
    {notice && <p className="intel-note brief-message" role="status"><CheckCircle2 />{notice}</p>}
    {!data ? <div className="empty">
      {loading ? <LoaderCircle className="spin" /> : <button className="button" onClick={() => openDay()}>读取今日简报</button>}
    </div> : <>
      <div className="brief-toolbar panel">
        <div className="brief-date">
          <button className="icon" aria-label="前一天" disabled={busy || data.day === '2000-01-01'}
            onClick={() => openDay(shift(data.day, -1))}><ChevronLeft /></button>
          <input aria-label="简报日期" type="date" min="2000-01-01" max={data.today} value={data.day} disabled={busy}
            onChange={e => { if (e.target.value && e.target.validity.valid) openDay(e.target.value) }} />
          <button className="icon" aria-label="后一天" disabled={busy || data.day === data.today}
            onClick={() => openDay(shift(data.day, 1))}><ChevronRight /></button>
          <button className="button small" disabled={busy || data.day === data.today} onClick={() => openDay()}>今天</button>
        </div>
        <label className="brief-history"><History />
          <select value={version ?? ''} disabled={busy} aria-label="简报版本"
            onChange={e => changeVersion(Number(e.target.value) || null)}>
            <option value="">实时整理 · 已保存 {data.history.length} 份</option>
            {data.history.map(row => <option key={row.id} value={row.id}>
              #{row.id} · {sourceLabel(row)} · {row.created_at.slice(5, 16).replace('T', ' ')}
            </option>)}
          </select>
        </label>
        <div className="intel-actions">
          {!live ? <button className="button small" disabled={busy} onClick={() => changeVersion(null)}>返回实时整理</button>
            : report && <>
              <button className={'button small' + (!data.provider && !ai ? ' primary' : '')}
                disabled={busy || !!report.id || full} onClick={() => run('save')}>
                {action === 'save' ? <LoaderCircle className="spin" /> : <Save />}{report.id ? '本版已保存' : '保存本地简报'}
              </button>
              {ai ? <button className="button small primary" disabled={busy} onClick={() => changeVersion(ai.id)}>
                <Sparkles />查看 AI 简报</button>
                : data.provider && <button className="button small primary" disabled={busy || full} onClick={() => run('preview')}>
                  {action === 'preview' ? <LoaderCircle className="spin" /> : <Sparkles />}预览 AI 简报</button>}
            </>}
        </div>
      </div>
      {live && report && <p className="brief-hint">{full ? '当天已保存 20 份简报，无法再保存新版本或发起 AI 分析。'
        : data.provider && !ai ? '本地整理免费。AI 简报使用' + data.provider.name + '，预览并确认后才会调用。'
          : ai ? '这组情报已有 AI 简报，可直接查看。' : '本地整理免费。如需 AI 分析，请在系统设置中配置策划模型后刷新。'}</p>}
      {!live && <p className="brief-hint">
        {report?.fingerprint !== data.local?.fingerprint ? '这是已保存的版本，项目定位或分析线索已变化。请先核对历史引用。'
          : '正在查看已保存的版本。'}
      </p>}
      <div className="brief-layout">
        {report ? <BriefingReport key={version ?? 'live'} report={report} disabled={busy || (!report.id && full)}
          adopt={index => run('adopt', index)} /> : <div className="panel empty">
          <Newspaper /><strong>当天暂无可分析的情报</strong>
          <p>可以返回情报库录入线索，或从 RSS 收件箱筛选后入库。</p>
          {data.history.length > 0 && <button className="button small" onClick={() => changeVersion(data.history[0].id)}>
            查看最近保存的版本</button>}
        </div>}
        <DayOverview data={data} report={report} disabled={busy} feeds={() => feeds(data.day)} />
      </div>
      <p className="brief-hint">跨日运行或启动时，系统会为昨日有情报的项目自动留存本地简报，无需调用模型。相同版本只保存一次。</p>
    </>}
    {preview && <ReviewCost briefing preview={preview} busy={busy} close={() => review(undefined)}
      background={() => {}} confirm={() => run('confirm')} />}
  </>
}
