import { useState } from 'react'
import {
  FilePenLine, Image, Layers3, ListChecks, LoaderCircle, PenLine, RefreshCw, ScrollText, X,
} from 'lucide-react'
import { dateText } from '../../shared/api'
import { active, type Job } from './api'
import { JobDialog, type Selection } from './JobDialog'
import type { useJobs } from './useJobs'
import '../../styles/jobs.css'

const kinds = {
  template: { name: '本机模板写稿', icon: FilePenLine },
  writing: { name: 'AI 写稿', icon: PenLine },
  plan: { name: '图文策划', icon: Layers3 },
  image: { name: '本机绘图', icon: Image },
}
const status = {
  queued: '排队中', running: '运行中', cancelling: '取消中', succeeded: '已完成',
  failed: '失败', cancelled: '已取消', interrupted: '已中断', partial: '部分完成',
}
const groups = ['全部', '进行中', '需关注', '已完成', '已取消'] as const
type Group = typeof groups[number]
function group(job: Job): Group {
  if (active(job)) return '进行中'
  if (job.status === 'succeeded') return '已完成'
  return job.status === 'cancelled' ? '已取消' : '需关注'
}

type Props = { tasks: ReturnType<typeof useJobs>; open: (id: number) => void; write: () => void }

export function Jobs({ tasks, open, write }: Props) {
  const [filter, setFilter] = useState<Group>('全部')
  const [selection, select] = useState<Selection>()
  const [notice, setNotice] = useState('')
  const items = tasks.items ?? []
  const visible = items.filter(job => filter === '全部' || group(job) === filter)
    .sort((a, b) => Number(active(b)) - Number(active(a)) || b.id - a.id)
  const selected = items.find(job => job.id === selection?.id)

  return <div className="content jobs">
    <div className="page-heading">
      <div><h1>任务中心</h1><p>本机服务运行时，离开此页不会停止任务。</p></div>
      <button className="button" disabled={tasks.refreshing} onClick={tasks.refresh}>
        <RefreshCw className={tasks.refreshing ? 'spin' : ''} />刷新任务
      </button>
    </div>
    <div className="desk-filter">
      <div className="segmented" role="group" aria-label="筛选任务状态">
        {groups.map(name => <button key={name} aria-pressed={filter === name} onClick={() => setFilter(name)}>
          {name} <span>{name === '全部' ? items.length : items.filter(job => group(job) === name).length}</span>
        </button>)}
      </div>
      <small role="status">{tasks.pending ? tasks.pending + ' 个任务进行中 · 自动刷新' : '当前产品 · 最近任务'}</small>
    </div>
    {notice && <div className="job-notice" role="status">{notice}
      <button className="icon" aria-label="关闭提示" onClick={() => setNotice('')}><X /></button>
    </div>}
    {tasks.error && <p className="error" role="alert">{tasks.error} {tasks.items && '以下为上次读取的记录。'}请刷新任务以核对进度。</p>}
    {!tasks.items && !tasks.error && <div className="empty" role="status"><LoaderCircle className="spin" />正在读取任务…</div>}
    {tasks.items && <section className="panel" aria-label="任务列表">
      {!visible.length && <div className="empty">
        <ListChecks />
        {items.length ? <>
          <h2>没有符合条件的任务</h2>
          <button className="button" onClick={() => setFilter('全部')}>查看全部任务</button>
        </> : <>
          <h2>这个产品还没有后台任务</h2>
          <p>提交写稿、图文策划或绘图任务后，可在这里查看进度和结果。</p>
          <button className="button primary" onClick={write}><PenLine />去写稿</button>
        </>}
      </div>}
      {visible.map(job => <JobRow key={job.id} job={job} open={open}
        show={action => { setNotice(''); select({ id: job.id, action }) }} />)}
    </section>}
    <p className="muted job-help">仅显示当前产品进行中的任务和最近 100 条结束记录。重启本机服务会清空临时预览。付费任务不会自动重试，请先核对已有稿件和费用。</p>
    {selected && selection && <JobDialog job={selected} action={selection.action} close={() => select(undefined)}
      done={message => { select(undefined); setNotice(message); setFilter('全部') }} />}
  </div>
}

function JobRow({ job, open, show }: {
  job: Job; open: Props['open']; show: (action: Selection['action']) => void
}) {
  const { name, icon: Icon } = kinds[job.kind]
  const preview = job.kind === 'image' || job.kind === 'plan'
  const drafts = preview && job.run_id ? [job.run_id] : job.draft_ids
  return <section className="job-row" aria-label={'任务 #' + job.id} data-status={job.status}>
    <div className="job-title">
      <span className="file-symbol"><Icon /></span>
      <div>
        <div className="job-name"><h2>{name}</h2><span className="pill">{status[job.status]}</span></div>
        {job.topic && <p className="job-topic truncate" title={job.topic}>{job.topic}</p>}
        <small>任务 #{job.id} · <time dateTime={job.created_at}>{dateText(job.created_at)}</time> 创建</small>
      </div>
    </div>
    <div className="job-progress">
      <div>
        <progress aria-label={'任务 #' + job.id + ' 进度'} value={job.completed} max={job.total || 1} />
        <small>{job.completed} / {job.total}</small>
      </div>
      <p>{job.message}</p>
      {preview && job.status === 'succeeded' && !job.result_available && <small>临时预览已失效</small>}
    </div>
    <div className="job-actions">
      {(job.status === 'queued' || job.status === 'running') &&
        <button className="button small" onClick={() => show('cancel')}>取消任务</button>}
      {job.kind === 'template' && job.retryable && !active(job) &&
        <button className="button small" onClick={() => show('retry')}>重试模板</button>}
      {preview && job.result_available && <button className="button small primary" onClick={() => show('result')}>
        {job.kind === 'image' ? '查看配图' : '查看策划'}
      </button>}
      <button className="button small" onClick={() => show('log')}><ScrollText />任务日志</button>
    </div>
    {!!drafts.length && <div className="job-drafts">
      {preview && job.revision && <small>依据稿件 v{job.revision}</small>}
      {drafts.map(id => <button key={id} onClick={() => open(id)}>打开稿件 #{id}
        {job.targets?.[id] && ' · ' + job.targets[id]}</button>)}
    </div>}
  </section>
}
