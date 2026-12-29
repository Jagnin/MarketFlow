import { createContext, useCallback, useEffect, useState } from 'react'
import { active, jobChanged, jobs, type Job } from './api'

type Snapshot = { product: number; items?: Job[]; error?: string }

export const CurrentJobs = createContext<ReturnType<typeof useJobs> | null>(null)

// The sidebar and the task center share one request. An idle list wakes up on
// local submissions, returning to the tab, opening the center or manual refresh.
export function useJobs(product: number | undefined, opened: boolean) {
  const [snapshot, setSnapshot] = useState<Snapshot>()
  const [version, setVersion] = useState(0)
  const [refreshing, setRefreshing] = useState(false)
  const refresh = useCallback(() => { setRefreshing(true); setVersion(v => v + 1) }, [])

  useEffect(() => {
    if (!product) return
    const id = product
    let timer: number | undefined
    let controller: AbortController | undefined
    let failures = 0
    let polling = false

    async function read() {
      controller = new AbortController()
      const { signal } = controller
      try {
        const response = await jobs.list(id, AbortSignal.any([signal, AbortSignal.timeout(15000)]))
        if (signal.aborted) return
        const items = response.jobs.filter(job => job.product_id === id)
        setSnapshot({ product: id, items })
        failures = 0
        polling = items.some(active)
        if (polling) timer = window.setTimeout(read, opened ? 2000 : 5000)
      } catch (err) {
        if (signal.aborted) return
        setSnapshot(prev => ({
          product: id, items: prev?.product === id ? prev.items : undefined, error: (err as Error).message,
        }))
        if (polling && ++failures <= 3) timer = window.setTimeout(read, 4000 * failures)
      } finally {
        if (!signal.aborted) setRefreshing(false)
      }
    }

    function stop() {
      clearTimeout(timer)
      controller?.abort()
    }
    function sync(event?: Event) {
      if (event instanceof CustomEvent && event.detail?.product_id !== id) return
      stop()
      if (!document.hidden) timer = window.setTimeout(read, event ? 100 : 0)
    }
    sync()
    document.addEventListener('visibilitychange', sync)
    window.addEventListener(jobChanged, sync)
    return () => {
      stop()
      document.removeEventListener('visibilitychange', sync)
      window.removeEventListener(jobChanged, sync)
    }
  }, [product, opened, version])

  const data = snapshot?.product === product ? snapshot : undefined
  return {
    items: data?.items, error: data?.error, pending: data?.error ? 0 : data?.items?.filter(active).length ?? 0,
    refreshing, refresh,
  }
}
