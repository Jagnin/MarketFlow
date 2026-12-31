import { lazy, Suspense, useEffect, useState } from 'react'
import {
  ChartNoAxesCombined, Check, ChevronRight, CircleHelp, ClipboardCheck, FolderOpen, HardDrive, History, LayoutDashboard, LibraryBig, Wallpaper,
  CalendarDays, Images, ListChecks, Megaphone, Menu, Moon, PenLine, Plus, Radar, Send, Settings2, Sun, TextQuote, UsersRound, X,
} from 'lucide-react'
import { api, type Product } from './shared/api'
import { AsyncView } from './shared/AsyncView'
import { Dialog } from './shared/Dialog'
import { ProjectSidebar } from './features/projects/ProjectList'
import { Writer, type Seed } from './features/writing/Writer'
import { Workbench } from './features/review/Workbench'
import { ReviewPage } from './features/review/ReviewPage'
import { Publishing } from './features/publishing/Publishing'
import { Accounts } from './features/accounts/Accounts'
import { Dashboard } from './features/dashboard/Dashboard'
import { Jobs } from './features/jobs/Jobs'
import { Settings } from './features/settings/Settings'
import { RecoveryNotice } from './features/settings/RecoveryNotice'
import { LogCenter } from './features/logs/LogCenter'
import { logLink } from './features/logs/api'
import { CurrentJobs, useJobs } from './features/jobs/useJobs'
import { useDrawing } from './features/review/drawing'
import { useBackground } from './features/appearance/BackgroundPicker'
import type { CalendarFocus, Focus } from './features/calendar/api'
import { desktop, firstDesktopVisit } from './features/onboarding/desktop'

const Welcome = lazy(() => import('./features/onboarding/Welcome').catch(() => ({
  default: ({ close }: { close: () => void }) => <Dialog title="欢迎使用 MarketFlow" close={close}>
    <p role="alert">暂时无法加载引导。关闭后可从「使用指南」重新打开。</p>
  </Dialog>,
})))

const Library = lazy(() => import('./features/library/Library').then(
  module => ({ default: module.Library }),
  () => ({ default: () => <div className="empty" role="alert">
    <p>无法加载项目资料，请确认本机服务已启动，再刷新页面。</p>
    <button className="button" onClick={() => location.reload()}>刷新页面</button>
  </div> }),
))

const ProjectDialog = lazy(() => import('./features/projects/ProjectDialog').catch(() => ({
  default: ({ close }: { close: () => void }) => <Dialog title="项目设置" close={close}>
    <p role="alert">无法加载项目设置，请检查本机服务并刷新页面。</p>
  </Dialog>,
})))

const Intelligence = lazy(() => import('./features/intelligence/Intelligence').catch(() => ({
  default: () => <div className="empty" role="alert">
    <p>无法加载市场情报，请确认本机服务已启动，再刷新页面。</p>
    <button className="button" onClick={() => location.reload()}>刷新页面</button>
  </div>,
})))

const Campaigns = lazy(() => import('./features/campaigns/Campaigns').catch(() => ({
  default: () => <div className="empty" role="alert">
    <p>无法加载营销活动，请确认本机服务已启动，再刷新页面。</p>
    <button className="button" onClick={() => location.reload()}>刷新页面</button>
  </div>,
})))

const Calendar = lazy(() => import('./features/calendar/Calendar').catch(() => ({
  default: () => <div className="empty" role="alert">
    <p>无法加载内容日历，请确认本机服务已启动，再刷新页面。</p>
    <button className="button" onClick={() => location.reload()}>刷新页面</button>
  </div>,
})))

const Assets = lazy(() => import('./features/assets/Assets').then(
  module => ({ default: module.Assets }),
  () => ({ default: () => <div className="empty" role="alert">
    <p>无法加载素材中心，请确认本机服务已启动，再刷新页面。</p>
    <button className="button" onClick={() => location.reload()}>刷新页面</button>
  </div> }),
))

const Prompts = lazy(() => import('./features/prompts/Prompts').catch(() => ({
  default: () => <div className="empty" role="alert">
    <p>无法加载提示词管理，请确认本机服务已启动，再刷新页面。</p>
    <button className="button" onClick={() => location.reload()}>刷新页面</button>
  </div>,
})))

const routes = {
  intelligence: '#intelligence', campaigns: '#campaigns',
  board: '', dashboard: '#dashboard', calendar: '#calendar', queue: '#review', writer: '#write', jobs: '#jobs', accounts: '#accounts',
  publish: '#publish', library: '#library', assets: '#assets', prompts: '#prompts', history: '#history', settings: '#settings',
}
type Page = keyof typeof routes | number

// Old single-ID links resolve within the selected product.
function reviewLink() {
  return /^#review\/(?:(\d+)\/)?(\d+)$/.exec(location.hash)
}

function currentView(): Page {
  if (logLink() || location.hash === '#settings/backups') return 'settings'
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
  return <AsyncView load={api.products} fallback={(message, retry) =>
    <main className="content settings">
      <div className="page-heading">
        <div><h1>工作区加载失败</h1><p role="alert">{message}</p></div>
        <button className="button" onClick={retry}>重新连接</button>
      </div>
      <LogCenter job={logLink()?.[1]} />
    </main>
  }>{products => <Workspace initial={products} />}</AsyncView>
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
  const [settingsVisit, revisitSettings] = useState(0)
  const [source, setSource] = useState<Seed>()
  const [publishItem, setPublishItem] = useState<string>()
  const [calendarItem, setCalendarItem] = useState<CalendarFocus>()
  const [editing, setEditing] = useState(false)
  const drawing = useDrawing()
  const [modal, setModal] = useState<'create' | 'project' | 'help' | 'welcome' | null>(
    () => firstDesktopVisit() ? 'welcome' : null)
  const [projectNotice, notify] = useState('')
  const [mobileNav, setMobileNav] = useState(false)
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === 'dark')
  const background = useBackground()
  const missingProduct = typeof view === 'number' && !!reviewLink()?.[1] && !products.some(p => p.id === selected)
  const current = products.find(p => p.id === selected) ?? (missingProduct ? undefined : products[0])
  const tasks = useJobs(current?.id, view === 'jobs')
  const title = typeof view === 'number' ? '稿件审核' :
    { intelligence: '市场情报', campaigns: '营销活动', library: '项目资料', prompts: '提示词管理', history: '版本记录', writer: 'AI 写稿', jobs: '任务中心', board: '工作台',
      dashboard: '运营概览', calendar: '内容日历', assets: '素材中心', queue: '审核中心', accounts: '账号中心', publish: '发布中心', settings: '系统设置' }[view]

  useEffect(() => {
    if (!projectNotice) return
    const timer = setTimeout(() => notify(''), 3600)
    return () => clearTimeout(timer)
  }, [projectNotice])

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('mf.theme', dark ? 'dark' : 'light')
  }, [dark])
  useEffect(() => {
    document.title = [title, view !== 'settings' && current?.name, 'MarketFlow'].filter(Boolean).join(' · ')
    if (current) localStorage.setItem('mf.product', String(current.id))
  }, [title, view, current])
  useEffect(() => {
    const previous = location.href
    function followLink() {
      if (modal === 'create' || modal === 'project') {
        history.replaceState(null, '', previous)
        return
      }
      if (!allowLeave(editing)) {
        history.replaceState(null, '', hashFor(view, current?.id))
        return
      }
      const linkedProduct = reviewLink()?.[1]
      if (modal === 'welcome') setModal(null)
      if (linkedProduct) setSelected(Number(linkedProduct))
      setSource(undefined)
      setCalendarItem(undefined)
      setPublishItem(undefined)
      const next = currentView()
      setView(next)
      if (next === 'settings' && view === next) revisitSettings(value => value + 1)
      if (next === 'jobs' || next === 'settings') window.scrollTo(0, 0)
      setMobileNav(false)
    }
    window.addEventListener('hashchange', followLink)
    return () => window.removeEventListener('hashchange', followLink)
  }, [view, editing, current?.id, modal])

  function navigate(next: Page, target?: string | CalendarFocus) {
    if (view !== next && !allowLeave(editing)) return
    if (typeof next === 'number' && current) setSelected(current.id)
    setPublishItem(next === 'publish' && typeof target === 'string' ? target : undefined)
    setCalendarItem(next === 'calendar' && typeof target === 'object' ? target : undefined)
    if (next !== 'settings' || view !== 'settings') history.replaceState(null, '', hashFor(next, current?.id))
    setView(next)
    setMobileNav(false)
    window.scrollTo(0, 0)
  }

  function writeFrom(snapshot?: Seed) {
    setSource(snapshot)
    navigate('writer')
  }

  function schedule(target: Focus) {
    navigate('calendar', target)
  }

  function switchTo(p: Product, destination?: 'library' | 'writer') {
    if (!allowLeave(editing)) return false
    const next = destination ?? (view === 'board' || view === 'dashboard' || view === 'queue' || view === 'jobs'
      || view === 'accounts' || view === 'publish' || view === 'assets' || view === 'prompts' || view === 'calendar'
      || view === 'intelligence' || view === 'campaigns' ? view : 'library')
    if (next === 'writer') setSource(undefined)
    setPublishItem(undefined)
    setCalendarItem(undefined)
    setSelected(p.id)
    setView(next)
    history.replaceState(null, '', hashFor(next))
    setMobileNav(false)
    window.scrollTo(0, 0)
    return true
  }

  function savedProject(product: Product) {
    setModal(null)
    if (modal === 'create') {
      setProducts(items => [...items, product])
      const switched = switchTo(product, 'library')
      notify(switched ? '项目已创建，可导入第一份资料' : '项目已创建，可从左侧切换')
    } else {
      setProducts(items => items.map(p => p.id === product.id ? product : p))
      notify(view === 'writer' ? '项目设置已保存，保留当前写稿输入' : '项目设置已保存')
    }
  }

  function editProject() {
    setMobileNav(false)
    setModal('project')
  }

  function newProduct() {
    setMobileNav(false)
    setModal('create')
  }

  return <div className="workspace" data-background={background.name} onKeyDown={e => { if (e.key === 'Escape') setMobileNav(false) }}>
    {background.layer}
    {mobileNav && <button className="veil" aria-label="关闭导航" onClick={() => setMobileNav(false)} />}
    <aside className={'sidebar' + (mobileNav ? ' is-open' : '')}>
      <div className="brand">
        <img src="/mark.svg" alt="" width="34" height="34" /><span>Market<span>Flow</span></span>
        <button className="icon mobile" onClick={() => setMobileNav(false)} aria-label="收起导航"><X /></button>
      </div>
      <nav aria-label="工作区">
        <div className="nav-label">工作区</div>
        <button className="nav-item" aria-current={view === 'board' ? 'page' : undefined}
          onClick={() => navigate('board')}><LayoutDashboard />工作台</button>
        <button className="nav-item" aria-current={view === 'dashboard' ? 'page' : undefined}
          onClick={() => navigate('dashboard')}><ChartNoAxesCombined />运营概览</button>
        <button className="nav-item" aria-current={view === 'intelligence' ? 'page' : undefined}
          onClick={() => navigate('intelligence')}><Radar />市场情报</button>
        <button className="nav-item" aria-current={view === 'campaigns' ? 'page' : undefined}
          onClick={() => navigate('campaigns')}><Megaphone />营销活动</button>
        <button className="nav-item" aria-current={view === 'calendar' ? 'page' : undefined}
          onClick={() => navigate('calendar')}><CalendarDays />内容日历</button>
        <button className="nav-item" aria-current={view === 'writer' ? 'page' : undefined}
          onClick={() => writeFrom()}><PenLine />AI 写稿</button>
        <button className="nav-item" aria-current={view === 'jobs' ? 'page' : undefined}
          aria-label="任务中心" aria-description={tasks.pending ? tasks.pending + ' 个任务进行中' : undefined}
          onClick={() => navigate('jobs')}>
          <ListChecks />任务中心
          {!!tasks.pending && <span className="pill" id="jobs-count" aria-hidden="true">{tasks.pending}</span>}
        </button>
        <button className="nav-item" aria-current={view === 'queue' || typeof view === 'number' ? 'page' : undefined}
          onClick={() => navigate('queue')}><ClipboardCheck />审核中心</button>
        <button className="nav-item" aria-current={view === 'publish' ? 'page' : undefined}
          onClick={() => navigate('publish')}><Send />发布中心</button>
        <button className="nav-item" aria-current={view === 'accounts' ? 'page' : undefined}
          onClick={() => navigate('accounts')}><UsersRound />账号中心</button>
        <div className="nav-label library-divider">知识库</div>
        <button className="nav-item" aria-current={view === 'library' ? 'page' : undefined}
          onClick={() => navigate('library')}><LibraryBig />项目资料</button>
        <button className="nav-item" aria-current={view === 'assets' ? 'page' : undefined}
          onClick={() => navigate('assets')}><Images />素材中心</button>
        <button className="nav-item" aria-current={view === 'prompts' ? 'page' : undefined}
          onClick={() => navigate('prompts')}><TextQuote />提示词管理</button>
        <button className="nav-item" aria-current={view === 'history' ? 'page' : undefined}
          onClick={() => navigate('history')}><History />版本记录</button>
      </nav>
      <ProjectSidebar items={products} current={current?.id} choose={switchTo} create={newProduct} edit={editProject} />
      <div className="sidebar-foot">
        <button className="nav-item" aria-current={view === 'settings' ? 'page' : undefined}
          onClick={() => navigate('settings')}><Settings2 />系统设置</button>
        <button className="nav-item" onClick={() => { setModal('help'); setMobileNav(false) }}><CircleHelp />使用指南</button>
        <button className="nav-item" onClick={() => setDark(!dark)}>{dark ? <Sun /> : <Moon />}{dark ? '浅色模式' : '深色模式'}</button>
      </div>
    </aside>

    <main>
      <header className="topbar">
        <button className="icon mobile" aria-label="展开导航" onClick={() => setMobileNav(true)}><Menu /></button>
        <span className="crumb">{title}</span>
        {view !== 'settings' && current && <><ChevronRight className="crumb" />
          <strong className="truncate">{current.name}</strong>
          {current.demo && <span className="pill">虚构示例</span>}</>}
        {drawing && drawing.product === current?.id ?
          <button className="local pill" onClick={() => navigate(drawing.id)}>
            #{drawing.id} {drawing.state === 'drawing' ? '绘图中' : drawing.state === 'ready' ? '配图已生成' : '绘图失败'}
          </button> :
          <span className="local"><HardDrive />本机工作区</span>}
        <button className="wall-trigger" aria-label="更换背景" aria-haspopup="dialog" title="更换背景"
          disabled={!background.loaded} onClick={background.open}><Wallpaper /><span>更换背景</span></button>
      </header>
      {view === 'board' && <RecoveryNotice />}
      {view === 'settings' ? <Settings key={settingsVisit} guard={setEditing} /> : current ? <>
        {(view === 'board' || view === 'queue') && <Workbench key={view + current.id} product={current.id}
          queue={view === 'queue'} write={() => writeFrom()} open={navigate} />}
        {typeof view === 'number' && <CurrentJobs.Provider value={tasks}>
          <ReviewPage key={current.id + '-' + view} id={view} product={current.id} schedule={schedule}
            back={() => navigate('queue')} open={navigate} publish={key => navigate('publish', key)} rewrite={writeFrom} guard={setEditing} />
        </CurrentJobs.Provider>}
        {view === 'writer' && <Writer key={current.id} product={current} initialSource={source} schedule={schedule}
          library={() => navigate('library')} open={navigate} />}
        {view === 'jobs' && <Jobs key={current.id} tasks={tasks} open={navigate} write={() => writeFrom()} />}
        {view === 'publish' && <Publishing key={current.id} product={current.id} initialItem={publishItem} schedule={schedule}
          review={() => navigate('queue')} accounts={() => navigate('accounts')} open={navigate} guard={setEditing} />}
        {view === 'accounts' && <Accounts key={current.id} product={current.id} />}
        {view === 'dashboard' && <Dashboard product={current.id} navigate={navigate} />}
        {view === 'intelligence' && <Suspense fallback={<div className="empty" role="status">正在打开市场情报…</div>}>
          <Intelligence key={current.id} product={current} guard={setEditing} write={writeFrom}
            calendar={at => navigate('calendar', at ? { day: at.slice(0, 10) } : undefined)} />
        </Suspense>}
        {view === 'campaigns' && <Suspense fallback={<div className="empty" role="status">正在打开营销活动…</div>}>
          <Campaigns key={current.id} product={current.id} guard={setEditing} write={writeFrom} review={navigate}
            publish={key => navigate('publish', key)}
            intelligence={() => navigate('intelligence')} calendar={day => navigate('calendar', { day })} />
        </Suspense>}
        {view === 'calendar' && <Suspense fallback={<div className="empty" role="status">正在打开内容日历…</div>}>
          <Calendar key={current.id} product={current.id} focus={calendarItem} guard={setEditing}
            open={navigate} publish={key => navigate('publish', key)} write={writeFrom} />
        </Suspense>}
        {view === 'prompts' && <Suspense fallback={<div className="empty" role="status">正在打开提示词管理…</div>}>
          <Prompts key={current.id} product={current.id} guard={setEditing} write={() => writeFrom()} />
        </Suspense>}
        {view === 'assets' && <Suspense fallback={<div className="empty" role="status">正在打开素材中心…</div>}>
          <Assets key={current.id} product={current.id} open={navigate} />
        </Suspense>}
        {(view === 'library' || view === 'history') && <Suspense fallback={<div className="empty" role="status">正在打开项目资料…</div>}>
          <Library key={current.id} product={current} view={view} navigate={navigate} writeFrom={writeFrom} configure={editProject} />
        </Suspense>}
      </> : missingProduct ?
        <section className="empty welcome"><FolderOpen /><h1>找不到稿件所属的项目</h1>
          <p>请检查链接或选择本机已有的项目。</p>
          <button className="button" onClick={() => navigate('board')}>返回工作台</button>
        </section> :
        <section className="empty welcome"><FolderOpen /><h1>创建第一个运营项目</h1>
          <p>为品牌、社团或个人账号选择场景，导入虚构的 Markdown 资料开始创作。</p>
          <button className="button primary" onClick={newProduct}><Plus />创建项目</button>
        </section>}
    </main>
    {background.picker}
    {projectNotice && <div role="status" className="toast"><Check />{projectNotice}
      <button className="icon" aria-label="关闭项目提示" onClick={() => notify('')}><X /></button>
    </div>}
    {(modal === 'create' || modal === 'project') && <Suspense fallback={null}>
      <ProjectDialog product={modal === 'project' ? current : undefined} close={() => setModal(null)} done={savedProject} />
    </Suspense>}
    {modal === 'welcome' && <Suspense fallback={null}>
      <Welcome products={products} close={() => setModal(null)} create={newProduct}
        example={item => { if (switchTo(item, 'writer')) setModal(null) }} />
    </Suspense>}
    {modal === 'help' && <Dialog title="MarketFlow 使用指南" close={() => setModal(null)}>
      {desktop && <button className="button small" onClick={() => setModal('welcome')}>重新打开欢迎引导</button>}
      <ol className="guide">
        <li>点击右上角「更换背景」预览内置背景或选择本机图片。左下角可切换深浅模式。外观仅保存在当前浏览器。</li>
        <li>在左侧「运营项目」旁点加号新建项目，点设置图标调整场景、受众、语言和主要平台。切换项目即可查看各自的资料、稿件与排期。</li>
        <li>在「运营概览」查看当前项目近 7 天或 30 天的创作、账号日报、发布记录和费用。账号数据需要手动录入。</li>
        <li>在「内容日历」安排选题或关联稿件，在「未排期」中给现有稿件定时间。计划使用北京时间，到期只在日历内提示。改版后要重新关联。模拟发布和手动登记分开显示。</li>
        <li>选择「导入资料」，上传不超过 1 MiB 的 UTF-8 Markdown 文件，按需填写来源。</li>
        <li>在「素材中心」给图片命名、分类，查看引用或保存品牌模板。在审核页点「从素材库选择」复用图片，采用后会生成需要重审的新草稿。</li>
        <li>在「提示词管理」保存写作风格、平台偏好和图文策划版本。先用虚构样本预览，生成后可对比 AI 初稿。保存和切换版本不调用模型。</li>
        <li>修订已有资料时选择「添加版本」。在版本菜单中切换快照，或从「版本记录」打开历史原文。</li>
        <li>「阅读」按段落显示内容，「原文」保留 Markdown 标记。链接、图片和 HTML 仅作文字展示。</li>
        <li>在「AI 写稿」中选段，选择不同平台和稿型，同题生成的稿件可以独立审核。</li>
        <li>在「任务中心」查看当前项目的后台进度、结果和日志。付费任务不会自动重试，取消也可能产生已发出请求的费用。</li>
        <li>「系统设置」对整个工作区生效，可调整生成方式和预算、管理本机备份、检查数据库与版本。</li>
        <li>「市场情报」支持录入线索，按平台和读者生成选题。先核对来源，再决定写稿或加入日历。</li>
        <li>在「营销活动」设置目标与预算，把选题或稿件排入日历，也可关联已有排期。只有手动登记发布才计入进度。活动状态不会触发发布或扣费。</li>
        <li>在「数据备份」可以设置每日自动备份。确认恢复后暂停写入，安全退出并重新启动才会切换工作区。</li>
        <li>遇到报错，可在「系统设置 → 运行日志」中搜索追踪号或任务编号，查看处理建议或导出诊断报告。</li>
        <li>从工作台打开稿件，核对原文，提交审核后逐份批准或退回。修改已批稿件会生成新草稿。</li>
        <li>在审核页选择「添加配图」，使用本机模型绘制或导入图片。采用、更换或移除配图都需要重新审核。</li>
        <li>小红书稿件可打开「AI 图文策划」，用本机模板或选定的策划模型拆分画面。改好每页图文后，在本机绘图并排版。</li>
        <li>在「品牌设置」中改名称、字体和配色，用「整组智能排版」安排封面、步骤、知识卡片和总结。已有同画幅、同张数的图片可「沿用本版底图排版」。</li>
        <li>小红书稿件可「批量制图」，本机每篇最多 9 张，第一张为封面。保存顺序会产生新版，批准前须逐张确认。</li>
        <li>只有当前批准版可以复制或导出。可单独下载文案和配图，也可从小红书助手按顺序打包。</li>
        <li>在「发布中心」选择同平台账号模拟发布。小红书稿件还可用「小红书发布助手」分开复制标题、正文和下载素材包。打开创作平台不会自动发帖。</li>
        <li>「登记笔记链接」只记录你确认已手动发布的笔记，未经平台核验。模拟和手动记录都可以单独回填数据。</li>
        <li>「账号中心」按项目记录账号和每日数据。请使用虚构示例，系统不会登录平台或发帖。</li>
      </ol>
      <p className="form-hint">模板在本机运行。可在「系统设置」为写稿和策划分别选择模型。请核对预览中的接收地址、每次调用的内容和整组费用再确认。本机推理也需确认。请只使用虚构资料，稿件不会自动发布。</p>
    </Dialog>}
  </div>
}
