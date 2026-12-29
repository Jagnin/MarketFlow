import { type KeyboardEvent } from 'react'
import { CalendarDays, ChevronLeft, ChevronRight } from 'lucide-react'
import { cells, dayName, overdue, shiftDay, shiftMonth, stages, validDay, type Entry } from './entries'

type Props = { day: string; now: string; select: (date: string) => void }
export function MonthPicker({ day, now, select }: Props) {
  const month = day.slice(0, 7)
  const previous = shiftMonth(day, -1)
  const next = shiftMonth(day, 1)
  return <div className="cal-picker">
    <button className="icon" aria-label="上个月" disabled={!validDay(previous)} onClick={() => select(previous)}><ChevronLeft /></button>
    <label>
      {day.slice(0, 4)} 年 {Number(day.slice(5, 7))} 月 <CalendarDays />
      <input aria-label="跳转月份" type="month" value={month} min="2000-01" max="2099-12"
        onChange={e => {
          const value = e.target.value
          if (value && e.target.validity.valid) select(value + '-01')
        }} />
    </label>
    <button className="icon" aria-label="下个月" disabled={!validDay(next)} onClick={() => select(next)}><ChevronRight /></button>
    <button className="button small" onClick={() => select(now.slice(0, 10))}>今天</button>
  </div>
}

export function MonthGrid({ day, now, select, items }: Props & { items: Entry[] }) {
  const month = day.slice(0, 7)
  const today = now.slice(0, 10)
  const byDay = new Map<string, Entry[]>()
  for (const item of items) {
    const key = item.at.slice(0, 10)
    if (!byDay.has(key)) byDay.set(key, [])
    byDay.get(key)!.push(item)
  }

  function move(e: KeyboardEvent<HTMLButtonElement>, date: string) {
    const delta = { ArrowUp: -7, ArrowDown: 7, ArrowLeft: -1, ArrowRight: 1 }[e.key]
    if (!delta) return
    e.preventDefault()
    const target = shiftDay(date, delta)
    if (!validDay(target)) return
    const group = e.currentTarget.parentElement!
    select(target)
    requestAnimationFrame(() => group.querySelector<HTMLButtonElement>('[data-day="' + target + '"]')?.focus())
  }

  return <section className="panel cal-sheet" aria-label="月历">
    <div className="cal-week" aria-hidden="true">{Array.from('一二三四五六日', s => <span key={s}>周{s}</span>)}</div>
    <div className="cal-cells">
      {cells(month).map(date => {
        const rows = byDay.get(date) ?? []
        const titles = rows.map(row => [row.at.slice(11), row.channel, row.title, stages[row.stage],
          overdue(row, now) && '已逾期'].filter(Boolean).join(' · '))
        return <button key={date} data-day={date} aria-pressed={date === day} tabIndex={date === day ? 0 : -1}
          aria-current={today === date ? 'date' : undefined} disabled={!validDay(date)}
          className={date.startsWith(month) ? '' : 'cal-adjacent'}
          aria-label={dayName(date) + (today === date ? ' 今天' : '') + '，' + rows.length + ' 项'}
          onClick={() => select(date)} onKeyDown={e => move(e, date)} title={titles.join('\n')}>
          <span className="cal-date"><time dateTime={date}>{Number(date.slice(8))}</time>
            {rows.length > 2 && <small>+{rows.length - 2}</small>}
          </span>
          <span className="cal-items">
            {rows.slice(0, 2).map(row => <span key={row.key} className="cal-chip"
              data-stage={row.stage} data-late={overdue(row, now)}>
              <i /><time>{row.at.slice(11)}</time><span className="truncate">{row.title}</span>
            </span>)}
          </span>
        </button>
      })}
    </div>
    <div className="cal-key">{Object.entries(stages).map(([key, text]) =>
      <span key={key} data-stage={key}><i />{text}</span>)}</div>
  </section>
}
