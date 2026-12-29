import { useCallback, useState } from 'react'
import { BookOpen, Columns2, FileText, Info } from 'lucide-react'
import { dateText } from '../../shared/api'
import { AsyncView } from '../../shared/AsyncView'
import { modelLabel } from '../providers/labels'
import { writing, type Draft, type DraftInfo } from '../writing/api'
import type { Slot } from './api'
import '../../styles/prompt-comparison.css'

type Props = { product: number; slots: Slot[] }
type Tracked = DraftInfo & { prompt_versions: NonNullable<DraftInfo['prompt_versions']> }
type Original = Draft & Tracked
type Pair<T> = [T, T]

function tracked(draft: DraftInfo): draft is Tracked {
  return draft.model !== 'mock' && !!draft.prompt_versions
}

function sameVersion(a: Tracked, b: Tracked) {
  return a.prompt_versions.writing === b.prompt_versions.writing &&
    a.channel === b.channel && a.prompt_versions.platform === b.prompt_versions.platform
}

// Prefer different prompt versions under the same brief. Scan draft summaries only,
// then fetch the original bodies for just the two selected IDs.
function initialPair(drafts: Tracked[]): Pair<Tracked> {
  const byTopic = new Map<string, Tracked>()
  const byChannel = new Map<string, Tracked>()
  let channelPair: Pair<Tracked> | undefined
  let topicPair: Pair<Tracked> | undefined
  for (const item of drafts) {
    const topic = item.topic.trim()
    const key = JSON.stringify([topic, item.channel])
    const previous = byChannel.get(key)
    if (previous) {
      if (!sameVersion(previous, item)) return [previous, item]
      channelPair ??= [previous, item]
    } else byChannel.set(key, item)
    const other = byTopic.get(topic)
    if (other) topicPair ??= [other, item]
    else byTopic.set(topic, item)
  }
  return channelPair ?? topicPair ?? [drafts[0], drafts[1]]
}

export default function OutputComparison({ product, slots }: Props) {
  const load = useCallback(async (signal: AbortSignal) =>
    (await writing.desk(product, signal)).drafts.filter(tracked), [product])
  return <AsyncView key={product} load={load}>{drafts => drafts.length < 2
    ? <section className="panel empty comparison-empty">
      <Columns2 /><h2>还需要 {2 - drafts.length} 份可对比的初稿</h2>
      <p>在「AI 写稿」中，用相同主题、平台和资料选段，分别保存两种提示词版本生成的初稿。</p>
      <small>仅纳入有版本记录的 AI 初稿。本地模板和未记录版本的旧稿不参与对比。</small>
    </section>
    : <Comparison product={product} slots={slots} drafts={drafts} />}
  </AsyncView>
}

function version(number: number) {
  return number ? 'v' + number : '内置'
}

function Comparison({ product, slots, drafts }: Props & { drafts: Tracked[] }) {
  const [[a, b], select] = useState(() => initialPair(drafts))
  const [showText, toggleText] = useState(false)
  const [showSource, toggleSource] = useState(false)
  const load = useCallback(async (signal: AbortSignal): Promise<Pair<Original>> => {
    const [first, second] = await Promise.all([
      writing.detail(product, a.id, signal), writing.detail(product, b.id, signal),
    ])
    if (!tracked(first) || !tracked(second) || first.id !== a.id || second.id !== b.id) {
      throw new Error('初稿记录已变化，请刷新后重新选择。')
    }
    return [first, second]
  }, [product, a, b])

  return <div className="output-comparison">
    <section className="panel comparison-tools" aria-label="选择对比稿件">
      <div className="comparison-toolbar">
        <p>可选 {drafts.length} 份原始初稿，未包含后续编辑。</p>
        <button className="button small" aria-pressed={showText} onClick={() => toggleText(!showText)}>
          <FileText />提示词正文
        </button>
        <button className="button small" aria-pressed={showSource} onClick={() => toggleSource(!showSource)}>
          <BookOpen />资料选段
        </button>
      </div>
      <div className="comparison-columns">{[a, b].map((item, i) => {
        const label = i === 0 ? '初稿 A' : '初稿 B'
        return <label key={label}>{label}
          <select value={item.id} aria-label={label} onChange={e => {
            const next = drafts.find(d => d.id === Number(e.target.value))!
            select(i === 0 ? [next, b] : [a, next])
          }}>
            {drafts.map(d => <option key={d.id} value={d.id} disabled={d.id === (i === 0 ? b : a).id}>
              #{d.id} · {d.channel} · {d.kind} · 写作 {version(d.prompt_versions.writing)} ·
              平台 {version(d.prompt_versions.platform)} · {d.topic}
            </option>)}
          </select>
        </label>
      })}</div>
    </section>
    <AsyncView key={a.id + '-' + b.id} load={load}>{([first, second]) => <>
      <p role="status" className="comparison-notice"><Info />{context(first, second)}</p>
      <div className="comparison-columns">{[first, second].map((draft, index) =>
        <Output key={draft.id} draft={draft} slots={slots} label={index ? '初稿 B' : '初稿 A'}
          showText={showText} showSource={showSource} />)}
      </div>
    </>}</AsyncView>
  </div>
}

function context(a: Original, b: Original) {
  const changes: string[] = []
  if (a.topic !== b.topic) changes.push('主题')
  if (a.channel !== b.channel) changes.push('平台')
  if (a.kind !== b.kind) changes.push('稿型')
  if (a.audience !== b.audience) changes.push('受众')
  if (a.model !== b.model) changes.push('模型')
  if (a.prompt_versions.project !== b.prompt_versions.project) changes.push('项目偏好')
  if (a.filename !== b.filename || a.number !== b.number || a.source !== b.source) changes.push('资料版本或来源')
  if (a.excerpts.length !== b.excerpts.length || a.excerpts.some((part, i) =>
    part.line !== b.excerpts[i].line || part.text !== b.excerpts[i].text)) changes.push('资料选段')
  if (changes.length) return '两稿的' + changes.join('、') + '不同，不能把文字差异只归因于提示词。'
  return (sameVersion(a, b) ? '两稿使用相同版本的提示词。' : '两稿使用不同版本的提示词。') +
    '即使写作条件相同，模型输出也可能有差异。'
}

function Output({ draft, slots, label, showText, showSource }: {
  draft: Original; slots: Slot[]; label: string; showText: boolean; showSource: boolean
}) {
  return <section className="panel comparison-output" aria-label={label + ' 原文'}>
    <div>
      <div className="comparison-meta"><span className="pill">{label} · #{draft.id}</span>
        <time dateTime={draft.created_at}>{dateText(draft.created_at)}</time>
      </div>
      <h3>{draft.topic}</h3>
      <p>{draft.channel} · {draft.kind} · 写给{draft.audience}</p>
      <p>{modelLabel(draft.model)}</p>
      {draft.prompt_versions.project && <p>项目偏好 · v{draft.prompt_versions.project}</p>}
    </div>
    <div className="comparison-prompts">
      {(['writing', 'platform'] as const).map(scope => {
        const number = draft.prompt_versions[scope]
        const channel = scope === 'platform' ? draft.channel : null
        const slot = slots.find(s => s.scope === scope && s.channel === channel)
        const saved = slot?.versions.find(v => v.number === number)
        return <div key={scope}>
          <strong>{scope === 'writing' ? '写作' : '平台'} · {version(number)}</strong>
          {number > 0 && <span>{saved?.name ?? '未找到历史版本'}</span>}
          {showText && <p>{number === 0 ? '内置规则，无自定义补充。' :
            saved?.content ?? '当前列表缺少该版本，请刷新后核对。'}</p>}
        </div>
      })}
    </div>
    {showSource && <div className="comparison-excerpts">
      <strong>{draft.filename} · v{draft.number}</strong>
      {draft.source && <p>{draft.source}</p>}
      {draft.excerpts.map((part, i) => <p key={i}>第 {part.line} 行 · {part.text}</p>)}
    </div>}
    <div className="comparison-body">{draft.body}</div>
  </section>
}
