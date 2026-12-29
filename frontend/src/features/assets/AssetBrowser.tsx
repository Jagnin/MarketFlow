import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight, ImageOff, Images, LoaderCircle, RefreshCw, Search } from 'lucide-react'
import { fileSize } from '../../shared/api'
import { assets, assetUrl, type Asset, type AssetPage, type Filters } from './api'
import '../../styles/assets.css'

const initial: Filters = { q: '', origin: '', usage: '', kind: '', page: 1 }

type Props = {
  product: number
  select: (item: Asset, categories: string[]) => void
  revision?: number
  categoriesChanged?: (values: string[]) => void
}

export function AssetBrowser({ product, select, revision, categoriesChanged }: Props) {
  const [filters, set] = useState(initial)
  const [page, update] = useState<AssetPage>()
  const [error, fail] = useState('')
  const [refresh, reload] = useState(0)
  const [pending, wait] = useState(true)
  const filtered = filters.q || filters.kind || filters.origin || filters.usage || filters.category !== undefined

  function filter(change: Partial<Filters>) {
    set(current => ({ ...current, page: 1, ...change }))
  }

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    wait(true)
    fail('')
    const timer = window.setTimeout(() => {
      assets.list(product, filters, signal).then(result => {
        if (!signal.aborted) {
          update(result)
          categoriesChanged?.(result.categories)
        }
      }).catch(err => {
        if (!signal.aborted) fail(err.message)
      }).finally(() => {
        if (!signal.aborted) wait(false)
      })
    }, filters.q ? 220 : 0)
    return () => { clearTimeout(timer); controller.abort() }
  }, [product, filters, refresh, revision, categoriesChanged])

  const categories = new Set(page?.categories)
  if (filters.category) categories.add(filters.category)
  return <div className="asset-browser">
    <div className="asset-tools">
      <div className="search"><Search />
        <input type="search" aria-label="搜索图片素材" placeholder="名称、分类或 #编号" maxLength={80}
          value={filters.q} onChange={e => filter({ q: e.target.value })} />
      </div>
      <select aria-label="素材来源" value={filters.origin}
        onChange={e => filter({ origin: e.target.value as Filters['origin'] })}>
        <option value="">全部来源</option><option value="local">本地 AI</option><option value="upload">本机导入</option>
      </select>
      <select aria-label="素材类型" value={filters.kind}
        onChange={e => filter({ kind: e.target.value as Filters['kind'] })}>
        <option value="">全部类型</option><option value="plain">原图</option><option value="typeset">排版成图</option>
      </select>
      <select aria-label="按分类筛选" value={filters.category === undefined ? '' : ':' + filters.category}
        onChange={e => filter({ category: e.target.value ? e.target.value.slice(1) : undefined })}>
        <option value="">全部分类</option><option value=":">未分类</option>
        {Array.from(categories).map(c => <option key={c} value={':' + c}>{c}</option>)}
      </select>
      <select aria-label="引用状态" value={filters.usage}
        onChange={e => filter({ usage: e.target.value as Filters['usage'] })}>
        <option value="">全部状态</option><option value="used">已引用</option><option value="unused">未引用</option>
      </select>
      <button className="icon" title="刷新图片" aria-label="刷新图片" onClick={() => reload(n => n + 1)}>
        <RefreshCw className={pending ? 'spin' : ''} />
      </button>
    </div>
    <div className="asset-summary">
      {page && !error && <span>共 {page.total} 张 · {fileSize(page.total_bytes)} · 未引用 {page.unused} 张</span>}
      {filtered && <button onClick={() => set(initial)}>清空筛选</button>}
      {pending ? <span role="status">读取中…</span> : !!page && !error && filtered && <span>找到 {page.matches} 张</span>}
    </div>
    {error ? <div className="empty panel" role="alert"><p>{error}</p>
      <button className="button" onClick={() => reload(n => n + 1)}>重试</button></div>
      : !page ? <div className="empty"><LoaderCircle className="spin" /></div>
      : page.items.length ? <>
        <div className="asset-grid" aria-busy={pending}>
          {page.items.map(item => <Tile key={item.id + '-' + refresh} product={product} item={item} disabled={pending}
            open={() => select(item, page.categories)} />)}
        </div>
        {page.pages > 1 && <div className="asset-pager">
          <button className="button small" disabled={pending || page.page === 1}
            onClick={() => filter({ page: page.page - 1 })}><ChevronLeft />上一页</button>
          <span>第 {page.page} / {page.pages} 页</span>
          <button className="button small" disabled={pending || page.page === page.pages}
            onClick={() => filter({ page: page.page + 1 })}>下一页<ChevronRight /></button>
        </div>}
      </> : <div className="empty panel"><Images />
        <h2>{filtered ? '没有匹配的图片' : '素材库还没有图片'}</h2>
        <p>{filtered ? '请调整关键词或筛选条件。' : '可在素材中心导入图片。稿件采用的配图和排版底图也会自动入库。'}</p>
      </div>}
  </div>
}

function Tile({ product, item, disabled, open }: { product: number; item: Asset; disabled: boolean; open: () => void }) {
  const [broken, mark] = useState(false)
  return <button className="panel asset-tile" aria-label={'查看素材 ' + item.name}
    title={item.name} disabled={disabled} onClick={open}>
    <span className="asset-frame">
      {broken ? <span><ImageOff />预览不可用</span> :
        <img src={assetUrl(product, item, true)} alt="" loading="lazy" onError={() => mark(true)} />}
      <span className="asset-source">{item.origin === 'local' ? '本地 AI' : '本机导入'}{item.typeset && ' · 排版'}</span>
    </span>
    <strong className="truncate">{item.name}</strong>
    <span className="asset-caption"><span className="truncate">{item.category || '未分类'}</span>
      <span>{item.width} × {item.height}</span>
    </span>
    <span className="asset-caption"><span className={item.used ? 'asset-used' : ''}>
      {item.used ? '已引用' : '未引用'}</span><span>{fileSize(item.size)}</span></span>
  </button>
}
