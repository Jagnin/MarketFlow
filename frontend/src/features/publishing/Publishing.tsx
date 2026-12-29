import { useCallback, useEffect, useState } from 'react'
import { ClipboardCheck, Inbox, RefreshCw, ShieldCheck, UsersRound, X } from 'lucide-react'
import { AsyncView } from '../../shared/AsyncView'
import type { Focus } from '../calendar/api'
import { Channel } from '../review/Workbench'
import { keyOf, publishing, type Item, type Overview } from './api'
import { Publication, Thumbnail } from './Publication'

type Tab = 'queue' | 'records'
type Props = {
  product: number
  initialItem?: string
  schedule: (target: Focus) => void
  open: (id: number) => void
  review: () => void
  accounts: () => void
  guard: (active: boolean) => void
}

export function Publishing(props: Props) {
  const [reload, increment] = useState(0)
  const [selection, select] = useState({ id: props.initialItem, tab: 'queue' as Tab })
  const load = useCallback((signal: AbortSignal) => publishing.get(props.product, signal), [props.product])
  return <div className="content publishing">
    <AsyncView key={reload} load={load}>{initial => <Center {...props} initial={initial}
      initialItem={selection.id} defaultTab={selection.tab} reload={(tab, id) => {
        select({ tab, id })
        increment(n => n + 1)
      }} />}</AsyncView>
  </div>
}

function Center({ initial, initialItem, defaultTab, product, open, review, accounts, guard, reload, schedule }: Props & {
  initial: Overview
  defaultTab: Tab
  reload: (tab: Tab, id?: string) => void
}) {
  const [data, set] = useState(initial)
  const [tab, show] = useState<Tab>(() => initial.records.some(row => keyOf(row) === initialItem)
    ? 'records' : initial.queue.some(row => keyOf(row) === initialItem) ? 'queue' : defaultTab)
  const [id, select] = useState(initialItem)
  const [dirty, setDirty] = useState(false)
  const [busy, work] = useState(false)
  const [error, warn] = useState('')
  const [notice, notify] = useState('')
  const items = data[tab]
  const chosen = items.find(row => keyOf(row) === id)
  const item = chosen ?? items[0]
  const history = tab === 'records'

  useEffect(() => {
    if (!dirty && !busy) return
    function leave(e: BeforeUnloadEvent) { e.preventDefault(); e.returnValue = true }
    guard(true)
    window.addEventListener('beforeunload', leave)
    return () => { guard(false); window.removeEventListener('beforeunload', leave) }
  }, [guard, dirty, busy])

  function allowLeave() {
    return !busy && (!dirty || window.confirm('还有未保存的发布信息。放弃修改并继续？'))
  }

  function switchTo(next: Tab, key?: string) {
    if (tab === next && (!key || (chosen && key === keyOf(chosen)))) return
    if (!allowLeave()) return
    show(next)
    select(key)
    warn('')
    notify('')
  }

  async function change(action: () => Promise<Overview>, next: Tab, message: string) {
    if (busy || !item) return '操作进行中，请稍后再试。'
    warn('')
    notify('')
    work(true)
    try {
      const updated = await action()
      set(updated)
      select(keyOf(item))
      show(next)
      notify(message)
    } catch (err) {
      const reason = (err as Error).message
      warn(reason)
      return reason
    }
    finally { work(false) }
  }

  return <>
    <div className="page-heading">
      <h1>发布中心</h1>
      <div className="pub-safety"><ShieldCheck />本机辅助 · 不会自动发帖
        <button className="icon" disabled={busy} aria-label="刷新发布中心" title="刷新发布中心"
          onClick={() => allowLeave() && reload(tab, item && keyOf(item))}><RefreshCw /></button>
      </div>
    </div>
    <div className="pub-tabs" role="group" aria-label="发布进度">
      {(['queue', 'records'] as const).map(t => <button key={t} aria-pressed={tab === t} disabled={busy}
        onClick={() => switchTo(t)}>{t === 'queue' ? '发布队列' : '发布记录'}<span>{data[t].length}</span></button>)}
    </div>
    {id && !chosen && <p className="source-change pub-stale" role="status">
      刚才选中的版本已不在此列表。{item ? '已切换到第一项，请重新核对稿件和账号。' : '请在审核中心核对当前版本。'}
    </p>}
    {!item ? <section className="panel empty pub-empty">
      <Inbox /><h2>{history ? '暂无发布记录' : '暂无待发布稿件'}</h2>
      <p>{history ? '模拟发布或手动登记后，可在这里查看当时的内容，回填单篇数据。' :
        '每份稿件的最新版本获批后，会自动出现在这里。小红书稿件可在预览中打开发布助手。'}</p>
      <div className="desk-buttons">
        {history || data.records.length > 0 ?
          <button className="button" onClick={() => switchTo(history ? 'queue' : 'records')}>
            {history ? '查看发布队列' : '查看发布记录'}</button> :
          <button className="button" onClick={accounts}><UsersRound />去添加账号</button>}
        {!history && <button className="button primary" onClick={review}><ClipboardCheck />去审核中心</button>}
      </div>
    </section> : <div className="pub-layout">
      <Queue product={product} history={history} items={items} active={keyOf(item)} disabled={busy}
        choose={next => switchTo(tab, next)} />
      <section className="panel pub-detail" aria-label={history ? '发布记录详情' : '稿件发布预览'}>
        {notice && <div className="success" role="status">{notice}
          <button className="icon" onClick={() => notify('')} aria-label="关闭提示"><X /></button></div>}
        {error && <p className="error" role="alert">{error}</p>}
        <Publication key={tab + keyOf(item) + '-' + item.record?.version} product={product} item={item}
          open={open} destinations={data.accounts} setDirty={setDirty} busy={busy} change={change}
          schedule={() => schedule({ run: item.id, revision: item.revision })}
          added={updated => { set({ ...data, accounts: updated }); notify('已添加本机账号。') }} />
      </section>
    </div>}
  </>
}

function Queue({ product, history, items, active, choose, disabled }: {
  product: number
  history: boolean
  items: Item[]
  active: string
  choose: (id: string) => void
  disabled: boolean
}) {
  return <section className="panel pub-list" aria-label="选择稿件">
    <div className="pub-line"><h2>{history ? '全部记录' : '待发布'}</h2>
      <small>{history ? '最新记录在前' : '均已批准'}</small>
    </div>
    <select aria-label="切换稿件" value={active} disabled={disabled} onChange={e => choose(e.target.value)}>
      {items.map(row => <option value={keyOf(row)} key={keyOf(row)}>
        {row.record && (row.record.note_url ? '手动登记 · ' : '模拟 · ')}{row.channel} · {row.title || row.topic} · #{row.id} v{row.revision}
        {row.image_count > 1 && ' · ' + row.image_count + ' 张配图'}
      </option>)}
    </select>
    <div className="pub-items">
      {items.map(row => <button key={keyOf(row)} className="pub-item" aria-pressed={active === keyOf(row)}
        disabled={disabled} onClick={() => choose(keyOf(row))}>
        <Thumbnail product={product} item={row} />
        <span><strong>{row.title || row.topic}</strong>
          <span className="pub-meta"><Channel name={row.channel} />#{row.id} v{row.revision}
            {row.image_count > 1 && <span>{row.image_count} 张配图</span>}
            {row.record && <span>{row.record.note_url ? '手动登记' : '模拟'} · {row.record.metrics ? '已回填' : '待回填'}</span>}
          </span>
        </span>
      </button>)}
    </div>
  </section>
}
