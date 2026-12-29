import { useCallback, useEffect, useState } from 'react'
import { LoaderCircle } from 'lucide-react'
import { AsyncView } from '../../shared/AsyncView'
import { Dialog } from '../../shared/Dialog'
import { localModel, modelLabel } from '../providers/labels'
import type { Suggestion } from '../review/planApi'
import { yuan } from '../writing/api'
import { jobs, type Job } from './api'

export type Selection = { id: number; action: 'log' | 'result' | 'cancel' | 'retry' }

export function JobDialog({ job, action, close, done }: {
  job: Job; action: Selection['action']; close: () => void; done: (message: string) => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { id, product_id, kind } = job
  if (action === 'log') return <Dialog title={'任务日志 #' + id} close={close}>
    <JobLog key={job.status + '-' + job.completed + job.message} job={job} />
    <div className="form-actions">
      <button className="button" onClick={() => { location.hash = '#settings/logs/job/' + id }}>查看相关运行日志</button>
    </div>
  </Dialog>
  if (action === 'result') return <Dialog title={(kind === 'image' ? '配图预览 #' : '图文策划 #') + id} close={close}>
    <p className="form-hint">临时结果仅供查看，不会修改稿件或审核状态。缓存清理或本机服务重启后会失效。</p>
    <p className="form-hint">如需使用，请在原稿 v{job.revision} 的{kind === 'image'
      ? '单张配图窗口选择「载入后台配图」。' : '图文策划窗口选择「载入后台建议」。'}</p>
    <Preview job={job} />
  </Dialog>

  const retry = action === 'retry'
  const allowed = retry ? kind === 'template' && job.retryable : ['queued', 'running'].includes(job.status)
  async function submit() {
    if (busy || !allowed) return
    setBusy(true)
    setError('')
    try {
      if (retry) {
        const next = await jobs.retry(product_id, id)
        done('已提交新的模板任务 #' + next.id + '。')
      } else {
        const result = await jobs.cancel(product_id, id)
        done('任务 #' + id + ' · ' + result.message)
      }
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }
  return <Dialog title={(retry ? '重试模板任务 #' : '取消任务 #') + id} close={close} busy={busy}>
    <div className="job-confirm">
      {retry ? <p>按原设置新建一条本机模板任务，不调用付费模型。</p> : <>
        <p>{kind === 'image' ? '本机绘图可能仍会运行至结束，取消后不保留本次图片。' :
          '正在处理的步骤可能仍会完成，已保存的稿件会保留。'}</p>
        {(kind === 'writing' || kind === 'plan') &&
          <p className="source-change">已发给模型的请求无法撤回，付费调用仍可能产生费用。</p>}
      </>}
      {!allowed && !busy && <p role="status">任务状态已变化，当前操作不可用。</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="form-actions">
        <button data-focus className="button" disabled={busy} onClick={close}>返回</button>
        <button className="button primary" disabled={busy || !allowed} onClick={submit}>
          {busy && <LoaderCircle className="spin" />}{retry ? '确认重试' : '确认取消'}
        </button>
      </div>
    </div>
  </Dialog>
}

function JobLog({ job: { product_id, id } }: { job: Job }) {
  const load = useCallback((signal: AbortSignal) => jobs.detail(product_id, id, signal), [product_id, id])
  return <AsyncView load={load}>{data => <>
    <p className="muted">最近的本机记录 · 最新在前</p>
    <ol className="job-log">
      {data.events.slice(-20).reverse().map((event, i) => <li key={i}>
        <time dateTime={event.at}>{new Date(event.at).toLocaleString('zh-CN', { hour12: false })}</time>
        <p>{event.message}</p>
      </li>)}
    </ol>
    {!data.events.length && <p>暂无任务日志</p>}
  </>}</AsyncView>
}

function Preview({ job: { product_id, id, kind } }: { job: Job }) {
  const load = useCallback(async (signal: AbortSignal): Promise<Blob | Suggestion> => {
    const response = await jobs.result(product_id, id, signal)
    if (kind === 'image') return response.blob()
    return response.json()
  }, [product_id, id, kind])
  return <AsyncView load={load}>{result => result instanceof Blob ? <ImagePreview image={result} /> : <>
    <small>图文策划 · {result.prompt_version ? 'v' + result.prompt_version : '内置'}</small>
    <p className="muted">{modelLabel(result.model)} · {localModel(result.model)
      ? '本机推理' : result.input_tokens === null || result.output_tokens === null
        ? '用量待核对，预留 ' + yuan(result.cost_micro) : '费用估算 ' + yuan(result.cost_micro)}</p>
    <ol className="job-log">
      {result.pages.map((page, i) => <li key={i}>
        <strong>第 {i + 1} 页 · {page.heading}</strong>
        <p>{page.caption}</p><small>画面描述 · {page.prompt}</small>
      </li>)}
    </ol>
  </>}</AsyncView>
}

function ImagePreview({ image }: { image: Blob }) {
  const [url, setUrl] = useState<string>()
  useEffect(() => {
    const src = URL.createObjectURL(image)
    setUrl(src)
    return () => URL.revokeObjectURL(src)
  }, [image])
  return <img className="job-image" src={url} alt="任务配图预览" />
}
