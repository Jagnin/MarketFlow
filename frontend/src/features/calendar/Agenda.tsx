import { CalendarCheck2, CalendarPlus, ChevronRight, PenLine, Plus } from 'lucide-react'
import { Channel } from '../review/Workbench'
import { dayName, overdue, stages, type Editing, type Entry, type View } from './entries'
import type { Plan } from './api'

export type Actions = {
  open: (id: number) => void
  publish: (key: string) => void
  compose: (plan: Plan) => void
  edit: (value: Editing) => void
}

type Props = { day: string; items: Entry[]; view: View; now: string; actions: Actions; filtered: boolean }

export function Agenda({ day, items, view, now, actions, filtered }: Props) {
  const side = view === 'month'
  const title = { month: dayName(day), agenda: '本月日程', late: '所有逾期计划', inbox: '未排期稿件' }[view]
  const empty = filtered ? '没有符合筛选条件的内容' : {
    month: '当天暂无安排', agenda: '本月暂无安排', late: '没有逾期计划', inbox: '目前没有待排期稿件',
  }[view]
  return <section className={'panel cal-agenda' + (side ? ' cal-side' : '')} aria-label="排期详情">
    <div className="cal-heading">
      <h2>{title}</h2><small>{items.length} 项</small>
      {side && <button className="icon" aria-label="在选中日期添加计划" title="在选中日期添加计划"
        onClick={() => actions.edit({})}><Plus /></button>}
    </div>
    {!items.length ? <div className="empty">
      <CalendarCheck2 /><strong>{empty}</strong>
      {!filtered && (side || view === 'agenda') && <>
        <p>可以先写一个选题，或给已有稿件安排时间。</p>
        <button className="button small" onClick={() => actions.edit({})}><CalendarPlus />添加计划</button>
      </>}
    </div> : <div className="cal-list" key={day}>
      {items.map((row, index) => {
        const date = row.at.slice(0, 10)
        return <div key={row.key}>
          {!side && date && date !== items[index - 1]?.at.slice(0, 10) &&
            <h3>{view === 'late' && date.slice(0, 4) + ' 年 '}{dayName(date)}</h3>}
          <EntryLine {...{ row, now, actions }} />
        </div>
      })}
    </div>}
  </section>
}

function EntryLine({ row, now, actions }: { row: Entry; now: string; actions: Actions }) {
  const { at, title, channel, kind, plan, record, draft, stage } = row
  const changed = stage === 'changed'
  const ready = stage === 'approved' && channel !== '通用'
  const late = overdue(row, now)
  const revision = record ?? plan
  return <article className="cal-entry" data-stage={stage} aria-label={title}>
    <div className="cal-line">
      {at && <time dateTime={at + '+08:00'}>{at.slice(11)}</time>}
      <span className="cal-status"><i />{stages[stage]}</span>
      {late && <span className="cal-due">已逾期</span>}
    </div>
    <div className="cal-brief">
      <strong>{title}</strong>
      <div className="cal-line">
        <Channel name={channel} /><small>{kind}</small>
        {revision?.run_id ? <small>#{revision.run_id} · v{revision.revision}</small> :
          draft && <small>#{draft.id} · v{draft.revision}</small>}
      </div>
      {changed && <p className="cal-warning">{draft ? '当前为 v' + draft.revision + '，' : ''}请重新关联稿件或取消原计划。</p>}
      {record && <p>{record.account_name} · {record.manual ? '本机登记时间，未经平台核验' : '仅本机模拟'}
        {!record.current && ' · 历史版本'}</p>}
      {record && plan && <p>原计划 {plan.planned_at.replace('T', ' ')}</p>}
      {plan?.campaign_name && <p className="cal-note">所属活动 · {plan.campaign_name}</p>}
      {plan?.note && <p className="cal-note">{plan.note}</p>}
    </div>
    <div className="cal-actions">
      {record ? <button className="button small" onClick={() => actions.publish(record.run_id + '-' + record.revision)}>
        查看发布记录<ChevronRight />
      </button> : <>
        {plan && <button className="button small" onClick={() => actions.edit({ plan })}><PenLine />
          {changed ? '重新关联' : '编辑计划'}</button>}
        {stage === 'idea' && plan && <button className="button small" onClick={() => actions.compose(plan)}>去写稿<ChevronRight /></button>}
        {draft && !record && <button className="button small" onClick={() => actions.open(draft.id)}>
          {stage === 'pending' ? '去审核' : '查看稿件'}
        </button>}
        {!plan && draft && <button className="button small primary" onClick={() => actions.edit({ draft })}>安排时间</button>}
        {plan && ready && draft && <button className="button small primary"
          onClick={() => actions.publish(draft.id + '-' + draft.revision)}>去发布中心</button>}
      </>}
    </div>
  </article>
}
