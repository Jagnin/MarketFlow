import { useCallback, useEffect, useRef, useState } from 'react'
import { ArrowUpRight, ImagePlus, Link2, Trash2 } from 'lucide-react'
import { dateText, fileSize } from '../../shared/api'
import { AsyncView } from '../../shared/AsyncView'
import { Dialog } from '../../shared/Dialog'
import { assetUrl, assets, type Asset, type Detail } from './api'

type Common = {
  product: number
  categories: string[]
  close: () => void
  saved: (message: string) => void
}
type InspectProps = Common & { open: (id: number) => void; item: Asset }

function Metadata({ name, rename, category, classify, categories, disabled }: {
  name: string; rename: (v: string) => void; category: string; classify: (v: string) => void; categories: string[]
  disabled: boolean
}) {
  return <div className="asset-fields">
    <label>素材名称<input required maxLength={80} disabled={disabled} value={name} placeholder="为图片起个名字"
      onChange={e => rename(e.target.value)} /></label>
    <label>素材分类<input maxLength={24} disabled={disabled} list="asset-categories" value={category} placeholder="选已有分类或输入新分类"
      onChange={e => classify(e.target.value)} /></label>
    <datalist id="asset-categories">{categories.map(c => <option key={c} value={c} />)}</datalist>
  </div>
}

export function ImportImage({ product, categories, close, saved }: Common) {
  const [file, choose] = useState<File>()
  const [url, preview] = useState('')
  const [valid, validate] = useState(false)
  const [name, rename] = useState('')
  const [category, classify] = useState('')
  const [busy, wait] = useState(false)
  const [error, warn] = useState('')
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (!file) return
    const next = URL.createObjectURL(file)
    preview(next)
    return () => URL.revokeObjectURL(next)
  }, [file])

  function pick(next?: File) {
    if (!next) return
    warn('')
    validate(false)
    preview('')
    choose(undefined)
    if (next.size > 10 * 1024 * 1024) return warn('请选择不超过 10 MiB 的图片。')
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(next.type)) return warn('请使用 PNG、JPEG 或 WebP 静态图片。')
    choose(next)
  }

  async function submit() {
    if (!file || busy || !valid) return
    wait(true)
    try {
      await assets.import(product, file, name, category)
      saved('图片已保存到当前项目的素材库。')
    } catch (err) { warn((err as Error).message) }
    finally { wait(false) }
  }

  return <Dialog title="导入图片" close={close} busy={busy}>
    <form className="asset-import" onSubmit={e => { e.preventDefault(); void submit() }}>
      <input type="file" ref={input} hidden aria-label="选择素材文件" accept="image/png,image/jpeg,image/webp"
        onChange={e => { pick(e.target.files?.[0]); e.target.value = '' }} />
      <button type="button" className="asset-pick-file" disabled={busy} onClick={() => input.current?.click()}>
        {url ? <img src={url} alt="导入预览" onLoad={() => validate(true)}
          onError={() => { validate(false); warn('图片无法预览，请重新选择。') }} /> : <ImagePlus />}
        {url ? '重新选择图片' : '选择本机图片'}
        <small>{file ? fileSize(file.size) : 'PNG、JPEG 或 WebP，最大 10 MiB、1600 万像素'}</small>
      </button>
      <Metadata {...{ name, rename, category, classify, categories }} disabled={busy} />
      <p className="asset-hint">请使用有权使用的图片。文件将原样存入本机数据库，可能包含拍摄信息。</p>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="form-actions">
        <button type="button" className="button" disabled={busy} onClick={close}>取消</button>
        <button className="button primary" disabled={!valid || !name.trim() || busy}>确认导入</button>
      </div>
    </form>
  </Dialog>
}

export function ImageDetails(props: InspectProps) {
  const { product, item, close } = props
  const [busy, wait] = useState(false)
  const load = useCallback((signal: AbortSignal) => assets.inspect(product, item, signal), [product, item])
  return <Dialog title="素材详情" close={close} busy={busy}>
    <div className="asset-details">
      <AsyncView load={load}>{data => <Editor {...props} data={data} busy={busy} wait={wait} />}</AsyncView>
    </div>
  </Dialog>
}

type EditorProps = InspectProps & { data: Detail; busy: boolean; wait: (value: boolean) => void }

function Editor({ product, categories, close, saved, data, open, busy, wait }: EditorProps) {
  const [name, rename] = useState(data.name)
  const [category, classify] = useState(data.category)
  const [removing, confirm] = useState(false)
  const [error, warn] = useState('')
  const changed = data.name !== name.trim() || data.category !== category.trim()

  async function save(remove: boolean) {
    if (busy) return
    wait(true)
    try {
      if (remove) {
        await assets.remove(product, data)
        saved('已删除未引用的图片。')
      } else {
        await assets.edit(product, data, name, category)
        saved('素材信息已更新。稿件和原图保持不变。')
      }
    } catch (err) { warn((err as Error).message) }
    finally { wait(false) }
  }

  return <>
    <div className="asset-inspect">
      <div>
        <img className="asset-original" src={assetUrl(product, data)} alt={data.name} />
        <div className="asset-caption"><span>{data.origin === 'local' ? '本地 AI' : '本机导入'} · {data.typeset ? '排版成图' : '原图'}</span>
          <span>{data.width} × {data.height} · {fileSize(data.size)}</span></div>
        <p className="asset-hint">素材 #{data.id} · {dateText(data.created_at)} 入库</p>
      </div>
      <div>
        <Metadata {...{ name, rename, category, classify, categories }} disabled={busy || removing} />
        <h3><Link2 />引用记录 · {data.references.length}</h3>
        <p className="asset-hint">{data.used ? '已被引用，无法删除。点击记录打开该稿件的最新版本。' : '当前没有稿件或排版成图引用这张图片。'}</p>
        <div className="asset-links">
          {data.references.map(r =>
            <button key={[r.run_id, r.revision, r.position, r.original].join('-')} disabled={busy || changed}
              onClick={() => open(r.run_id)}>
              <span className="truncate">#{r.run_id} · {r.title || '未命名稿件'}</span><ArrowUpRight />
              <small>v{r.revision} · {r.current ? '当前版' : '历史版'} · {r.position === 1 ? '封面' : '第 ' + r.position + ' 张'}{r.original && '底图'}</small>
            </button>)}
        </div>
      </div>
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    {removing ? <div className="asset-confirm">
      <p>永久删除「{data.name}」？操作无法撤销，已有数据库备份不受影响。</p>
      <div className="form-actions">
        <button className="button" disabled={busy} onClick={() => confirm(false)}>取消删除</button>
        <button className="button asset-danger" disabled={busy} onClick={() => save(true)}>确认永久删除</button>
      </div>
    </div> : <div className="form-actions">
      <button className="button asset-danger" disabled={busy || data.used || changed} onClick={() => confirm(true)}>
        <Trash2 />删除图片</button>
      <button className="button" disabled={busy} onClick={close}>关闭详情</button>
      <button className="button primary" disabled={!name.trim() || !changed || busy} onClick={() => save(false)}>保存修改</button>
    </div>}
  </>
}
