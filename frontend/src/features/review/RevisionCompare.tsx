import { useMemo, useState } from 'react'
import { ArrowRight, BookOpen, FileText, Images, RotateCcw } from 'lucide-react'
import { dateText } from '../../shared/api'
import type { Snapshot } from './api'
import { diffText, foldContext, type DiffPart } from './textDiff'
import { ImageChanges } from './ImageChanges'
import '../../styles/revision-compare.css'

type Props = {
  product: number
  id: number
  history: Snapshot[]
  initial: Snapshot
  reuse: (previous: Snapshot) => void
}

function state(snapshot: Snapshot) {
  const last = snapshot.events.at(-1)
  return last ? { approve: '已批准', return: '已退回', submit: '待审核' }[last.action] : '草稿'
}

function sameDocument(a: Snapshot, b: Snapshot) {
  return a.document_id === b.document_id && a.number === b.number &&
    a.filename === b.filename && a.source === b.source
}

function sameQuotes(a: Snapshot, b: Snapshot) {
  return a.excerpts.length === b.excerpts.length && a.excerpts.every((e, i) =>
    e.line === b.excerpts[i].line && e.text === b.excerpts[i].text)
}

const meta = { channel: '平台', kind: '类型', audience: '读者' } as const
const fields = Object.keys(meta) as (keyof typeof meta)[]
const sections = [
  { key: 'text', label: '文案', Icon: FileText },
  { key: 'source', label: '写稿依据', Icon: BookOpen },
  { key: 'images', label: '配图', Icon: Images },
] as const
type Section = typeof sections[number]['key']

export default function RevisionCompare({ product, id, history, initial, reuse }: Props) {
  const current = history[0]
  const [before, setBefore] = useState(initial)
  const [section, show] = useState<Section>()
  const canReuse = before.title !== current.title || before.body !== current.body
  const changes = {
    text: canReuse || fields.some(key => before[key] !== current[key]),
    source: !sameDocument(before, current) || !sameQuotes(before, current),
    images: before.images.length !== current.images.length ||
      before.images.some((img, i) => !img.image_key || img.image_key !== current.images[i].image_key),
  }
  const active = section ?? sections.find(s => changes[s.key])?.key ?? 'text'
  const pair = [before, current]
  return <div className="revision-compare">
    <div className="compare-versions">
      <div>
        <select aria-label="选择对比版本" data-focus value={before.revision} onChange={e => {
          const value = history.find(v => v.revision === Number(e.target.value))
          if (value) { setBefore(value); show(undefined) }
        }}>
          {history.slice(1).map(v => <option key={v.revision} value={v.revision}>
            v{v.revision} · {state(v)}
          </option>)}
        </select>
        <small>{dateText(before.created_at)}</small>
      </div>
      <ArrowRight aria-hidden />
      <div>
        <strong>v{current.revision} · <span>当前版 · </span>{state(current)}</strong>
        <small>{dateText(current.created_at)}</small>
      </div>
    </div>
    <div role="group" aria-label="对比内容" className="compare-tabs">
      {sections.map(({ key, label, Icon }) => <button key={key} aria-pressed={key === active}
        onClick={() => show(key)} aria-label={label} title={changes[key] ? '有改动' : '无改动'}>
        <Icon />{label}{changes[key] && <i aria-hidden />}
      </button>)}
      <small><i />有改动</small>
    </div>
    <section key={before.revision + active} className="compare-scroll" tabIndex={0}
      aria-label={sections.find(s => s.key === active)?.label + '对比'}>
      {!changes[active] && <p className="compare-unchanged" role="status">
        {active === 'images' && !current.images.length ? '两版都没有配图' : '两版内容相同'}
      </p>}
      {active === 'text' && <TextChanges before={before} current={current} />}
      {active === 'source' && <div className="compare-pair">
        {pair.map((v, i) => <Sources key={v.revision} item={v} other={pair[1 - i]} older={i === 0} />)}
      </div>}
      {active === 'images' && <ImageChanges product={product} id={id} before={before} current={current} />}
    </section>
    <div className="compare-footer">
      <small>{canReuse ? '仅载入旧标题和正文，保留当前平台、读者、依据和配图。保存后需重新审核。' :
        '两版标题和正文相同，无需载入旧文案。'}</small>
      <button className="button" onClick={() => reuse(before)} disabled={!canReuse}>
        <RotateCcw />载入 v{before.revision} 文案编辑
      </button>
    </div>
  </div>
}

type TextPart = DiffPart & { context?: ReturnType<typeof foldContext> }
function Marked({ parts, older, compact }: { parts: TextPart[]; older: boolean; compact?: boolean }) {
  return <>{parts.map(({ kind, text, context }, i) => {
    if (compact && context) return <span key={i}>{context.first}
      <span className="compare-fold">已折叠相同内容</span>{context.last}
    </span>
    if (kind === 'same') return text
    const space = /^\s+$/.test(text) ? '空白字符' : undefined
    if (older && kind === 'remove') return <del key={i} title={space}>{text}</del>
    if (!older && kind === 'add') return <ins key={i} title={space}>{text}</ins>
    return null
  })}</>
}

function TextChanges({ before, current }: { before: Snapshot; current: Snapshot }) {
  const [compact, setCompact] = useState(false)
  const title = useMemo(() => diffText(before.title, current.title), [before, current])
  const body = useMemo(() => diffText(before.body, current.body)
    .map(part => ({ ...part, context: foldContext(part) })), [before, current])
  return <>
    {body.some(part => part.context) && <label className="compare-compact">
      <input type="checkbox" checked={compact} onChange={e => setCompact(e.target.checked)} />
      折叠相同长段
    </label>}
    <div className="compare-pair">
      {[before, current].map((v, i) => <article className="compare-sheet" key={v.revision}>
        <div className="compare-label">
          <strong>v{v.revision} · {i ? '当前版' : '历史版'}</strong>
          {i ? <span className="compare-new">＋ 新增</span> : <span className="compare-old">− 删去</span>}
        </div>
        <div className="compare-meta">{fields.map(field =>
          <span key={field} title={meta[field]} className={before[field] !== current[field] ? (i ? 'compare-new' : 'compare-old') : ''}>
            {field === 'audience' && '读者 · '}{v[field]}
          </span>)}</div>
        {(before.title || current.title) && <h3>{v.title ? <Marked parts={title} older={!i} /> : <small>无标题</small>}</h3>}
        <div className="compare-prose"><Marked parts={body} older={!i} compact={compact} /></div>
      </article>)}
    </div>
  </>
}

function Sources({ item, other, older }: { item: Snapshot; other: Snapshot; older: boolean }) {
  const changed = older ? 'compare-old' : 'compare-new'
  return <article className="compare-sheet">
    <div className="compare-label"><strong>v{item.revision} · {older ? '历史版' : '当前版'}</strong>
      <small>引用 {item.excerpts.length} 段</small>
    </div>
    <div className={'compare-file ' + (sameDocument(item, other) ? '' : changed)}>
      <strong>{item.filename} · v{item.number}</strong>
      <div>{item.source || '未填写来源'}</div>
    </div>
    {item.excerpts.map((excerpt, i) => {
      const kept = item.document_id === other.document_id &&
        other.excerpts.some(e => e.line === excerpt.line && e.text === excerpt.text)
      return <div key={i} className={'compare-quote ' + (kept ? '' : changed)}>
        <strong>行 {excerpt.line}{!kept && (older ? ' · 不再引用' : ' · 新增引用')}</strong>
        <p>{excerpt.text}</p>
      </div>
    })}
  </article>
}
