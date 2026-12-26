import { useEffect, useState, type ReactNode } from 'react'
import { CircleAlert, LoaderCircle, RotateCw } from 'lucide-react'

// Callers key this component by resource ID so stale data never crosses products.
export function AsyncView<T>({ load, children }: {
  load: (signal: AbortSignal) => Promise<T>
  children: (data: T) => ReactNode
}) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal).then(result => {
      if (!controller.signal.aborted) setData(result)
    }).catch(err => {
      if (!controller.signal.aborted) setError(err.message)
    })
    return () => controller.abort()
  }, [load, retry])

  if (error) return <div className="empty" role="alert">
    <CircleAlert /><p>{error}</p>
    <button className="button" onClick={() => { setError(''); setRetry(retry + 1) }}>
      <RotateCw />重试
    </button>
  </div>
  if (!data) return <div className="empty" role="status"><LoaderCircle className="spin" />读取中…</div>
  return children(data)
}
