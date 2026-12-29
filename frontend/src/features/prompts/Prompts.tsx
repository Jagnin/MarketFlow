import { useCallback, useEffect, useState } from 'react'
import { Columns2, GalleryVerticalEnd, MessagesSquare, PenLine, TextQuote } from 'lucide-react'
import { AsyncView } from '../../shared/AsyncView'
import { prompts, type Scope, type Slot } from './api'
import OutputComparison from './OutputComparison'
import { Editor } from './Editor'
import '../../styles/prompts.css'

type Props = { product: number; guard: (editing: boolean) => void; write: () => void }
const sections = [
  { scope: 'writing', title: '写作风格', caption: '所有平台的语气与结构', icon: PenLine },
  { scope: 'platform', title: '平台偏好', caption: '按平台调整措辞和排版', icon: MessagesSquare },
  { scope: 'planning', title: '图文策划', caption: '小红书的分镜与构图', icon: GalleryVerticalEnd },
] as const

export default function Prompts(props: Props) {
  const load = useCallback((signal: AbortSignal) => prompts.list(props.product, signal), [props.product])
  return <div className="content prompt-center">
    <AsyncView load={load}>{slots => <Center {...props} initial={slots} />}</AsyncView>
  </div>
}

function Center({ product, guard, write, initial }: Props & { initial: Slot[] }) {
  const [slots, setSlots] = useState(initial)
  const [outputs, setOutputs] = useState(false)
  const [scope, setScope] = useState<Scope>('writing')
  const [platform, setPlatform] = useState('小红书')
  const [dirty, setDirty] = useState(false)
  const [busy, setBusy] = useState(false)
  const channel = scope === 'platform' ? platform : null
  const slot = slots.find(s => s.scope === scope && s.channel === channel)!

  useEffect(() => {
    if (!dirty && !busy) return
    guard(true)
    const leave = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', leave)
    return () => { guard(false); window.removeEventListener('beforeunload', leave) }
  }, [dirty, busy, guard])

  function switchEditor(change: () => void) {
    if (busy || (dirty && !window.confirm('提示词尚未保存。放弃修改并切换？'))) return
    setDirty(false)
    change()
  }

  return <>
    <div className="page-heading">
      <div><h1>提示词管理</h1>
        <p>{outputs ? '并排查看这个项目的两份 AI 原稿与生成条件。' : '为当前项目设置表达偏好。保存后从下一次 AI 生成开始生效。'}</p>
      </div>
      <div className="segmented">
        <button aria-pressed={!outputs} onClick={() => setOutputs(false)}><TextQuote />编辑提示词</button>
        <button aria-pressed={outputs} disabled={busy} onClick={() => !outputs && switchEditor(() => setOutputs(true))}>
          <Columns2 />初稿对比
        </button>
      </div>
      {outputs && <button className="button primary" onClick={write}><PenLine />去写稿</button>}
    </div>
    {outputs ? <OutputComparison product={product} slots={slots} /> : <>
      <div className="prompt-sections" role="group" aria-label="提示词用途">
        {sections.map(({ scope: key, title, icon: Icon, caption }) => {
          const active = slots.filter(s => s.scope === key && s.active)
          return <button key={key} aria-pressed={scope === key} className="panel" aria-label={title}
            disabled={busy} onClick={() => key !== scope && switchEditor(() => setScope(key))}>
            <span><Icon /></span>
            <div><strong>{title}</strong><small>{caption}</small></div>
            <small>{active.length ? key === 'platform' ? active.length + ' 个平台' : 'v' + active[0].active : '内置'}</small>
          </button>
        })}
      </div>
      {slot && <Editor key={scope + channel} {...{ product, slot, busy, setBusy, setDirty }}
        channels={slots.flatMap(s => s.channel ? [s.channel] : [])}
        choose={value => switchEditor(() => setPlatform(value))}
        update={updated => setSlots(slots.map(s => s === slot ? updated : s))} reload={setSlots} />}
    </>}
  </>
}
