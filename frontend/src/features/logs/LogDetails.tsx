import { useState } from 'react'
import { CircleAlert, Copy, Download, Info, LoaderCircle, ShieldCheck, TriangleAlert } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { exportReport, levels, sources, type Filters, type Level, type LogEvent } from './api'

const icons = { error: CircleAlert, warning: TriangleAlert, info: Info }
const timestamp = new Intl.DateTimeFormat('zh-CN', {
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
  hourCycle: 'h23',
})

function LevelTag({ level }: { level: Level }) {
  const Icon = icons[level]
  return <span className="event-level" data-level={level}><Icon />{levels[level]}</span>
}

export function EventRow({ item, open }: { item: LogEvent; open: () => void }) {
  return <li className="event-row">
    <LevelTag level={item.level} />
    <div className="event-body">
      <p>{item.message}</p>
      <div className="event-meta">
        <span>{sources[item.source]}</span>
        {item.job_id != null && <span>任务 #{item.job_id}</span>}
        {item.status != null && <span>HTTP {item.status}</span>}
        <code>{item.code}</code>
        {item.trace_id && <span>追踪号 <code>{item.trace_id}</code></span>}
      </div>
    </div>
    <time dateTime={item.at}>{timestamp.format(new Date(item.at))}</time>
    <button className="button small" onClick={open}>查看详情</button>
  </li>
}

export function EventDetails({ item, close }: { item: LogEvent; close: () => void }) {
  const [notice, message] = useState('')

  async function copy() {
    if (!item.trace_id) return
    try {
      await navigator.clipboard.writeText(item.trace_id)
      message('追踪号已复制')
    } catch {
      message('复制失败，请手动选择上方追踪号。')
    }
  }

  return <Dialog title="日志详情" close={close}>
    <div className="event-detail">
      <div className="event-summary"><LevelTag level={item.level} /><strong>{item.message}</strong></div>
      <dl>
        <dt>记录时间</dt><dd><time dateTime={item.at}>{timestamp.format(new Date(item.at))}</time></dd>
        <dt>来源</dt><dd>{sources[item.source]}</dd>
        <dt>事件代码</dt><dd><code>{item.code}</code></dd>
        {item.trace_id && <><dt>追踪号</dt><dd><code>{item.trace_id}</code></dd></>}
        {item.job_id != null && <><dt>任务编号</dt><dd>#{item.job_id}</dd></>}
        {item.status != null && <><dt>HTTP 状态</dt><dd>{item.status}</dd></>}
        {item.elapsed_ms != null && <><dt>耗时</dt><dd>{item.elapsed_ms.toLocaleString('zh-CN')} 毫秒</dd></>}
      </dl>
      {item.hint && <div className="event-advice"><strong>处理建议</strong><p>{item.hint}</p></div>}
      {notice && <p className="muted" role="status">{notice}</p>}
      <div className="form-actions">
        {item.trace_id && <button className="button" onClick={copy}><Copy />复制追踪号</button>}
        <button className="button primary" onClick={close}>知道了</button>
      </div>
    </div>
  </Dialog>
}

export function ReportDialog({ filters, total, close, sent }: {
  filters: Filters; total: number; close: () => void; sent: () => void
}) {
  const [busy, wait] = useState(false)
  const [error, fail] = useState('')

  async function save() {
    if (busy) return
    wait(true)
    fail('')
    try {
      await exportReport(filters)
      sent()
    } catch (err) {
      fail((err as Error).message)
      wait(false)
    }
  }

  return <Dialog title="导出诊断报告" close={close} busy={busy}>
    <div className="event-detail">
      <p>JSON 报告包含软件版本、数据库可用性检查结果和符合当前筛选条件的最新日志。</p>
      <div className="event-advice">
        <strong>当前匹配 {total} 条 · 最多导出 100 条</strong>
        <p>近 {filters.days} 天 · {filters.level ? levels[filters.level] : '全部级别'} · {filters.source ? sources[filters.source] : '全部来源'}
          {filters.q && ' · 已按关键词筛选'}</p>
      </div>
      <p className="form-hint"><ShieldCheck />报告仅下载到本机，不含密钥、稿件、账号资料或私人路径。分享前请检查事件时间和相关编号。</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="form-actions">
        <button className="button" data-focus onClick={close} disabled={busy}>取消</button>
        <button className="button primary" onClick={save} disabled={busy}>
          {busy ? <LoaderCircle className="spin" /> : <Download />}{busy ? '正在生成…' : '确认导出'}
        </button>
      </div>
    </div>
  </Dialog>
}
