import { useEffect, useState } from 'react'
import { Archive, DatabaseBackup, LoaderCircle, RefreshCw, ShieldCheck } from 'lucide-react'
import { dateText } from '../../shared/api'
import { Dialog } from '../../shared/Dialog'
import { system, type BackupList } from './api'
import { space } from './space'

export function Backups() {
  const [list, update] = useState<BackupList>()
  const [refresh, reload] = useState(0)
  const [pending, wait] = useState<string | null>('refresh')
  const [confirm, ask] = useState(false)
  const [error, fail] = useState('')
  const [message, notify] = useState('')
  const [verified, show] = useState<{name: string; schema_version: string}>()
  const busy = pending !== null

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    system.backups(signal).then(data => {
      if (!signal.aborted) update(data)
    }).catch(err => {
      if (!signal.aborted) fail(err.message)
    }).finally(() => {
      if (!signal.aborted) wait(null)
    })
    return () => controller.abort()
  }, [refresh])

  function begin(action: string) {
    notify('')
    fail('')
    show(undefined)
    wait(action)
  }

  async function create() {
    if (busy) return
    begin('backup')
    try {
      const item = await system.backup()
      notify('备份已创建，并通过完整性校验。')
      update(prev => prev
        ? { total: prev.total + 1, items: [item, ...prev.items].slice(0, 20) }
        : { total: 1, items: [item] })
    } catch (err) {
      fail((err as Error).message + ' 请刷新列表核对结果。')
    } finally {
      wait(null)
      ask(false)
    }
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

  return <div className="settings-stack">
    <section className="panel settings-block settings-banner">
      <div>
        <h2><DatabaseBackup />本机数据库</h2>
        <p className="muted">快照保存在数据目录的 <code>backups</code> 文件夹，仅包含已写入数据库的内容。</p>
        <p className="muted">备份含私人资料和账号数据，请妥善保管。恢复操作请使用本机维护工具。</p>
      </div>
      <button className="button primary" disabled={busy || !list} onClick={() => ask(true)}>
        <Archive />创建备份
      </button>
    </section>
    {message && <p role="status" className="settings-ok"><ShieldCheck />{message}</p>}
    {error && <p role="alert" className="error">{error}</p>}
    <section className="panel settings-block">
      <div className="settings-row">
        <h2>备份记录{list && <small>共 {list.total} 份{list.total > list.items.length && ' · 最近 20 份'}</small>}</h2>
        <button className="button small" disabled={busy} onClick={() => { begin('refresh'); reload(r => r + 1) }}>
          <RefreshCw className={pending === 'refresh' ? 'spin' : ''} />刷新列表
        </button>
      </div>
      {!list && busy && <p className="muted" role="status">正在读取备份…</p>}
      {list && !list.items.length && <p className="muted">暂无备份。创建第一份快照后，可以在这里检查文件完整性。</p>}
      {list && !!list.items.length && <ul className="backup-log">
        {list.items.map(item => <li key={item.name}>
          <div>
            <div className="backup-meta">
              <time dateTime={item.created_at}>{dateText(item.created_at)}</time>
              <small>{space(item.size_bytes)}</small>
              <span className="pill">{item.kind === 'manual' ? '手动' : '升级前'}</span>
            </div>
            <code>{item.name}</code>
            {verified?.name === item.name && <p className="settings-ok" role="status">
              <ShieldCheck />校验通过 · 数据库版本 {verified.schema_version}
            </p>}
          </div>
          <button className="button small" disabled={busy} onClick={() => verify(item.name)}>
            {pending === item.name ? <LoaderCircle className="spin" /> : <ShieldCheck />}校验
          </button>
        </li>)}
      </ul>}
    </section>
    {confirm && <Dialog title="创建本机备份" close={() => ask(false)} busy={busy}>
      <div className="settings-confirm">
        <p>确认将当前工作区的全部产品资料、稿件、配图、任务、账号记录和设置保存到新的数据库快照？</p>
        <p className="muted">备份不含 .env、模型文件和未保存的预览。文件仅保存在本机，请勿上传至公开仓库。</p>
        <div className="form-actions">
          <button className="button" data-focus disabled={busy} onClick={() => ask(false)}>取消</button>
          <button className="button primary" disabled={busy} onClick={create}>
            {busy && <LoaderCircle className="spin" />}确认创建
          </button>
        </div>
      </div>
    </Dialog>}
  </div>
}
