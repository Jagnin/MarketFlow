import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { CalendarDays, Clock3, Inbox, List, Plus, RefreshCw, X } from 'lucide-react'
import { AsyncView } from '../../shared/AsyncView'
import { channels } from '../review/api'
import type { Seed } from '../writing/Writer'
import { calendar, type CalendarData, type CalendarFocus } from './api'
import { beijing, entries, overdue, stages, startAt, type Entry, type View } from './entries'
import { Agenda, type Actions } from './Agenda'
import { MonthGrid, MonthPicker } from './MonthGrid'
import { PlanDialog } from './PlanDialog'
import '../../styles/calendar.css'

type Props = Pick<Actions, 'open' | 'publish'> & {
  product: number
  focus?: CalendarFocus
  guard: (value: boolean) => void
  write: (source: Seed) => void
}

export default function Calendar(props: Props) {
  const load = useCallback((signal: AbortSignal) => calendar.get(props.product, signal), [props.product])
  return <div className="content calendar-page">
    <AsyncView load={load}>{data => <Planner {...props} initial={data} />}</AsyncView>
  </div>
}

function useClock(timestamp: string) {
  const [clock, setClock] = useState(() => beijing(Date.parse(timestamp)))
  useEffect(() => {
    // Follow the server's Beijing clock even when the browser uses a different zone.
    const offset = Date.parse(timestamp) - Date.now()
    function tick() { setClock(beijing(Date.now() + offset)) }
    tick()
    const timer = window.setInterval(tick, 15000)
    document.addEventListener('visibilitychange', tick)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', tick)
    }
  }, [timestamp])
  return clock
}

function Planner({ product, focus, guard, open, publish, write, initial }: Props & { initial: CalendarData }) {
  const [start] = useState(() => focus && 'day' in focus
    ? { day: focus.day, editing: undefined, message: undefined } : startAt(initial, focus))
  const [data, setData] = useState(initial)
  const [day, setDay] = useState(start.day)
  const [view, setView] = useState<View>('month')
  const [editing, edit] = useState(start.editing)
  const [message, notify] = useState(start.message)
  const [error, warn] = useState('')
  const [loading, setLoading] = useState(false)
  const [channel, setChannel] = useState('')
  const [stage, setStage] = useState('')
  const current = useRef<AbortController | undefined>(undefined)
  const now = useClock(data.now)
  const { dated, inbox } = useMemo(() => entries(data), [data])
  const monthView = view === 'month'
  const hasDate = monthView || view === 'agenda'
  const matches = (row: Entry) => (!channel || channel === row.channel) && (!stage || row.stage === stage)
  const late = dated.filter(entry => overdue(entry, now))
  const shown = (view === 'inbox' ? inbox : view === 'late' ? late : dated).filter(matches)
  const items = hasDate ? shown.filter(e => e.at.startsWith(monthView ? day : day.slice(0, 7))) : shown
  const actions: Actions = {
    open, publish, edit: value => { current.current?.abort(); setLoading(false); edit(value) },
    compose: ({ id, version, planned_at, topic, channel, kind }) =>
      write({ topic, channel, kind, origin: { id, version, planned_at } }),
  }

  useEffect(() => () => current.current?.abort(), [])

  async function refresh() {
    current.current?.abort()
    const controller = new AbortController()
    current.current = controller
    setLoading(true)
    warn('')
    notify(undefined)
    try {
      const next = await calendar.get(product, controller.signal)
      if (!controller.signal.aborted) setData(next)
    } catch (err) {
      if (!controller.signal.aborted) warn((err as Error).message)
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }

  function saved(next: CalendarData, date: string, notice: string) {
    setData(next)
    setDay(date)
    setView('month')
    setStage('')
    setChannel('')
    edit(undefined)
    notify(notice)
    warn('')
  }

  function switchView(next: View) {
    if (view !== next && (next === 'late' || next === 'inbox' || !hasDate)) {
      setStage('')
      setChannel('')
    }
    setView(next)
    notify(undefined)
  }

  return <>
    <div className="page-heading">
      <div>
        <h1>内容日历</h1>
        <p>北京时间 · 到期仅在日历内提醒，发布仍需人工确认。</p>
      </div>
      <div className="desk-buttons">
        <button className="button" title="刷新日历" aria-label="刷新日历" disabled={loading}
          onClick={refresh}><RefreshCw className={loading ? 'spin' : ''} /></button>
        <button className="button primary" onClick={() => actions.edit({})}><Plus />新建计划</button>
      </div>
    </div>
    <div className="cal-tools">
      <div className="segmented" role="group" aria-label="日历视图">
        <button aria-pressed={monthView} onClick={() => switchView('month')}><CalendarDays />月历</button>
        <button aria-pressed={view === 'agenda'} onClick={() => switchView('agenda')}><List />日程</button>
        <button aria-pressed={view === 'inbox'} onClick={() => switchView('inbox')}>
          <Inbox />未排期 <span>{inbox.length}</span>
        </button>
        <button aria-pressed={view === 'late'} data-past={!!late.length} onClick={() => switchView('late')}>
          <Clock3 />逾期 <span>{late.length}</span>
        </button>
      </div>
      <div className="cal-filters">
        <select aria-label="筛选平台" value={channel} onChange={e => setChannel(e.target.value)}>
          <option value="">全部平台</option>{channels.map(c => <option key={c}>{c}</option>)}
        </select>
        <select aria-label="筛选状态" value={stage} onChange={e => setStage(e.target.value)}>
          <option value="">全部状态</option>
          {Object.entries(stages).filter(([key]) => hasDate || (view === 'inbox'
            ? ['draft', 'pending', 'approved'].includes(key) : !['manual', 'simulation'].includes(key)))
            .map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        {(channel || stage) && <button className="icon" aria-label="清除日历筛选" title="清除日历筛选"
          onClick={() => { setChannel(''); setStage('') }}><X /></button>}
      </div>
    </div>
    {message && <div className="cal-notice" role="status">
      {message}<button className="icon" aria-label="关闭提示" onClick={() => notify(undefined)}><X /></button>
    </div>}
    {error && <p role="alert" className="error">{error} 当前保留上次读取的内容，请刷新后再操作。</p>}
    {hasDate && <div className="cal-period">
      <MonthPicker day={day} now={now} select={date => { setDay(date); notify(undefined) }} />
      <small>本月 {shown.filter(e => e.at.startsWith(day.slice(0, 7))).length} 项</small>
    </div>}
    <div className={monthView ? 'cal-layout' : ''}>
      {monthView && <MonthGrid day={day} now={now} items={shown}
        select={date => { setDay(date); notify(undefined) }} />}
      <Agenda {...{ day, items, view, now, actions }} filtered={!!channel || !!stage} />
    </div>
    {editing && <PlanDialog {...editing} product={product} data={{ ...data, now }} date={hasDate ? day : now.slice(0, 10)}
      guard={guard} close={() => edit(undefined)} saved={saved} />}
  </>
}
