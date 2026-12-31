import { useCallback, useEffect, useState } from 'react'
import {
  Archive, ArchiveRestore, CalendarDays, ChartColumn, CheckCircle2, ChevronDown, ListChecks, Megaphone,
  Pencil, Plus, Radar, RefreshCw, Search, UsersRound, Wallet, X,
} from 'lucide-react'
import { AsyncView } from '../../shared/AsyncView'
import { projects, type Profile } from '../projects/api'
import { campaigns, states, type Desk } from './api'
import { CampaignForm } from './CampaignForm'
import { ConfirmForm, ExpenseForm, type Action, type FormProps } from './forms'
import { PlanForm } from './PlanForm'
import { Plans, type Destinations, type SectionProps } from './Plans'
import { Costs, Results, Sources, Summary } from './Report'
import '../../styles/campaigns.css'

type Props = Destinations & {
  product: number
  intelligence: () => void
  guard: (dirty: boolean) => void
}

export default function Campaigns(props: Props) {
  const load = useCallback(async (signal: AbortSignal) => {
    const [initial, profile] = await Promise.all([campaigns.get(props.product, signal), projects.get(props.product, signal)])
    return { initial, profile }
  }, [props.product])
  return <div className="content campaigns">
    <AsyncView load={load}>{result => <Center {...result} {...props} />}</AsyncView>
  </div>
}

function Center({ initial, profile, product, guard, ...links }: Props & { initial: Desk; profile: Profile }) {
  const [data, update] = useState(initial)
  const storageKey = 'mf.campaign.' + product
  const [selected, select] = useState(() => Number(sessionStorage.getItem(storageKey)))
  const [filter, setFilter] = useState(() => initial.campaigns.find(c => c.id === selected)?.archived ? 'archived' : '')
  const [term, search] = useState('')
  const [action, open] = useState<Action>()
  const [error, fail] = useState('')
  const [notice, notify] = useState('')
  const [busy, wait] = useState(false)
  const guarded = !!action || busy
  const visible = data.campaigns.filter(c =>
    (filter === 'archived' ? c.archived : !c.archived && (!filter || c.state === filter))
    && [c.name, c.goal, c.audience, ...c.channels].some(text => text.toLowerCase().includes(term.trim().toLowerCase())))
  const campaign = visible.find(c => c.id === selected) ?? visible[0]

  useEffect(() => {
    if (campaign) sessionStorage.setItem(storageKey, String(campaign.id))
  }, [storageKey, campaign?.id])
  useEffect(() => {
    if (!guarded) return
    const leave = (e: BeforeUnloadEvent) => e.preventDefault()
    guard(true)
    window.addEventListener('beforeunload', leave)
    return () => { guard(false); window.removeEventListener('beforeunload', leave) }
  }, [guarded, guard])
  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => notify(''), 3000)
    return () => clearTimeout(timer)
  }, [notice])

  function dialog(next?: Action) {
    open(next)
    fail('')
    notify('')
  }

  async function submit(send: () => Promise<Desk>, message: string) {
    if (busy) return
    wait(true)
    fail('')
    try {
      const next = await send()
      update(next)
      if (action) {
        const saved = action === 'create' ? next.campaigns.find(c => !data.campaigns.some(old => old.id === c.id))
          : next.campaigns.find(c => c.id === campaign?.id)
        if (saved) {
          select(saved.id)
          if (action === 'create' || action === 'archive' || action === 'edit') search('')
          if (saved.archived) setFilter('archived')
          else if (action === 'create' || filter !== saved.state) setFilter('')
        }
      }
      dialog()
      notify(message)
    } catch (err) {
      fail((err as Error).message)
    } finally {
      wait(false)
    }
  }

  const form: FormProps = { product, data, error, busy, close: () => dialog(), submit }
  return <>
    <div className="page-heading">
      <div><h1>营销活动</h1><p>按活动统筹选题、排期与预算。所有发布均需人工确认。</p></div>
      <div className="cp-flex">
        <button className="button cp-refresh" disabled={busy} aria-label="刷新活动" title="刷新活动"
          onClick={() => submit(() => campaigns.get(product), '活动数据已刷新')}><RefreshCw className={busy ? 'spin' : ''} /></button>
        <button className="button primary" disabled={busy} onClick={() => dialog('create')}><Plus />新建活动</button>
      </div>
    </div>
    {error && !action && <p className="error" role="alert">{error}</p>}
    {!data.campaigns.length ? <section className="panel empty">
      <Megaphone /><h2>创建第一个营销活动</h2>
      <p>设定推广目标和周期，选择平台，随后就能把内容日历里的排期归入活动。</p>
      <button className="button" disabled={busy} onClick={() => dialog('create')}><Plus />创建活动</button>
    </section> : <div className="cp-grid" inert={busy}>
      <section className="panel cp-list" aria-label="活动列表">
        <div className="cp-between">
          <h2>活动列表 <small>{visible.length}</small></h2>
          <select aria-label="筛选活动" value={filter} onChange={e => setFilter(e.target.value)}>
            <option value="">全部活动</option>
            {Object.entries(states).map(([key, label]) => <option value={key} key={key}>{label}</option>)}
            <option value="archived">已归档</option>
          </select>
        </div>
        <label className="search">
          <Search /><input type="search" placeholder="搜索活动、平台或受众" aria-label="搜索活动"
            value={term} onChange={e => search(e.target.value)} />
        </label>
        <div className="cp-cards">
          {visible.map(item => <button key={item.id} aria-pressed={campaign?.id === item.id} onClick={() => select(item.id)}>
            <div className="cp-between">
              <span className="cp-state" data-stage={item.state}>{states[item.state]}</span>
              <small>{item.start_on.slice(5)} 至 {item.end_on.slice(5)}</small>
            </div>
            <strong>{item.name}</strong>
            <progress aria-label="手动登记篇数" max={item.target_posts} value={item.progress.manual} />
            <div className="cp-between">
              <small>已登记 {item.progress.manual} / {item.target_posts} 篇</small>
              {item.progress.overdue > 0 && <small className="cp-alert">{item.progress.overdue} 项逾期</small>}
            </div>
          </button>)}
        </div>
        {campaign && <select className="cp-mobile" aria-label="选择活动" value={campaign.id} onChange={e => select(Number(e.target.value))}>
          {visible.map(item => <option value={item.id} key={item.id}>{item.name} · {states[item.state]}</option>)}
        </select>}
      </section>
      {campaign ? <Detail key={campaign.id} {...links} campaign={campaign} data={data}
        readonly={campaign.archived || campaign.state === 'completed'} open={dialog} />
        : <div className="panel empty"><Search />没有符合条件的活动
          <button className="button small" onClick={() => { setFilter(''); search('') }}>查看未归档活动</button>
        </div>}
    </div>}
    {notice && <div className="toast" role="status"><CheckCircle2 />{notice}
      <button className="icon" aria-label="关闭提示" onClick={() => notify('')}><X /></button></div>}
    {(action === 'create' || action === 'edit') && <CampaignForm {...form}
      profile={profile} campaign={action === 'create' ? undefined : campaign} />}
    {campaign && action === 'plan' && <PlanForm {...form} campaign={campaign} />}
    {campaign && action === 'expense' && <ExpenseForm {...form} campaign={campaign} />}
    {campaign && (action === 'archive' || action === 'state' || typeof action === 'object') &&
      <ConfirmForm {...form} campaign={campaign} action={action} />}
  </>
}

const tabs = [
  ['推广计划', ListChecks], ['预算与费用', Wallet], ['成效分析', ChartColumn], ['关联情报', Radar],
] as const

function Detail({ data, intelligence, ...props }: Omit<Props, 'product' | 'guard'> & SectionProps & { data: Desk }) {
  const { campaign, readonly, open } = props
  const { archived, state, start_on, end_on, progress, signal_ids } = campaign
  const [tab, show] = useState(0)
  const outside = progress.items.filter(i => i.outside).length
  const late = data.now.slice(0, 10) > end_on && !readonly
  return <div className="cp-detail">
    <section className="panel cp-brief" aria-label="活动详情">
      <div className="cp-between">
        <div className="cp-flex">
          <button className="cp-state" data-stage={state} onClick={() => open('state')} aria-label="调整活动状态" disabled={archived}>
            {states[state]}{!archived && <ChevronDown />}
          </button>
          <small><CalendarDays />{start_on} 至 {end_on}</small>
        </div>
        <div className="cp-flex">
          {!readonly && <button className="button small" onClick={() => open('edit')}><Pencil />编辑活动</button>}
          <button className="icon" title={archived ? '恢复活动' : '归档活动'} aria-label={archived ? '恢复活动' : '归档活动'}
            onClick={() => open('archive')}>{archived ? <ArchiveRestore /> : <Archive />}</button>
        </div>
      </div>
      <h2>{campaign.name}</h2>
      <p>{campaign.goal}</p>
      <div className="cp-flex">
        <small><UsersRound />{campaign.audience}</small>
        {campaign.channels.map(c => <span className="pill" key={c}>{c}</span>)}
      </div>
      <Summary campaign={campaign} />
      {readonly && <p className="form-hint">{archived ? '已归档，恢复活动后可继续管理。' : '已完成，如需编辑请先调整活动状态。'}</p>}
      {(late || !!outside) && <p className="cp-warning">
        {late && '活动周期已结束，请核对完成情况。'}{!!outside && outside + ' 项内容超出活动周期或平台范围，仍计入统计。'}
      </p>}
    </section>
    <div className="panel">
      <div className="cp-tabs">
        {tabs.map(([label, Icon], index) => <button key={label} aria-pressed={tab === index} onClick={() => show(index)}>
          <Icon />{label}
        </button>)}
      </div>
      {tab === 0 && <Plans {...props} />}
      {tab === 1 && <Costs {...props} today={data.now.slice(0, 10)} />}
      {tab === 2 && <Results campaign={campaign} />}
      {tab === 3 && <Sources signals={data.signals.filter(s => signal_ids.includes(s.id))} intelligence={intelligence} />}
    </div>
  </div>
}
