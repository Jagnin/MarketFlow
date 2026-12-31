import { useState } from 'react'
import { Dialog } from '../../shared/Dialog'
import { beijing } from '../calendar/entries'
import { statusNames } from '../review/api'
import { targetFor } from '../writing/Targets'
import { campaigns, type Campaign } from './api'
import { Actions, type FormProps } from './forms'

const sources = {
  topic: '新建选题', idea: '选题库', draft: '已有稿件', plan: '已有排期', record: '发布记录',
}
const hints = {
  topic: '保存后同步到内容日历，排期仅作提醒，不会自动发帖。',
  idea: '仅显示本活动平台的未排期选题。保存后自动收藏选题，并同步到内容日历。',
  draft: '仅显示本活动平台的未排期、未发布稿件。原有审核状态保持不变。',
  plan: '仅显示活动周期和平台范围内、尚未归属其他活动的日历排期。',
  record: '仅显示周期和平台范围内、没有排期和活动归属的发布记录。模拟发布不计入目标。',
}
type Source = keyof typeof sources

export function PlanForm({ campaign, ...props }: FormProps & { campaign: Campaign }) {
  const { product, data, busy, close, submit } = props
  const { channels, start_on, end_on } = campaign
  const [source, select] = useState<Source>('topic')
  const [id, choose] = useState(0)
  const [topic, write] = useState('')
  const [target, setTarget] = useState(() => targetFor(channels[0]))
  const today = data.now.slice(0, 10)
  const [day, setDay] = useState(today < start_on ? start_on : today > end_on ? end_on : today)
  const hour = Number(data.now.slice(11, 13))
  const [time, setTime] = useState(day !== today ? '10:00' : hour >= 23 ? '23:59' : String(hour + 1).padStart(2, '0') + ':00')
  const [note, setNote] = useState('')
  const planned_at = day + 'T' + time
  const allowed = (at: string) => at.slice(0, 10) >= start_on && at.slice(0, 10) <= end_on
  const link = source === 'plan' || source === 'record'
  const options = source === 'plan' ? data.plans.filter(p => allowed(p.planned_at)).map(p => ({
    ...p, description: p.planned_at.replace('T', ' '),
  })) : source === 'record' ? data.records.filter(r => allowed(beijing(Date.parse(r.created_at)))).map(r => ({
    ...r, description: (r.manual ? '手动登记' : '模拟发布') + ' · ' + beijing(Date.parse(r.created_at)).replace('T', ' '),
    topic: r.title || r.topic,
  })) : source === 'draft' ? data.drafts.map(d => ({
    ...d, description: statusNames[d.status] + ' · v' + d.revision, topic: d.title || d.topic,
  })) : source === 'idea' ? data.ideas.map(i => ({
    ...i, description: i.state === 'saved' ? '已收藏' : '候选',
  })) : []
  const choices = options.filter(item => channels.includes(item.channel))
  const selected = choices.find(item => item.id === id)

  function save() {
    const plan = data.plans.find(item => item.id === id)
    if (source === 'plan' && plan) {
      submit(() => campaigns.link(product, campaign, { plan_id: id, plan_version: plan.version }), '已关联日历排期')
      return
    }
    if (source === 'record') {
      submit(() => campaigns.link(product, campaign, { record_id: id }), '已关联发布记录')
      return
    }
    const idea = data.ideas.find(item => item.id === id)
    const draft = data.drafts.find(item => item.id === id)
    const input = source === 'idea' && idea ? { idea_id: id, idea_version: idea.version }
      : source === 'draft' && draft ? { run_id: id, revision: draft.revision, event_id: draft.event_id }
      : source === 'topic' ? { ...target, topic: topic.trim() } : undefined
    if (input) submit(() => campaigns.schedule(product, campaign, { planned_at, note, target: input }), '推广计划已加入内容日历')
  }

  return <Dialog title="添加推广计划" close={close} busy={busy}>
    <form className="campaign-form cp-wide" onSubmit={e => { e.preventDefault(); save() }}>
      <fieldset>
        <legend>计划来源</legend>
        <div className="cp-flex">{Object.entries(sources).map(([key, label]) =>
          <button key={key} type="button" aria-pressed={key === source}
            onClick={() => { select(key as Source); choose(0) }}>{label}</button>)}</div>
      </fieldset>
      <p className="form-hint">{hints[source]}</p>
      {source === 'topic' ? <>
        <label>写作主题<input value={topic} onChange={e => write(e.target.value)} maxLength={120} required /></label>
        <div className="cp-pair">
          <label>目标平台<select value={target.channel} onChange={e => setTarget(targetFor(e.target.value))}>
            {channels.map(channel => <option key={channel}>{channel}</option>)}
          </select></label>
          <label>稿件类型<select value={target.kind}
            onChange={e => setTarget({ ...target, kind: e.target.value as typeof target.kind })}>
            <option>短帖</option><option>短文</option>
          </select></label>
        </div>
      </> : <>
        <label>选择{sources[source]}<select value={id} disabled={!choices.length} onChange={e => choose(Number(e.target.value))}>
          <option value={0}>{choices.length ? '请选择' : '暂无符合条件的内容'}</option>
          {choices.map(item => <option key={item.id} value={item.id}>
            #{item.id} · {item.channel} · {item.description} · {item.topic}
          </option>)}
        </select></label>
        {selected && <div className="cp-selected"><strong>{selected.topic}</strong>
          <small>{selected.channel} · {selected.kind} · {selected.description}</small></div>}
      </>}
      {!link && <>
        <div className="cp-pair">
          <label>计划日期<input type="date" value={day} required min={start_on} max={end_on}
            onChange={e => setDay(e.target.value)} /></label>
          <label>计划时间（北京时间）<input type="time" value={time} required onChange={e => setTime(e.target.value)} /></label>
        </div>
        {day && time && planned_at < data.now && <p role="status" className="cp-warning">计划时间已过，保存后将显示为逾期。</p>}
        <label>备注<textarea value={note} placeholder="选填" rows={2} maxLength={300} onChange={e => setNote(e.target.value)} /></label>
      </>}
      <Actions {...props} disabled={source === 'topic' ? !topic.trim() : !selected}>{link ? '确认关联' : '保存计划'}</Actions>
    </form>
  </Dialog>
}
