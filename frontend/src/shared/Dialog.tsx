import { useEffect, useRef, type ReactNode } from 'react'
import { X } from 'lucide-react'

export function Dialog({ title, close, busy = false, children }: {
  title: string
  close: () => void
  busy?: boolean
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const node = ref.current!
    node.showModal()
    node.querySelector<HTMLElement>('[data-focus]')?.focus()
    return () => node.close()
  }, [])
  return <dialog ref={ref} aria-labelledby="dialog-title" onCancel={event => {
    event.preventDefault()
    if (!busy) close()
  }}>
    <div className="dialog-heading">
      <h2 id="dialog-title">{title}</h2>
      <button className="icon" onClick={close} aria-label="关闭" disabled={busy}><X /></button>
    </div>
    {children}
  </dialog>
}
