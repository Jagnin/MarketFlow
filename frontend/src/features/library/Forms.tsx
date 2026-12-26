import { useRef, useState, type SubmitEvent } from 'react'
import { CheckCircle2, CloudUpload, FileText, Info, Plus, Upload } from 'lucide-react'
import { api, fileSize, type DocumentInfo, type Imported, type Product } from '../../shared/api'
import { Dialog } from '../../shared/Dialog'

export function ProductForm({ close, done }: { close: () => void; done: (p: Product) => void }) {
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function save(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !name.trim()) return
    setBusy(true)
    try {
      done(await api.create(name.trim()))
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return <Dialog title="新建产品" busy={busy} close={close}>
    <form onSubmit={save}>
      <label>产品名称
        <input data-focus value={name} placeholder="例如，山雀日历" maxLength={60}
          onChange={e => { setName(e.target.value); setError('') }} required />
      </label>
      <p className="muted">新产品拥有独立的资料库。演示期间请使用虚构名称和资料。</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="form-actions">
        <button type="button" className="button" disabled={busy} onClick={close}>取消</button>
        <button className="button primary" disabled={busy || !name.trim()}><Plus />创建产品</button>
      </div>
    </form>
  </Dialog>
}

type ImportProps = {
  product: Product
  target?: DocumentInfo
  close: () => void
  done: (result: Imported) => void
}

export function ImportForm({ product, target, close, done }: ImportProps) {
  const [file, setFile] = useState<File>()
  const [source, setSource] = useState('')
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const picker = useRef<HTMLInputElement>(null)

  function select(files: FileList | null) {
    if (!files?.length) return
    setError('')
    setFile(undefined)
    const first = files[0]
    if (files.length !== 1) setError('一次请选择一份资料。')
    else if (!first.name.toLowerCase().endsWith('.md')) setError('请选择 .md 文件。')
    else if (first.size > 1024 * 1024) setError('文件超过 1 MiB，请拆分后再导入。')
    else if (first.size === 0) setError('文件为空，请重新选择。')
    else setFile(first)
  }

  async function save(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file || busy) return
    setBusy(true)
    try {
      done(await api.upload(product.id, file, source, target?.id))
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }
  return <Dialog title={target ? '添加版本' : '导入资料'} close={close} busy={busy}>
    <form onSubmit={save}>
      <p className="destination"><FileText />{product.name} / {target?.name ?? '新资料'}</p>
      <input ref={picker} type="file" hidden accept=".md" aria-label="选择 Markdown 文件"
        onChange={e => { select(e.target.files); e.target.value = '' }} />
      <button type="button" className={'dropzone' + (dragging ? ' dragging' : '')}
        data-focus disabled={busy} onClick={() => picker.current?.click()}
        onDragOver={e => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={e => { e.preventDefault(); setDragging(false); select(e.dataTransfer.files) }}>
        {file ? <><CheckCircle2 /><strong>{file.name}</strong>
          <small>{fileSize(file.size)} · 点击重新选择</small></> :
          <><CloudUpload /><strong>点击选择或拖入 Markdown 文件</strong>
            <small>UTF-8 编码 · .md 格式 · 最大 1 MiB</small></>}
      </button>
      <label>来源说明 <small>选填</small>
        <input maxLength={300} placeholder="例如，产品手册第 2 版" value={source}
          onChange={e => setSource(e.target.value)} />
      </label>
      <p className="form-hint"><Info />{target
        ? '将为该资料新增快照，历史版本会完整保留。'
        : '文件仅保存在本机。同名资料请从原资料中添加版本。'}</p>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="form-actions">
        <button className="button" type="button" onClick={close} disabled={busy}>取消</button>
        <button className="button primary" disabled={!file || busy}>
          <Upload />{busy ? '正在保存…' : target ? '保存新版本' : '确认导入'}
        </button>
      </div>
    </form>
  </Dialog>
}
