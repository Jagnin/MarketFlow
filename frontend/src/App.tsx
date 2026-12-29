import { useEffect, useState } from 'react'
import {
  Check, ChevronRight, CircleHelp, ClipboardCheck, FolderOpen, HardDrive, History, LayoutDashboard, LibraryBig, Menu,
  Moon, PenLine, Plus, Send, Sun, Trees, UsersRound, X,
} from 'lucide-react'
import { api, type Product } from './shared/api'
import { AsyncView } from './shared/AsyncView'
import { Dialog } from './shared/Dialog'
import { ProductForm } from './features/library/Forms'
import { Library } from './features/library/Library'
import { Writer, type Seed } from './features/writing/Writer'
import { Workbench } from './features/review/Workbench'
import { ReviewPage } from './features/review/ReviewPage'
import { Publishing } from './features/publishing/Publishing'
import { Accounts } from './features/accounts/Accounts'
import { useDrawing } from './features/review/drawing'

const routes = { board: '', queue: '#review', writer: '#write', accounts: '#accounts', publish: '#publish', library: '#library', history: '#history' }
type Page = keyof typeof routes | number

// Old single-ID links resolve within the selected product.
function reviewLink() {
  return /^#review\/(?:(\d+)\/)?(\d+)$/.exec(location.hash)
}

function currentView(): Page {
  const match = reviewLink()
  if (match) return Number(match[2])
  return (Object.keys(routes) as (keyof typeof routes)[]).find(k => routes[k] === location.hash) ?? 'board'
}

function hashFor(view: Page, product?: number) {
  const scoped = product ? product + '/' : ''
  return location.pathname + location.search + (typeof view === 'number' ? '#review/' + scoped + view : routes[view])
}

function allowLeave(editing: boolean) {
  return !editing || window.confirm('还有未保存的修改。放弃修改并离开？')
}

export function App() {
  return <AsyncView load={api.products}>{products => <Workspace initial={products} />}</AsyncView>
}

function Workspace({ initial }: { initial: Product[] }) {
  const [products, setProducts] = useState(initial)
  const [selected, setSelected] = useState(() => {
    const linked = reviewLink()?.[1]
    if (linked) return Number(linked)
    const saved = Number(localStorage.getItem('mf.product'))
    return initial.find(p => p.id === saved)?.id ?? initial[0]?.id ?? 0
  })
  const [view, setView] = useState(currentView)
  const [source, setSource] = useState<Seed>()
  const [publishItem, setPublishItem] = useState<string>()
  const [editing, setEditing] = useState(false)
  const drawing = useDrawing()
  const [modal, setModal] = useState<'create' | 'help' | null>(null)
  const [mobileNav, setMobileNav] = useState(false)
  const [dark, setDark] = useState(() => {
    const choice = localStorage.getItem('mf.theme')
    return choice ? choice === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches
  })
  const missingProduct = typeof view === 'number' && !!reviewLink()?.[1] && !products.some(p => p.id === selected)
  const current = products.find(p => p.id === selected) ?? (missingProduct ? undefined : products[0])
  const title = typeof view === 'number' ? '稿件审核' :
    { library: '产品资料', history: '版本记录', writer: 'AI 写稿', board: '工作台', queue: '审核中心', accounts: '账号中心', publish: '发布中心' }[view]

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('mf.theme', dark ? 'dark' : 'light')
  }, [dark])
  useEffect(() => {
    document.title = [title, current?.name, 'MarketFlow'].filter(Boolean).join(' · ')
    if (current) localStorage.setItem('mf.product', String(current.id))
  }, [title, current])
  useEffect(() => {
    function followLink() {
      if (!allowLeave(editing)) {
        history.replaceState(null, '', hashFor(view, current?.id))
        return
      }
      const linkedProduct = reviewLink()?.[1]
      if (linkedProduct) setSelected(Number(linkedProduct))
      setSource(undefined)
      setPublishItem(undefined)
      setView(currentView())
      setMobileNav(false)
    }
    window.addEventListener('hashchange', followLink)
    return () => window.removeEventListener('hashchange', followLink)
  }, [view, editing, current?.id])

  function navigate(next: Page, target?: string) {
    if (view !== next && !allowLeave(editing)) return
    if (typeof next === 'number' && current) setSelected(current.id)
    setPublishItem(next === 'publish' ? target : undefined)
    history.replaceState(null, '', hashFor(next, current?.id))
    setView(next)
    setMobileNav(false)
    window.scrollTo(0, 0)
  }

  function writeFrom(snapshot?: Seed) {
    setSource(snapshot)
    navigate('writer')
  }

  function switchTo(p: Product) {
    if (!allowLeave(editing)) return
    const next = view === 'board' || view === 'queue' || view === 'accounts' || view === 'publish' ? view : 'library'
    setPublishItem(undefined)
    setSelected(p.id)
    setView(next)
    history.replaceState(null, '', hashFor(next))
    setMobileNav(false)
    window.scrollTo(0, 0)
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
        <button className="nav-item" aria-current={view === 'board' ? 'page' : undefined}
          onClick={() => navigate('board')}><LayoutDashboard />工作台</button>
        <button className="nav-item" aria-current={view === 'writer' ? 'page' : undefined}
          onClick={() => writeFrom()}><PenLine />AI 写稿</button>
        <button className="nav-item" aria-current={view === 'queue' || typeof view === 'number' ? 'page' : undefined}
          onClick={() => navigate('queue')}><ClipboardCheck />审核中心</button>
        <button className="nav-item" aria-current={view === 'publish' ? 'page' : undefined}
          onClick={() => navigate('publish')}><Send />发布中心</button>
        <button className="nav-item" aria-current={view === 'accounts' ? 'page' : undefined}
          onClick={() => navigate('accounts')}><UsersRound />账号中心</button>
        <div className="nav-label library-divider">知识库</div>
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
        {drawing && drawing.product === current?.id ?
          <button className="local pill" onClick={() => navigate(drawing.id)}>
            #{drawing.id} {drawing.state === 'drawing' ? '绘图中' : drawing.state === 'ready' ? '配图已生成' : '绘图失败'}
          </button> :
          <span className="local"><HardDrive />本机工作区</span>}
      </header>
      {current ? <>
        {(view === 'board' || view === 'queue') && <Workbench key={view + current.id} product={current.id}
          queue={view === 'queue'} write={() => writeFrom()} open={navigate} />}
        {typeof view === 'number' && <ReviewPage key={current.id + '-' + view} id={view} product={current.id}
          back={() => navigate('queue')} open={navigate} publish={key => navigate('publish', key)} rewrite={writeFrom} guard={setEditing} />}
        {view === 'writer' && <Writer key={current.id} product={current} initialSource={source}
          library={() => navigate('library')} open={navigate} />}
        {view === 'publish' && <Publishing key={current.id} product={current.id} initialItem={publishItem}
          review={() => navigate('queue')} accounts={() => navigate('accounts')} open={navigate} guard={setEditing} />}
        {view === 'accounts' && <Accounts key={current.id} product={current.id} />}
        {(view === 'library' || view === 'history') && <Library key={current.id} product={current}
          view={view} navigate={navigate} writeFrom={writeFrom} />}
      </> : missingProduct ?
        <section className="empty welcome"><FolderOpen /><h1>找不到稿件所属的产品</h1>
          <p>请检查链接或选择本机已有的产品。</p>
          <button className="button" onClick={() => navigate('board')}>返回工作台</button>
        </section> :
        <section className="empty welcome"><FolderOpen /><h1>创建第一份产品资料库</h1>
          <p>使用虚构产品和 Markdown 资料，试试版本管理。</p>
          <button className="button primary" onClick={newProduct}><Plus />创建产品</button>
        </section>}
    </main>
    {modal === 'create' && <ProductForm close={() => setModal(null)} done={created} />}
    {modal === 'help' && <Dialog title="MarketFlow 使用指南" close={() => setModal(null)}>
      <ol className="guide">
        <li>从左侧切换产品。点击「我的产品」旁的加号可新建独立资料库。</li>
        <li>选择「导入资料」，上传不超过 1 MiB 的 UTF-8 Markdown 文件，按需填写来源。</li>
        <li>修订已有资料时选择「添加版本」。在版本菜单中切换快照，或从「版本记录」打开历史原文。</li>
        <li>「阅读」按段落显示内容，「原文」保留 Markdown 标记。链接、图片和 HTML 仅作文字展示。</li>
        <li>在「AI 写稿」中选段，选择不同平台和稿型，同题生成的稿件可以独立审核。</li>
        <li>从工作台打开稿件，核对原文，提交审核后逐份批准或退回。修改已批稿件会生成新草稿。</li>
        <li>在审核页选择「添加配图」，使用本机模型绘制或导入图片。采用、更换或移除配图都需要重新审核。</li>
        <li>小红书稿件可打开「AI 图文策划」，用本机模板或确认费用后由 DeepSeek 拆分画面。改好每页图文后，在本机绘图并排版。</li>
        <li>在「品牌设置」中改名称、字体和配色，用「整组智能排版」安排封面、步骤、知识卡片和总结。已有同画幅、同张数的图片可「沿用本版底图排版」。</li>
        <li>小红书稿件可「批量制图」，本机每篇最多 9 张，第一张为封面。保存顺序会产生新版，批准前须逐张确认。</li>
        <li>只有当前批准版可以复制或导出。可单独下载文案和配图，也可从小红书助手按顺序打包。</li>
        <li>在「发布中心」选择同平台账号模拟发布。小红书稿件还可用「小红书发布助手」分开复制标题、正文和下载素材包。打开创作平台不会自动发帖。</li>
        <li>「登记笔记链接」只记录你确认已手动发布的笔记，未经平台核验。模拟和手动记录都可以单独回填数据。</li>
        <li>「账号中心」按产品记录账号和每日数据。请使用虚构示例，系统不会登录平台或发帖。</li>
      </ol>
      <p className="form-hint">模板在本机运行，DeepSeek 需要另行配置。请核对预览中每次调用的内容和整组费用再确认。请只使用虚构资料，稿件不会对外发布。</p>
    </Dialog>}
  </div>
}
