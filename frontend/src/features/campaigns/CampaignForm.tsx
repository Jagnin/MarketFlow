import { useState } from 'react'
import { Dialog } from '../../shared/Dialog'
import { shiftDay } from '../calendar/entries'
import { channels } from '../review/api'
import type { Profile } from '../projects/api'
import { campaigns, type Brief, type Campaign } from './api'
import { Actions, amountPattern, inFen, type FormProps } from './forms'

const toggle = <T,>(values: T[], value: T) =>
  values.includes(value) ? values.filter(item => item !== value) : [...values, value]

export function CampaignForm({ campaign, profile, ...props }: FormProps & { campaign?: Campaign; profile: Profile }) {
  const { product, data, busy, close, submit } = props
  const [name, rename] = useState(campaign?.name ?? '')
  const [goal, setGoal] = useState(campaign?.goal ?? (profile.goal.length <= 160 ? profile.goal : ''))
  const [audience, setAudience] = useState(campaign?.audience ?? (profile.audience.length <= 60 ? profile.audience : ''))
  const [start, setStart] = useState(campaign?.start_on ?? data.now.slice(0, 10))
  const [end, setEnd] = useState(campaign?.end_on ?? shiftDay(start, 6))
  const [selected, choose] = useState(campaign?.channels ?? profile.channels)
  const [ids, link] = useState(campaign?.signal_ids ?? [])
  const [term, search] = useState('')
  const sources = data.signals.filter(s => !s.archived || campaign?.signal_ids.includes(s.id))
  const signals = sources.filter(s => s.title.includes(term.trim()) || s.source.includes(term.trim()))
  const valid = name.trim() && goal.trim() && audience.trim() && selected.length
  const displaced = campaign?.progress.items.filter(item =>
    !selected.includes(item.channel) || [item.planned_at, item.published_at].some(at =>
      at && (at.slice(0, 10) < start || at.slice(0, 10) > end))).length
  const expenses = campaign?.expenses.filter(e => !e.voided && (e.spent_on < start || e.spent_on > end)).length

  return <Dialog title={campaign ? '编辑活动' : '新建活动'} close={close} busy={busy}>
    <form className="campaign-form cp-wide" onSubmit={e => {
      e.preventDefault()
      const form = new FormData(e.currentTarget)
      const brief: Brief = {
        name: name.trim(), goal: goal.trim(), audience: audience.trim(), channels: selected, start_on: start, end_on: end,
        budget_fen: inFen(String(form.get('budget'))), target_posts: Number(form.get('posts')),
        target_views: form.get('views') ? Number(form.get('views')) : null, signal_ids: ids,
      }
      submit(() => campaigns.save(product, campaign, brief), campaign ? '活动已更新' : '活动已创建，可添加推广计划')
    }}>
      <label>活动名称<input data-focus value={name} maxLength={60} onChange={e => rename(e.target.value)} required
        placeholder="如校园读书周" /></label>
      <label>推广目标<input value={goal} maxLength={160} required onChange={e => setGoal(e.target.value)}
        placeholder="希望通过这次活动达成什么？" /></label>
      <label>目标受众<input value={audience} maxLength={60} required onChange={e => setAudience(e.target.value)} /></label>
      <div className="cp-pair">
        <label>开始日期<input type="date" required min="2000-01-01" max="2099-12-31" value={start}
          onChange={e => setStart(e.target.value)} /></label>
        <label>结束日期<input type="date" required min={start || '2000-01-01'} max="2099-12-31" value={end}
          onChange={e => setEnd(e.target.value)} /></label>
      </div>
      <fieldset>
        <legend>推广平台 <small>至少选一个</small></legend>
        <div className="cp-flex">{channels.map(channel =>
          <button key={channel} type="button" aria-pressed={selected.includes(channel)}
            onClick={() => choose(toggle(selected, channel))}>{channel}</button>)}</div>
      </fieldset>
      <div className="cp-pair cp-targets">
        <label>目标篇数<input name="posts" type="number" required min="1" max="10000" defaultValue={campaign?.target_posts ?? 1} /></label>
        <label>目标浏览量<input name="views" type="number" min="1" max="1000000000" placeholder="选填"
          defaultValue={campaign?.target_views ?? ''} /></label>
        <label>预算（元）<input name="budget" required inputMode="decimal" pattern={amountPattern}
          title="最多 7 位整数和 2 位小数" defaultValue={((campaign?.budget_fen ?? 0) / 100).toFixed(2)} /></label>
      </div>
      <details>
        <summary>关联情报 <small>已选 {ids.length} / 10 · 选填</small></summary>
        {!!sources.length && <input type="search" value={term} aria-label="查找情报" placeholder="按标题或来源查找"
          onChange={e => search(e.target.value)} />}
        <div className="cp-signals">
          {signals.map(s => <label key={s.id}>
            <input type="checkbox" checked={ids.includes(s.id)} disabled={ids.length >= 10 && !ids.includes(s.id)}
              onChange={() => link(toggle(ids, s.id))} />
            <span>{s.title} <small>{s.archived ? '已归档' : s.observed_on} · {s.source}</small></span>
          </label>)}
          {!signals.length && <small>{sources.length ? '未找到相关情报' : '可在市场情报录入线索后再来关联。'}</small>}
        </div>
      </details>
      {!!displaced && <p className="cp-warning" role="status">
        调整后有 {displaced} 项计划或发布记录超出活动范围，仍会计入统计。
      </p>}
      {!!expenses && <p className="error" role="alert">有 {expenses} 笔费用超出新周期，请调整日期后再保存。</p>}
      <Actions {...props} disabled={!valid || !!expenses}>{campaign ? '保存修改' : '创建活动'}</Actions>
    </form>
  </Dialog>
}
