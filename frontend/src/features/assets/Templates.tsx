import { useCallback, useState } from 'react'
import { Check, Palette, Plus, RefreshCw, Search, Trash2 } from 'lucide-react'
import { request } from '../../shared/api'
import { AsyncView } from '../../shared/AsyncView'
import { Dialog } from '../../shared/Dialog'
import { brandProblem, palettes, sameBrand, snapshot, type Brand, type BrandSettings } from '../review/brand'
import { PlanPreview } from '../review/PlanPreview'
import '../../styles/asset-templates.css'

type Template = { id: number; title: string; brand: Brand }
type Library = { defaults: BrandSettings; templates: Template[] }
type Action = { kind: 'create' } | { kind: 'apply' | 'delete'; item: Template }
const sample = { heading: '灵感手记', caption: '从记录开始，把想法写成故事', prompt: '封面示例' }
const font = (brand: Brand) => brand.font === 'sans' ? '简洁黑体' : '书刊宋体'
const summary = (brand: Brand) => [brand.name || '隐藏品牌名', font(brand), palettes[brand.palette].label].join(' · ')
const normalize = (text: string) => text.normalize('NFKC').trim().toLowerCase()

export function Templates({ product }: { product: number }) {
  const [reload, refresh] = useState(0)
  const path = '/' + product + '/assets/templates'
  const load = useCallback((signal: AbortSignal) => request<Library>(path, { signal }), [path])
  return <AsyncView key={path + ':' + reload} load={load}>{data =>
    <Collection initial={data} path={path} refresh={() => refresh(n => n + 1)} />
  }</AsyncView>
}

function Collection({ initial, path, refresh }: { initial: Library; path: string; refresh: () => void }) {
  const [{ templates, defaults }, update] = useState(initial)
  const [term, search] = useState('')
  const [action, open] = useState<Action>()
  const [message, notify] = useState('')
  const rows = templates.filter(t => normalize(t.title + ' ' + summary(t.brand)).includes(normalize(term)))
  function done(data: Library, notice: string) {
    if (action?.kind === 'create') search('')
    update(data)
    notify(notice)
    open(undefined)
  }
  return <section className="template-library" aria-label="品牌模板库">
    <div className="panel template-toolbar">
      <div className="template-default">
        <strong><Palette />项目默认样式</strong>
        <p>{summary(defaults)}</p>
      </div>
      <div className="search"><Search />
        <input type="search" aria-label="搜索品牌模板" placeholder="搜索模板、品牌或配色"
          value={term} onChange={e => search(e.target.value)} />
      </div>
      <button className="icon" title="刷新模板" aria-label="刷新模板" onClick={refresh}><RefreshCw /></button>
      <button className="button primary" onClick={() => open({ kind: 'create' })}><Plus />新建模板</button>
    </div>
    {message && <p role="status" className="template-notice"><Check />{message}</p>}
    {!rows.length ? <div className="panel empty">
      <Palette /><h2>{templates.length ? '没有匹配的模板' : '还没有品牌模板'}</h2>
      {templates.length ? <button className="button small" onClick={() => search('')}>清空搜索</button> :
        <p>将品牌名、字体和配色存成一套模板，创建图文方案时可沿用项目默认样式。</p>}
    </div> : <div className="template-grid">
      {rows.map(item => {
        const { brand, title } = item
        const colors = palettes[brand.palette]
        const matches = sameBrand(brand, defaults)
        return <section key={item.id} className="panel template-tile" aria-label={title}>
          <div className="template-specimen" data-font={brand.font}
            style={{ backgroundColor: colors.paper, color: colors.ink, borderLeftColor: colors.accent }}>
            <span>{brand.name}</span>
            <strong>灵感手记</strong>
            <div aria-hidden="true">{[colors.ink, colors.accent, colors.tint].map(color =>
              <i key={color} style={{ backgroundColor: color }} />)}</div>
          </div>
          <div className="template-details">
            <h3>{title}</h3>
            <small>{summary(brand)}</small>
            <div className="template-actions">
              <button className="button small" onClick={() => open({ kind: 'apply', item })}>
                {matches ? '预览' : '设为项目默认'}
              </button>
              {matches && <span className="pill">与默认一致</span>}
              <button className="icon" title="删除模板" aria-label="删除模板" onClick={() => open({ kind: 'delete', item })}>
                <Trash2 />
              </button>
            </div>
          </div>
        </section>
      })}
    </div>}
    {action && <TemplateDialog action={action} defaults={defaults} path={path} done={done} close={() => open(undefined)} />}
  </section>
}

type ModalProps = {
  action: Action; defaults: BrandSettings; path: string
  done: (data: Library, message: string) => void; close: () => void
}

function TemplateDialog({ action, defaults, path, done, close }: ModalProps) {
  const create = action.kind === 'create'
  const remove = action.kind === 'delete'
  const [title, rename] = useState(create ? '' : action.item.title)
  const [brand, change] = useState(create ? snapshot(defaults) : action.item.brand)
  const [busy, saving] = useState(false)
  const [error, warn] = useState('')
  const invalid = brandProblem(brand) || (Array.from(title.trim()).length > 40 ? '模板名称最多 40 字。' : '')
  const matches = action.kind === 'apply' && sameBrand(brand, defaults)

  async function save() {
    if (busy || matches || invalid || !title.trim()) return
    saving(true)
    warn('')
    const url = create ? path : path + '/' + action.item.id + '/' + action.kind
    const body = create ? { title: title.trim(), brand: snapshot(brand) }
      : remove ? { confirmed: true } : { confirmed: true, version: defaults.version }
    try {
      const data = await request<Library>(url, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      })
      done(data, create ? '模板已保存，项目默认样式未变。' :
        remove ? '模板已删除，默认样式和已有作品保持不变。' : '已更新项目默认样式，新建图文方案时生效。')
    } catch (err) {
      warn((err as Error).message)
    } finally {
      saving(false)
    }
  }

  return <Dialog title={create ? '新建品牌模板' : remove ? '删除品牌模板' : '模板预览'} busy={busy} close={close}>
    <div className="template-modal">
      {create ? <>
        <label>模板名称<input data-focus value={title} placeholder="例如：校园季 · 图文封面" disabled={busy}
          onChange={e => { rename(e.target.value); warn('') }} /></label>
        <div className="template-inputs">
          <label>品牌名称<input value={brand.name} placeholder="留空隐藏，最多 16 字" disabled={busy}
            onChange={e => change({ ...brand, name: e.target.value })} /></label>
          <label>主字体<select value={brand.font} disabled={busy}
            onChange={e => change({ ...brand, font: e.target.value as Brand['font'] })}>
            <option value="sans">简洁黑体</option><option value="serif">书刊宋体</option>
          </select></label>
        </div>
        <div className="brand-colors" role="group" aria-label="品牌配色">
          {(Object.keys(palettes) as Brand['palette'][]).map(key => {
            const colors = palettes[key]
            return <button key={key} aria-pressed={brand.palette === key} disabled={busy}
              onClick={() => change({ ...brand, palette: key })}>
              <span style={{ backgroundColor: colors.ink, borderColor: colors.accent }}>
                {brand.palette === key && <Check />}
              </span>{colors.label}
            </button>
          })}
        </div>
      </> : <div><strong>{title}</strong><p className="muted">{summary(brand)}</p></div>}
      {!remove && !invalid && <div className="template-preview">
        <PlanPreview shape="wide" page={sample} design={{ brand, variant: 'cover', index: 0, total: 1, points: [] }} />
      </div>}
      <p className="form-hint">{remove ? '确认删除这套模板？删除后无法恢复。项目默认样式和已有作品不会改变。' :
        create ? '预览仅用于检查样式。保存模板后，可另行设为项目默认。' :
        matches ? '这套模板与项目默认样式一致。' : '将此样式设为项目默认？仅用于新建图文方案，已有作品保持原样。'}</p>
      {(invalid || error) && <p className="error" role="alert">{invalid || error}</p>}
      <div className="form-actions">
        <button className="button" disabled={busy} onClick={close}>{matches ? '返回' : '取消'}</button>
        {!matches && <button className={remove ? 'button template-delete' : 'button primary'}
          disabled={busy || !title.trim() || !!invalid} onClick={save}>
          {busy ? '处理中…' : create ? '保存模板' : remove ? '确认删除' : '确认设为默认'}
        </button>}
      </div>
    </div>
  </Dialog>
}
