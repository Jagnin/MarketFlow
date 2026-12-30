import { useEffect, useState } from 'react'
import { Archive, ChevronLeft, ChevronRight, Clock3, DatabaseBackup, History, LoaderCircle,
  RefreshCw, RotateCcw, ShieldCheck, SlidersHorizontal } from 'lucide-react'
import { dateText } from '../../shared/api'
import { system, type Backup, type BackupList, type BackupStatus } from './api'
import { BackupDialog, type BackupAction } from './BackupDialog'
import { space } from './space'
import '../../styles/backups.css'

const kinds = { manual: '手动', auto: '自动', 'pre-upgrade': '升级前', 'pre-restore': '恢复前' }
const pageSize = 20
type Filter = Backup['kind'] | ''
const beijing = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false,
})

export default function Backups() {
  const [list, update] = useState<BackupList>()
  const [status, setStatus] = useState<BackupStatus>()
  const [query, reload] = useState<{ offset: number; kind: Filter }>({ offset: 0, kind: '' })
  const [pending, wait] = useState<string | null>('refresh')
  const [confirm, ask] = useState<BackupAction>()
  const [error, fail] = useState('')
  const [message, notify] = useState('')
  const [verified, show] = useState<{name: string; schema_version: string}>()
  const busy = pending !== null
  const { offset, kind } = query
  const { schedule, pending: target, result } = status ?? {}

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    Promise.allSettled([system.backups(query.offset, query.kind, signal), system.backupStatus(signal)])
      .then(([data, state]) => {
        if (signal.aborted) return
        // A missing or inaccessible backups folder must not hide cancellation.
        if (state.status === 'fulfilled') setStatus(state.value)
        else { setStatus(undefined); fail(state.reason.message) }
        if (data.status === 'fulfilled') update(data.value)
        else fail(data.reason.message)
      })
      .finally(() => {
        if (!signal.aborted) wait(null)
      })
    return () => controller.abort()
  }, [query])

  function begin(action: string) {
    notify('')
    fail('')
    show(undefined)
    wait(action)
  }

  function refresh(start: number, filter = kind) {
    begin('refresh')
    update(undefined)
    reload({ offset: start, kind: filter })
  }

  async function submit(action: BackupAction) {
    if (busy) return
    begin(action.type)
    try {
      switch (action.type) {
        case 'backup':
          await system.backup()
          refresh(0, '')
          notify('备份已创建，并通过完整性校验。')
          return
        case 'schedule':
          setStatus(await system.schedule(action.plan))
          notify(action.plan.enabled ? '自动备份计划已保存。' : '已关闭自动备份，现有备份仍会保留。')
          break
        case 'restore':
          setStatus(await system.restore(action.item.name))
          break
        case 'cancel':
          setStatus(await system.cancelRestore(action.name))
          notify('已取消恢复，工作区保持不变。')
      }
    } catch (err) {
      fail((err as Error).message + ' 请刷新列表核对结果。')
    } finally {
      ask(undefined)
    }
    wait(null)
  }

  async function verify(name: string) {
    if (busy) return
    begin(name)
    try {
      show(await system.verify(name))
    } catch (err) {
      fail((err as Error).message)
    } finally { wait(null) }
  }

  return <div className="settings-stack backup-center">
    {target && <section className="panel settings-block backup-pending" role="status">
      <div className="settings-row">
        <h2><RotateCcw />待重启恢复</h2>
        <button className="button small" disabled={busy} onClick={() => ask({ type: 'cancel', name: target })}>取消恢复</button>
      </div>
      <code>{target}</code>
      <p>已暂停写入。请关闭所有工作台页面，安全退出并重新启动 MarketFlow。刷新网页不会执行恢复。要继续编辑，请先取消恢复。</p>
    </section>}
    {!target && result && <div className="backup-outcome" role={result.success ? 'status' : 'alert'}>
      <strong className={result.success ? 'settings-ok' : 'settings-warn'}>{result.message}</strong>
      <small>{dateText(result.at)} · {result.name}</small>
    </div>}
    <div className="settings-grid">
      <section className="panel settings-block backup-overview">
        <div className="settings-row">
          <h2><DatabaseBackup />本机数据库</h2>
          <button className="button primary small" disabled={busy || !list || !status || !!target} onClick={() => ask({ type: 'backup' })}>
            <Archive />创建备份
          </button>
        </div>
        <p className="muted">将所有项目中已保存的数据备份到本机 <code>backups</code> 文件夹。备份包含私人资料，未加密，请妥善保管。</p>
      </section>
      <section className="panel settings-block backup-overview">
        <div className="settings-row">
          <h2><Clock3 />自动备份{schedule && <span className={schedule.enabled ? 'pill' : 'muted'}>
            {schedule.enabled ? '已开启' : '未开启'}
          </span>}</h2>
          <button className="button small" disabled={busy || !schedule || !!target}
            onClick={() => schedule && ask({ type: 'schedule', plan: schedule })}><SlidersHorizontal />设置计划</button>
        </div>
        {schedule && <>
          {schedule.enabled ? <p>每天 {String(schedule.hour).padStart(2, '0')}:00 · 保留最近 {schedule.keep} 份
            {schedule.next_due && <small>下次 {beijing.format(new Date(schedule.next_due))}（北京时间）</small>}
          </p> : <p className="muted">按北京时间每天备份一次，错过计划会在下次启动时补备。可以设置保留的份数。</p>}
          {schedule.last_success && <small>最近自动备份　{dateText(schedule.last_success)}</small>}
          {schedule.last_error && <p role="alert" className="settings-warn">{schedule.last_error}</p>}
        </>}
      </section>
    </div>
    {message && <p role="status" className="settings-ok"><ShieldCheck />{message}</p>}
    {error && <p role="alert" className="error">{error}</p>}
    <section className="panel settings-block">
      <div className="settings-row">
        <h2><History />备份记录{list && <small>共 {list.total} 份</small>}</h2>
        <div className="backup-controls">
          <select aria-label="备份类型" disabled={busy} value={kind} onChange={e => refresh(0, e.target.value as Filter)}>
            <option value="">全部类型</option>
            {Object.entries(kinds).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
          <button className="button small" disabled={busy} onClick={() => refresh(0)}>
            <RefreshCw className={pending === 'refresh' ? 'spin' : ''} />刷新列表
          </button>
        </div>
      </div>
      {!list && busy && <p className="muted" role="status">正在读取备份…</p>}
      {list && !list.items.length && <p className="muted">{kind || offset ? '当前筛选或页码下没有备份。' :
        '暂无备份。创建第一份快照后，可以在这里检查文件完整性。'}</p>}
      {list && !!list.items.length && <ul className="backup-log">
        {list.items.map(item => <li key={item.name}>
          <div>
            <div className="backup-meta">
              <time dateTime={item.created_at}>{dateText(item.created_at)}</time>
              <small>{space(item.size_bytes)}</small>
              <span className="pill">{kinds[item.kind]}</span>
            </div>
            <code>{item.name}</code>
            {verified?.name === item.name && <p className="settings-ok" role="status">
              <ShieldCheck />校验通过 · 数据库版本 {verified.schema_version}
            </p>}
          </div>
          <div className="backup-controls">
            <button className="button small" disabled={busy} onClick={() => verify(item.name)}>
              {pending === item.name ? <LoaderCircle className="spin" /> : <ShieldCheck />}校验
            </button>
            <button className="button small" disabled={busy || !status || !!target}
              onClick={() => ask({ type: 'restore', item })}><RotateCcw />恢复</button>
          </div>
        </li>)}
      </ul>}
      {list && (offset > 0 || list.total > pageSize) && <div className="settings-row backup-pages">
        <button className="button small" disabled={busy || !offset} onClick={() => refresh(offset - pageSize)}>
          <ChevronLeft />上一页
        </button>
        <small>第 {1 + offset / pageSize} 页</small>
        <button className="button small" disabled={busy || offset + pageSize >= list.total}
          onClick={() => refresh(offset + pageSize)}>下一页<ChevronRight /></button>
      </div>}
    </section>
    {confirm && <BackupDialog action={confirm} busy={busy} close={() => ask(undefined)} submit={submit} />}
  </div>
}
