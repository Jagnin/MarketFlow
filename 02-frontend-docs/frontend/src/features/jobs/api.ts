import { request, responseFor } from '../../shared/api'

export type Job = {
  id: number
  product_id: number
  kind: 'template' | 'writing' | 'plan' | 'image'
  status: 'queued' | 'running' | 'cancelling' | 'succeeded' | 'failed' | 'cancelled' | 'interrupted' | 'partial'
  completed: number
  total: number
  message: string
  run_id: number | null
  revision: number | null
  draft_ids: number[]
  topic?: string
  targets?: Record<number, string>
  created_at: string
  started_at: string | null
  finished_at: string | null
  result_available: boolean
  retryable: boolean
}
export type JobEvent = { at: string; message: string; status: Job['status'] }
export type Monitor = { signal: AbortSignal; update: (job: Job) => void }
export const jobChanged = 'marketflow:job-changed'

export function active(job: Job) {
  return job.status === 'queued' || job.status === 'running' || job.status === 'cancelling'
}

function announce(job: Job) {
  window.dispatchEvent(new CustomEvent<Job>(jobChanged, { detail: job }))
  return job
}

function post(data: object, enqueue = true) {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(enqueue && { 'X-MarketFlow-Job': crypto.randomUUID() }) },
    body: JSON.stringify(data),
  }
}

export const jobs = {
  list: (product: number, signal?: AbortSignal) =>
    request<{ jobs: Job[] }>(`/${product}/jobs`, { signal }),
  detail: (product: number, id: number, signal?: AbortSignal) =>
    request<Job & { events: JobEvent[] }>(`/${product}/jobs/${id}`, { signal }),
  cancel: (product: number, id: number) =>
    request<Job>(`/${product}/jobs/${id}/cancel`, post({}, false)).then(announce),
  retry: (product: number, id: number) =>
    request<Job>(`/${product}/jobs/${id}/retry`, post({})).then(announce),
  result: (product: number, id: number, signal?: AbortSignal) =>
    responseFor(`/${product}/jobs/${id}/result`, { signal }),
}

function pause(ms: number, signal?: AbortSignal) {
  signal?.throwIfAborted()
  return new Promise<void>((resolve, reject) => {
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', stop)
      resolve()
    }, ms)
    function stop() {
      clearTimeout(timer)
      reject(signal?.reason)
    }
    signal?.addEventListener('abort', stop, { once: true })
  })
}

// Retry only reads. A lost confirmation response may already have started a paid job.
async function read<T>(get: (signal: AbortSignal) => Promise<T>, signal?: AbortSignal): Promise<T> {
  for (let attempt = 0; ; attempt++) {
    signal?.throwIfAborted()
    const timeout = AbortSignal.timeout(15000)
    try {
      return await get(signal ? AbortSignal.any([signal, timeout]) : timeout)
    } catch (err) {
      signal?.throwIfAborted()
      const { status, message } = err as Error & { status?: number }
      if (attempt >= 2 || (status && status < 500 && status !== 408 && status !== 429)) {
        throw new Error(message + ' 请在「任务中心」核对任务状态和结果。')
      }
      await pause(500 * (attempt + 1), signal)
    }
  }
}

export async function generate<T>(
  product: number, path: string, data: object, parse: (response: Response) => Promise<T>, monitor?: Monitor,
): Promise<T> {
  const response = await responseFor(path, post(data))
  if (response.status !== 202) return parse(response)

  let job: Job = await response.json()
  announce(job)
  const signal = monitor?.signal
  signal?.throwIfAborted()
  monitor?.update(job)
  let delay = job.kind === 'template' ? 150 : 500
  while (active(job)) {
    await pause(delay, signal)
    const next = await read(s => jobs.detail(product, job.id, s), signal)
    if (next.status !== job.status || next.completed !== job.completed || next.message !== job.message) {
      announce(next)
      monitor?.update(next)
    }
    job = next
    delay = Math.min(2000, delay * 2)
  }
  if (job.status === 'succeeded' || job.status === 'partial') {
    if (job.result_available) return read(s => jobs.result(product, job.id, s).then(parse), signal)
    throw new Error(job.message + ' 结果不可用，请在「任务中心」查看详情。')
  }
  throw new Error(job.message || (job.status === 'cancelled' ? '任务已取消。' :
    job.status === 'interrupted' ? '任务已中断，请在「任务中心」核对进度。' : '任务失败，请在「任务中心」查看详情。'))
}

export function generateJson<T>(product: number, path: string, data: object, monitor?: Monitor): Promise<T> {
  return generate(product, path, data, response => response.json(), monitor)
}
