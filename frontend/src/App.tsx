import { useEffect, useState } from 'react'
import {
  Check, ChevronRight, CircleHelp, FolderOpen, HardDrive, History, LibraryBig, Menu,
  Moon, Plus, Sun, Trees, X,
} from 'lucide-react'
import { api, type Product } from './shared/api'
import { AsyncView } from './shared/AsyncView'
import { Dialog } from './shared/Dialog'
import { ProductForm } from './features/library/Forms'
import { Library, type View } from './features/library/Library'

export function App() {
  return <AsyncView load={api.products}>{products => <Workspace initial={products} />}</AsyncView>
}

function Workspace({ initial }: { initial: Product[] }) {
  const [products, setProducts] = useState(initial)
  const [selected, setSelected] = useState(Number(localStorage.getItem('mf.product')))
  const [view, setView] = useState<View>('library')
  const [modal, setModal] = useState<'create' | 'help' | null>(null)
  const [mobileNav, setMobileNav] = useState(false)
  const [dark, setDark] = useState(() => {
    const choice = localStorage.getItem('mf.theme')
    return choice ? choice === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches
  })
  const current = products.find(p => p.id === selected) ?? products[0]
  const title = view === 'library' ? '产品资料' : '版本记录'

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('mf.theme', dark ? 'dark' : 'light')
  }, [dark])
  useEffect(() => {
    document.title = [title, current?.name, 'MarketFlow'].filter(Boolean).join(' · ')
  }, [title, current])

  function navigate(next: View) {
    setView(next)
    setMobileNav(false)
  }

  function switchTo(p: Product) {
    setSelected(p.id)
    localStorage.setItem('mf.product', String(p.id))
    navigate('library')
  }

  function created(product: Product) {
    setProducts([...products, product])
    switchTo(product)
    setModal(null)
  }

  function newProduct() {
    setMobileNav(false)
    setModal('create')
  }

  return <div className="workspace" onKeyDown={e => { if (e.key === 'Escape') setMobileNav(false) }}>
    {mobileNav && <button className="veil" aria-label="关闭导航" onClick={() => setMobileNav(false)} />}
    <aside className={'sidebar' + (mobileNav ? ' is-open' : '')}>
      <div className="brand">
        <img src="/mark.svg" alt="" width="33" height="33" />MarketFlow
        <button className="icon mobile" onClick={() => setMobileNav(false)} aria-label="收起导航"><X /></button>
      </div>
      <nav aria-label="工作区">
        <div className="nav-label">工作区</div>
        <button className="nav-item" aria-current={view === 'library' ? 'page' : undefined}
          onClick={() => navigate('library')}><LibraryBig />产品资料</button>
        <button className="nav-item" aria-current={view === 'history' ? 'page' : undefined}
          onClick={() => navigate('history')}><History />版本记录</button>
      </nav>
      <div className="products">
        <div className="nav-label">我的产品
          <button className="icon" title="新建产品" aria-label="新建产品" onClick={newProduct}><Plus /></button>
        </div>
        <div className="product-list">
          {products.map(p => <button key={p.id} className="nav-item product-item"
            aria-pressed={p.id === current?.id} onClick={() => switchTo(p)}>
            <span className={'product-symbol color-' + (p.id % 4)}>
              {p.demo ? (p.id === 1 ? <Trees /> : <Sun />) : Array.from(p.name)[0]}
            </span>
            <span className="truncate">{p.name}</span>
            {p.id === current?.id && <Check className="check" />}
          </button>)}
        </div>
      </div>
      <div className="sidebar-foot">
        <button className="nav-item" onClick={() => { setModal('help'); setMobileNav(false) }}><CircleHelp />使用指南</button>
        <button className="nav-item" onClick={() => setDark(!dark)}>{dark ? <Sun /> : <Moon />}{dark ? '浅色模式' : '深色模式'}</button>
      </div>
    </aside>

    <main>
      <header className="topbar">
        <button className="icon mobile" aria-label="展开导航" onClick={() => setMobileNav(true)}><Menu /></button>
        <span className="crumb">{title}</span>
        {current && <><ChevronRight className="crumb" />
          <strong className="truncate">{current.name}</strong>
          {current.demo && <span className="pill">虚构示例</span>}</>}
        <span className="local"><HardDrive />仅保存在本机</span>
      </header>
      {current ? <Library key={current.id} product={current} view={view} navigate={navigate} /> :
        <section className="empty welcome"><FolderOpen /><h1>创建第一份产品资料库</h1>
          <p>使用虚构产品和 Markdown 资料，试试版本管理。</p>
          <button className="button primary" onClick={newProduct}><Plus />创建产品</button>
        </section>}
    </main>
    {modal === 'create' && <ProductForm close={() => setModal(null)} done={created} />}
    {modal === 'help' && <Dialog title="资料库使用指南" close={() => setModal(null)}>
      <ol className="guide">
        <li>从左侧切换产品。点击「我的产品」旁的加号可新建独立资料库。</li>
        <li>选择「导入资料」，上传不超过 1 MiB 的 UTF-8 Markdown 文件，按需填写来源。</li>
        <li>修订已有资料时选择「添加版本」。在版本菜单中切换快照，或从「版本记录」打开历史原文。</li>
        <li>「阅读」按段落显示内容，「原文」保留 Markdown 标记。链接、图片和 HTML 仅作文字展示。</li>
      </ol>
      <p className="form-hint">本阶段仅作本机模拟，请使用虚构资料。尚未接入模型和发布平台。</p>
    </Dialog>}
  </div>
}
