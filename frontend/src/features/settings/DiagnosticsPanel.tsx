import { useState } from 'react'
import { Activity, Box, HardDrive, LoaderCircle, ShieldCheck } from 'lucide-react'
import { dateText } from '../../shared/api'
import { system, type Diagnostics, type Overview } from './api'
import { space } from './space'

export function DiagnosticsPanel({ overview }: { overview?: Overview }) {
  const [data, update] = useState<Diagnostics>()
  const [busy, wait] = useState(false)
  const [error, fail] = useState('')

  async function diagnose() {
    if (busy) return
    wait(true)
    fail('')
    update(undefined)
    try {
      update(await system.diagnose())
    } catch (err) {
      fail((err as Error).message)
    } finally { wait(false) }
  }

  return <div className="settings-stack">
    <section className="panel settings-block settings-banner">
      <div>
        <h2><Activity />本机诊断</h2>
        <p className="muted">快速检查数据库、结构版本与外键关联，读取磁盘余量和任务数。</p>
        <p className="muted">仅检查本机服务。不连接外部平台，不调用模型。</p>
      </div>
      <button className="button primary" disabled={busy} onClick={diagnose}>
        {busy ? <LoaderCircle className="spin" /> : <Activity />}{busy ? '正在检查…' : '运行诊断'}
      </button>
    </section>
    {error && <p className="error" role="alert">{error}</p>}
    {data && <p className="settings-ok" role="status">
      <ShieldCheck />诊断通过 · {dateText(data.checked_at)}
    </p>}
    <div className="settings-grid">
      <section className="panel settings-block">
        <h2><Box />版本信息</h2>
        <dl className="diagnosis-info">
          <dt>MarketFlow</dt><dd>{data?.app_version ?? overview?.app_version ?? '—'}</dd>
          <dt>数据库结构</dt><dd>{data?.schema_version ?? overview?.schema_version ?? '—'}</dd>
          {data && <>
            <dt>Python</dt><dd>{data.python_version}</dd>
            <dt>SQLite</dt><dd>{data.sqlite_version}</dd>
          </>}
        </dl>
      </section>
      <section className="panel settings-block">
        <h2><HardDrive />工作区状态</h2>
        {data ? <dl className="diagnosis-info">
          <dt>数据库大小</dt><dd>{space(data.database_bytes)}</dd>
          <dt>可用磁盘空间</dt><dd>{space(data.free_bytes)}</dd>
          <dt>进行中的任务</dt><dd>{data.active_jobs} 个</dd>
        </dl> : <p className="muted">{busy ? '正在读取本机信息…' : '运行诊断后，这里会显示检查当时的工作区状态。'}</p>}
      </section>
    </div>
  </div>
}
