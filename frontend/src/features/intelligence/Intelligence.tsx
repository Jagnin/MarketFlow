import { useCallback, useEffect, useRef, useState } from 'react'
import { CheckCircle2, LayoutTemplate, LoaderCircle, Newspaper, Plus, RefreshCw, Rss, Sparkles, X } from 'lucide-react'
import type { Product } from '../../shared/api'
import { AsyncView } from '../../shared/AsyncView'
import { projects, type Profile } from '../projects/api'
import { channels } from '../review/api'
import type { Seed } from '../writing/Writer'
import type { Preview } from '../writing/api'
import { ReviewCost } from '../writing/ReviewCost'
import { targetFor } from '../writing/Targets'
import { intelligence, type Brief, type Desk, type Idea, type SignalInput } from './api'
import { IdeaList, ScheduleDialog } from './IdeaList'
import { SignalShelf } from './SignalShelf'
import { SignalForm } from './SignalForm'
import { Feeds } from './Feeds'
import { Briefing } from './Briefing'
import '../../styles/intelligence.css'
import '../../styles/feeds.css'

type Props = {
  product: Product
  write: (seed: Seed) => void
  calendar: (at?: string) => void
  guard: (dirty: boolean) => void
}

export default function Intelligence(props: Props) {
  const id = props.product.id
  const load = useCallback(async (signal: AbortSignal) => {
    const [initial, profile] = await Promise.all([intelligence.get(id, signal), projects.get(id, signal)])
    return { initial, profile }
  }, [id])

  return <div className="content intelligence">
    <AsyncView key={id} load={load}>{data => <Center {...props} {...data} />}</AsyncView>
  </div>
}

function Center({ product, initial, profile, guard, write, calendar }: Props & { initial: Desk; profile: Profile }) {
  const id = product.id
  const [data, update] = useState(initial)
  const [brief, edit] = useState<Brief>({
    signal_ids: [], audience: profile.audience, ...targetFor(profile.channels[0] || '小红书'),
  })
  const [creating, create] = useState(false)
  const [view, open] = useState<{ page: 'briefing' | 'feeds'; day?: string }>()
  const [shelfKey, resetShelf] = useState(0)
  const [plan, schedule] = useState<Idea>()
  const [tab, show] = useState<Idea['state']>('candidate')
  const [preview, review] = useState<Preview>()
  const [action, wait] = useState('')
  const [error, fail] = useState('')
  const [notice, notify] = useState('')
  const result = useRef<HTMLDivElement>(null)
  const busy = !!action
  const guarded = busy || !!plan || creating
  const selected = brief.signal_ids.flatMap(value => {
    const item = data.signals.find(s => s.id === value && !s.archived)
    return item ? [item] : []
  })
  const ready = !!selected.length && !!brief.audience.trim() && !busy
  const provider = data.provider

  useEffect(() => {
    if (!guarded) return
    const leave = (e: BeforeUnloadEvent) => e.preventDefault()
    guard(true)
    window.addEventListener('beforeunload', leave)
    return () => { guard(false); window.removeEventListener('beforeunload', leave) }
  }, [guarded, guard])

  function reset() {
    fail('')
    notify('')
  }

  function choose(value: number) {
    reset()
    const ids = brief.signal_ids
    edit({ ...brief, signal_ids: ids.includes(value) ? ids.filter(n => n !== value) : [...ids, value] })
  }

  async function run(name: string, send: () => Promise<Desk | Preview>, message = '', added?: SignalInput) {
    if (busy) return
    reset()
    wait(name)
    try {
      const next = await send()
      if ('ticket' in next) { review(next); return }
      update(next)
      const ids = brief.signal_ids.filter(n => next.signals.some(s => n === s.id && !s.archived))
      if (added) {
        const item = next.signals.find(s => s.title === added.title.trim() &&
          s.source === added.source.trim() && !data.signals.some(prior => prior.id === s.id))
        if (item && ids.length < 5) ids.push(item.id)
        resetShelf(key => key + 1)
      }
      edit({ ...brief, signal_ids: ids })
      create(false)
      schedule(undefined)
      if (name === 'schedule') show('saved')
      if (name === 'template' || name === 'confirm') {
        show('candidate')
        if (window.innerWidth <= 760) requestAnimationFrame(() => result.current?.scrollIntoView())
      }
      notify(message)
    } catch (err) {
      const note = name === 'confirm' ? ' 请先核对选题库及模型用量，再决定是否重新预览。' : ''
      fail((err as Error).message + note)
    } finally {
      if (name === 'confirm') review(undefined)
      wait('')
    }
  }

  function add() { reset(); create(true) }
  function back(adopted = false) {
    open(undefined)
    if (adopted) show('candidate')
    run('refresh', () => intelligence.get(id))
  }
  if (view?.page === 'feeds') return <Feeds product={id} guard={guard}
    backLabel={view.day ? '返回每日简报' : undefined}
    back={() => view.day ? open({ page: 'briefing', day: view.day }) : back()} />
  if (view?.page === 'briefing') return <Briefing product={id} guard={guard} day={view.day} back={back}
    feeds={day => open({ page: 'feeds', day })} />

  const completed = '选题已保存。请核对情报来源与事实，再决定是否写稿。'
  return <>
    <div className="page-heading">
      <div><h1>市场情报</h1><p>整理项目线索，选择 1 至 5 条情报生成内容选题。</p></div>
      <div className="intel-actions">
        <button className="icon" title="刷新情报与选题" aria-label="刷新情报与选题" disabled={busy}
          onClick={() => run('refresh', () => intelligence.get(id), '已刷新情报和选题。')}>
          <RefreshCw className={action === 'refresh' ? 'spin' : ''} />
        </button>
        <button className="button" disabled={busy} onClick={() => open({ page: 'briefing' })}><Newspaper />每日简报</button>
        <button className="button" disabled={busy} onClick={() => open({ page: 'feeds' })}><Rss />RSS 订阅</button>
        <button className="button primary" disabled={busy} onClick={add}><Plus />录入情报</button>
      </div>
    </div>
    <div className="intel-columns">
      <SignalShelf key={shelfKey} items={data.signals} today={data.now.slice(0, 10)}
        selected={brief.signal_ids} choose={choose} create={add}
        busy={busy} archive={item => run('archive', () => intelligence.archive(id, item),
          item.archived ? '情报已恢复。' : '已归档，已有选题的来源会保留。')} />
      <div className="intel-main">
        <section className="panel intel-generator" aria-label="智能选题">
          <div className="intel-row">
            <h2><Sparkles />智能选题</h2>
            <span className="pill">已选 {selected.length} / 5</span>
          </div>
          {selected.length ? <div className="intel-chips">
            {selected.map(s => <button key={s.id} title={s.title} aria-label={'移除选择 ' + s.title}
              disabled={busy} onClick={() => choose(s.id)}><span className="truncate">{s.title}</span><X /></button>)}
          </div> : <p className="muted">勾选情报库中的线索。情报用于选题，写稿时仍需单独选择可靠的资料。</p>}
          <div className="intel-inputs">
            <label>目标读者
              <input value={brief.audience} disabled={busy} required maxLength={60} placeholder="例如，在校大学生"
                onChange={e => edit({ ...brief, audience: e.target.value })} />
            </label>
            <label>目标平台
              <select value={brief.channel} disabled={busy}
                onChange={e => edit({ ...brief, ...targetFor(e.target.value) })}>
                {channels.map(c => <option key={c}>{c}</option>)}
              </select>
            </label>
            <label>稿件类型
              <select value={brief.kind} disabled={busy}
                onChange={e => edit({ ...brief, kind: e.target.value as Brief['kind'] })}>
                <option>短帖</option><option>短文</option>
              </select>
            </label>
          </div>
          <div className="intel-actions">
            <button className={'button small' + (provider ? '' : ' primary')} disabled={!ready}
              onClick={() => run('template', () => intelligence.template(id, brief), completed)}>
              {action === 'template' ? <LoaderCircle className="spin" /> : <LayoutTemplate />}本地模板生成
            </button>
            {provider && <button className="button small primary" disabled={!ready}
              onClick={() => run('preview', () => intelligence.preview(id, brief))}>
              {action === 'preview' ? <LoaderCircle className="spin" /> : <Sparkles />}预览 AI 选题
            </button>}
          </div>
          <small>模板免费离线使用。{provider ? '策划模型 · ' + provider.name + '，核对后确认调用。' :
            '如需 AI，在系统设置中配置策划模型后刷新。'}</small>
        </section>
        <div className="intel-results" ref={result}>
          {error && !creating && !plan && <p className="error" role="alert">{error}</p>}
          {notice && <p role="status" className="intel-note"><CheckCircle2 />{notice}</p>}
          <IdeaList data={data} busy={busy} tab={tab} show={value => { reset(); show(value) }} write={write}
            calendar={calendar} schedule={item => { reset(); schedule(item) }}
            move={(item, state) => run('move', () => intelligence.move(id, item, state),
              { saved: '选题已加入收藏。', dismissed: '已忽略，可在「已忽略」中恢复。', candidate: '选题已移回候选。' }[state])} />
        </div>
      </div>
    </div>
    {creating && <SignalForm product={id} today={data.now.slice(0, 10)} busy={busy} error={error}
      close={() => { reset(); create(false) }}
      save={item => run('add', () => intelligence.add(id, item), '情报已保存到本机。', item)} />}
    {plan && <ScheduleDialog item={plan} now={data.now} busy={busy} error={error}
      close={() => { reset(); schedule(undefined) }}
      save={at => run('schedule', () => intelligence.schedule(id, plan, at), '已加入内容日历，点击排期时间可查看。')} />}
    {preview && <ReviewCost intelligence preview={preview} busy={busy} close={() => review(undefined)}
      background={() => {}} confirm={() => run('confirm', () => intelligence.confirm(id, preview.ticket), completed)} />}
  </>
}
