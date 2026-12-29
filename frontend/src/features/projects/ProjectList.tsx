import { useEffect, useRef, useState } from 'react'
import { Check, ChevronRight, Plus, Settings2, Sun, Trees } from 'lucide-react'
import type { Product } from '../../shared/api'
import { Dialog } from '../../shared/Dialog'
import '../../styles/project-summary.css'

type Props = { items: Product[]; current?: number; choose: (product: Product) => void }

function ProjectList({ items, current, choose }: Props) {
  const list = useRef<HTMLDivElement>(null)
  useEffect(() => {
    // Scroll inside the list only, so changing a project doesn't move the whole sidebar.
    const container = list.current
    const active = container?.querySelector<HTMLElement>('[aria-pressed=true]')
    if (!active || !container) return
    const top = active.offsetTop
    if (top < container.scrollTop) container.scrollTop = top
    if (top + active.offsetHeight > container.scrollTop + container.clientHeight) {
      container.scrollTop = top + active.offsetHeight - container.clientHeight
    }
  }, [current, items])

  return <div className="product-list" ref={list}>
    {items.map(p => <button key={p.id} className="nav-item product-item" title={p.name}
      aria-pressed={p.id === current} onClick={() => choose(p)}>
      <span aria-hidden="true" className={'product-symbol color-' + (p.id % 4)}>
        {p.demo ? (p.id === 1 ? <Trees /> : <Sun />) : Array.from(p.name)[0]}
      </span>
      <span className="truncate">{p.name}</span>
      {p.id === current && <Check className="check" />}
    </button>)}
  </div>
}

function normalize(name: string) {
  return name.normalize('NFKC').trim().toLocaleLowerCase()
}

export function ProjectSidebar({ items, current, choose, create, edit }: Props & {
  create: () => void; edit: () => void
}) {
  const [searching, search] = useState(false)
  const [query, filter] = useState('')
  const term = normalize(query)
  const matches = term ? items.filter(p => normalize(p.name).includes(term)) : items
  function close() {
    search(false)
    filter('')
  }
  return <div className="products">
    <div className="nav-label">
      <button className="project-switch" title="搜索或切换项目" aria-label="切换项目" aria-haspopup="dialog"
        onClick={() => search(true)}>运营项目 <span>{items.length}</span><ChevronRight /></button>
      <div className="project-controls">
        {current && <button className="icon" title="项目设置" aria-label="项目设置" onClick={edit}>
          <Settings2 /></button>}
        <button className="icon" title="新建项目" aria-label="新建项目" onClick={create}><Plus /></button>
      </div>
    </div>
    <ProjectList items={items} current={current} choose={choose} />
    {searching && <Dialog title="切换运营项目" close={close}>
      <div className="project-search">
        <input data-focus type="search" aria-label="搜索项目" placeholder="输入项目名称搜索"
          value={query} onChange={e => filter(e.target.value)} />
        {matches.length ? <ProjectList items={matches} current={current} choose={item => {
          close()
          if (item.id !== current) choose(item)
        }} /> : <p className="muted" role="status">没有匹配的项目</p>}
        <button className="button" onClick={() => { close(); create() }}><Plus />新建项目</button>
      </div>
    </Dialog>}
  </div>
}
