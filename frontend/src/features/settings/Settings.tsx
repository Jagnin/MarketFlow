import { lazy, Suspense, useEffect, useState } from 'react'
import { Activity, Database, LoaderCircle, RefreshCw, RotateCcw, Save, ScrollText, SlidersHorizontal } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { yuan } from '../writing/api'
import { LogCenter } from '../logs/LogCenter'
import { logLink } from '../logs/api'
import { system, type Overview } from './api'
import { DiagnosticsPanel } from './DiagnosticsPanel'
import { PreferencesForm, convert, fromSaved, type Draft } from './PreferencesForm'
import { providerName } from './ProviderOptions'
import '../../styles/settings.css'

const Backups = lazy(() => import('./Backups').catch(() => ({
  default: () => <p role="alert">无法加载数据备份，请确认本机服务已启动，再刷新页面。</p>,
})))

const sections = [
  { title: '模型与预算', icon: SlidersHorizontal },
  { title: '数据备份', icon: Database },
  { title: '系统诊断', icon: Activity },
  { title: '运行日志', icon: ScrollText },
] as const
type Section = typeof sections[number]['title']

export function Settings({ guard }: { guard: (dirty: boolean) => void }) {
  const [section, open] = useState<Section>(() => logLink() ? '运行日志' :
    location.hash === '#settings/backups' ? '数据备份' : '模型与预算')
  const [saved, update] = useState<Overview>()
  const [draft, edit] = useState<Draft>()
  const [operation, begin] = useState<'load' | 'save' | 'reset' | null>('load')
  const [confirm, ask] = useState(false)
  const [error, fail] = useState('')
  const [notice, notify] = useState('')
  const [conflict, stale] = useState(false)
  const values = saved && draft && convert(draft, saved.defaults)
  const billingChange = !!(saved && values && (values.generator !== saved.effective.generator ||
    values.planning_generator !== saved.effective.planning_generator ||
    values.daily_limit !== saved.effective.daily_limit || values.monthly_limit !== saved.effective.monthly_limit))
  const dirty = !!(saved && draft && (!values || billingChange || draft.local_art !== saved.effective.local_art))
  const selected = [saved?.effective.generator, saved?.effective.planning_generator]
  const usesCloud = selected.some(id => id && id !== 'mock' && id !== 'local')
  const busy = !!operation
  const editing = section === '模型与预算'

  function select(title: Section) {
    if (title === section) return
    history.replaceState(null, '', title === '运行日志' ? '#settings/logs' : '#settings')
    open(title)
  }

  useEffect(() => {
    if (!dirty) return
    function prevent(event: BeforeUnloadEvent) { event.preventDefault(); event.returnValue = true }
    guard(true)
    window.addEventListener('beforeunload', prevent)
    return () => { guard(false); window.removeEventListener('beforeunload', prevent) }
  }, [dirty, guard])

  function replace(data: Overview) {
    update(data)
    edit(fromSaved(data.effective))
    stale(false)
    fail('')
  }

  async function refresh(signal?: AbortSignal) {
    if (dirty && !window.confirm('重新读取设置会放弃未保存的修改。继续吗？')) return
    begin('load')
    notify('')
    try {
      const data = await system.load(signal)
      if (!signal?.aborted) replace(data)
    } catch (err) {
      if (!signal?.aborted) fail((err as Error).message)
    } finally {
      if (!signal?.aborted) begin(null)
    }
  }

  useEffect(() => {
    const controller = new AbortController()
    void refresh(controller.signal)
    return () => controller.abort()
  }, [])

  async function save(reset: boolean) {
    const preferences = reset ? null : values
    if (!saved || busy || conflict || preferences === undefined || (!reset && (!dirty || !preferences))) return
    begin(reset ? 'reset' : 'save')
    notify('')
    fail('')
    try {
      replace(await system.save(saved.version, preferences))
      notify(reset ? '已恢复默认设置' : '设置已保存')
    } catch (err) {
      stale((err as { status?: number }).status === 409)
      fail((err as Error).message)
    } finally {
      begin(null)
      ask(false)
    }
  }

  function change(fields: Partial<Draft>) {
    if (!draft || busy) return
    edit({ ...draft, ...fields })
    if (!conflict) fail('')
    notify('')
  }

  return <div className="content settings">
    <div className="page-heading">
      <div><h1>系统设置</h1><p>当前工作区的所有项目共用这些设置。</p></div>
      {editing && <button className="button" disabled={busy} onClick={() => refresh()}>
        <RefreshCw className={operation === 'load' ? 'spin' : ''} />刷新设置
      </button>}
    </div>
    <div className="settings-tabs" role="group" aria-label="设置分类">
      {sections.map(({ title, icon: Icon }) =>
        <button key={title} aria-pressed={section === title} onClick={() => select(title)}>
          <Icon />{title}{title === '模型与预算' && dirty && <i aria-hidden="true" />}
        </button>)}
    </div>
    {editing && <>
      {error && <div className="error" role="alert">{error}{conflict && ' 请先刷新设置，再重新核对修改。'}</div>}
      {!saved && busy && <div className="empty" role="status"><LoaderCircle className="spin" />读取设置中…</div>}
      {saved && draft && <form className="settings-form" onSubmit={e => { e.preventDefault(); void save(false) }}>
        <PreferencesForm saved={saved} draft={draft} change={change} busy={busy} />
        {billingChange && (usesCloud || selected.includes('local')) && <small className="settings-warn">
          {usesCloud ? '保存后，当前付费预览会失效，未发出的后续请求将停止。已发出的调用仍可能计费。' :
            '保存后，本地模型请求需重新预览并确认。'}
        </small>}
        <div className="settings-actions">
          <button type="button" className="button" disabled={busy || !saved.customized || conflict}
            onClick={() => ask(true)}><RotateCcw />恢复默认</button>
          <span role="status" className={notice ? 'settings-ok' : 'muted'}>
            {notice || (dirty ? '有未保存的修改' : saved.customized ? '已使用自定义设置' : '使用本机默认设置')}
          </span>
          <div>
            {dirty && <button type="button" className="button" disabled={busy}
              onClick={() => change(fromSaved(saved.effective))}>撤销修改</button>}
            <button type="submit" className="button primary" disabled={busy || !dirty || !values || conflict}>
              {operation === 'save' ? <LoaderCircle className="spin" /> : <Save />}保存设置
            </button>
          </div>
        </div>
      </form>}
    </>}
    {section === '数据备份' && <Suspense fallback={<p role="status">正在加载数据备份…</p>}>
      <Backups />
    </Suspense>}
    <div hidden={section !== '系统诊断'}><DiagnosticsPanel overview={saved} /></div>
    {section === '运行日志' && <LogCenter job={logLink()?.[1]} />}
    {confirm && saved && <Dialog title="恢复默认设置" busy={busy} close={() => ask(false)}>
      <div className="settings-confirm">
        <p>将移除本工作区的自定义设置，放弃未保存的修改，重新使用本机配置。</p>
        <p>写稿选用{providerName(saved, saved.defaults.generator)}，图文策划、智能选题与每日简报
          {saved.defaults.planning_generator ? '选用' + providerName(saved, saved.defaults.planning_generator) : '跟随写稿'}，
          每日上限 {yuan(saved.defaults.daily_limit)}，每月上限 {yuan(saved.defaults.monthly_limit)}，
          {saved.defaults.local_art ? '允许' : '关闭'}本机绘图。</p>
        <p className="muted">不会删除稿件或清零用量。更改文本生成方式或预算会使之前的付费确认失效，已发出的调用仍可能计费。</p>
        <div className="form-actions">
          <button className="button" data-focus disabled={busy} onClick={() => ask(false)}>取消</button>
          <button className="button primary" disabled={busy} onClick={() => save(true)}>确认恢复</button>
        </div>
      </div>
    </Dialog>}
  </div>
}
