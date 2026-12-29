import { useCallback, useEffect, useState, type SubmitEvent } from 'react'
import { Check, Plus, RotateCw } from 'lucide-react'
import type { Product } from '../../shared/api'
import { AsyncView } from '../../shared/AsyncView'
import { Dialog } from '../../shared/Dialog'
import { projects, type Profile } from './api'
import { ProjectFields } from './ProjectFields'
import '../../styles/project-dialog.css'

type Props = {
  product?: Product
  close: () => void
  done: (product: Product) => void
}

const blank: Profile = {
  name: '', revision: 0, scene: '自定义项目', language: '中文', channels: [],
  goal: '', audience: '', tone: '', preference: '',
}

export default function ProjectDialog({ product, close, done }: Props) {
  const [visit, reload] = useState(0)
  const load = useCallback((signal: AbortSignal) =>
    product ? projects.get(product.id, signal) : Promise.resolve(blank), [product])
  return <AsyncView key={visit} load={load}
    loading={<Dialog title={product ? '项目设置' : '新建运营项目'} close={close}><p role="status">读取中…</p></Dialog>}
    fallback={(message, retry) =>
    <Dialog title="项目设置" close={close}>
      <p className="error" role="alert">{message}</p>
      <div className="form-actions"><button className="button" onClick={retry}>重试</button></div>
    </Dialog>
  }>{initial => <ProjectForm product={product} initial={initial} done={done}
    close={close} reload={() => reload(n => n + 1)} />}</AsyncView>
}

function ProjectForm({ product, initial, close, done, reload }: Props & { initial: Profile; reload: () => void }) {
  const { name: original, revision, ...preferences } = initial
  const [name, setName] = useState(original)
  const [values, change] = useState(preferences)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<{ message: string; status?: number }>()
  const dirty = name !== original || JSON.stringify(values) !== JSON.stringify(preferences)

  useEffect(() => {
    if (!dirty && !busy) return
    function warn(event: BeforeUnloadEvent) { event.preventDefault() }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty, busy])

  function leave(action: () => void) {
    if (!busy && (!dirty || window.confirm('放弃本次未保存的项目设置？'))) action()
  }

  async function save(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !name.trim()) return
    setBusy(true)
    setProblem(undefined)
    try {
      if (product) {
        const saved = await projects.update(product.id, { name: name.trim(), revision, ...values })
        done({ ...product, name: saved.name })
      } else {
        done(await projects.create(name.trim(), values))
      }
    } catch (err) {
      setProblem(err as Error)
      setBusy(false)
    }
  }

  return <Dialog title={product ? '项目设置' : '新建运营项目'} busy={busy} close={() => leave(close)}>
    <form className="project-form" onSubmit={save}>
      <label>项目名称
        <input data-focus required maxLength={60} value={name} disabled={busy}
          placeholder="例如，校园摄影社" onChange={e => { setName(e.target.value); setProblem(undefined) }} />
      </label>
      <ProjectFields value={values} busy={busy} change={next => { change(next); setProblem(undefined) }} />
      {problem && <p className="error" role="alert">{problem.message}</p>}
      <div className="form-actions">
        {product && problem?.status === 409
          ? <button className="button small" type="button" onClick={() => leave(reload)}><RotateCw />重新读取</button>
          : <small>{product ? (revision ? '项目设置 v' + revision : '尚未配置偏好') + ' · 保留资料、稿件与排期'
            : '只需填写项目名称。请使用虚构资料。'}</small>}
        <button type="button" className="button" disabled={busy} onClick={() => leave(close)}>取消</button>
        <button className="button primary" disabled={busy || !name.trim() || (!!product && !dirty)}>
          {product ? <Check /> : <Plus />}{busy ? '保存中…' : product ? '保存设置' : '创建项目'}
        </button>
      </div>
    </form>
  </Dialog>
}
