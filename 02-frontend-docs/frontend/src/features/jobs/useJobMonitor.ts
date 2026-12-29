import { useEffect, useRef, useState } from 'react'
import type { Job, Monitor } from './api'

// Leaving a form stops its observer only. Cancellation is an explicit action in the task center.
export function useJobMonitor() {
  const [job, update] = useState<Job>()
  const observer = useRef<AbortController | null>(null)
  useEffect(() => () => observer.current?.abort(), [])

  function start(): Monitor {
    observer.current = new AbortController()
    return { signal: observer.current.signal, update }
  }

  function finish() {
    observer.current = null
    update(undefined)
  }

  return { job, start, finish, detach: () => observer.current?.abort() }
}
