import { useState } from 'react'
import { Check, ChevronRight, Eye, History, LockKeyhole, Save, WandSparkles } from 'lucide-react'
import { dateText } from '../../shared/api'
import { prompts, type Slot } from './api'
import { Example, VersionDialog } from './PromptDialogs'

const recipes = {
  writing: {
    title: '写作风格', name: '问题开场',
    content: '用读者日常会遇到的问题开篇，接着用短句说明做法。\n每段只讲一个要点，结尾单独提醒适用条件。',
  },
  platform: {
    title: '平台偏好', name: '轻量分段',
    content: '第一行点明使用场景。分段写清步骤，每段不超过三句。\n少用感叹号，避免堆叠标签和表情。',
  },
  planning: {
    title: '图文策划', name: '桌面纪实',
    content: '用自然光下的学习桌面串联各页。封面用中景交代环境，后续用不同角度的近景聚焦每一步。\n主体周围留出充足的排版空间。',
  },
}

type Props = {
  product: number
  slot: Slot
  channels: string[]
  choose: (channel: string) => void
  busy: boolean
  setBusy: (value: boolean) => void
  setDirty: (value: boolean) => void
  update: (slot: Slot) => void
  reload: (slots: Slot[]) => void
}

type Fields = { name: string; content: string }

function fields(slot: Slot) {
  const active = slot.versions.find(v => v.number === slot.active)
  return { name: active?.name ?? '', content: active?.content ?? '' }
}

export function Editor({ product, slot, channels, choose, busy, setBusy, setDirty, update, reload }: Props) {
  const [draft, setDraft] = useState(() => fields(slot))
  const [dialog, setDialog] = useState<number | 'example'>()
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [conflict, setConflict] = useState(false)
  const { name, content } = draft
  const { scope, channel, active, versions } = slot
  const recipe = recipes[scope]
  const baseline = fields(slot)
  const dirty = name !== baseline.name || content !== baseline.content
  const valid = name.trim() && content.trim() && (name.trim() !== baseline.name || content.trim() !== baseline.content)

  function edit(next: Fields) {
    setDraft(next)
    setDirty(next.name !== baseline.name || next.content !== baseline.content)
    setNotice('')
    if (!conflict) setError('')
  }

  async function apply(number?: number) {
    if (busy || conflict) return
    if (number !== undefined && dirty && !window.confirm('启用此版本将放弃编辑器中尚未保存的修改。继续？')) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const next = await prompts.update(product, slot, number === undefined ? draft : { number })
      update(next)
      setDraft(fields(next))
      setDirty(false)
      setNotice(number === undefined ? '已保存并启用 v' + next.active :
        next.active ? '已切换到 v' + next.active : '已恢复内置规则')
    } catch (err) {
      setError((err as Error).message)
      setConflict((err as { status?: number }).status === 409)
    } finally {
      setDialog(undefined)
      setBusy(false)
    }
  }

  async function sync() {
    setBusy(true)
    try {
      const list = await prompts.list(product)
      const current = fields(list.find(s => s.scope === scope && s.channel === channel)!)
      reload(list)
      if (!dirty) setDraft(current)
      setDirty(dirty && (name !== current.name || content !== current.content))
      setConflict(false)
      setError('')
      setNotice(dirty ? '已读取最新版本，保留了你的编辑。请核对后再保存。' : '已读取最新版本')
    } catch (err) {
      setError((err as Error).message)
    } finally { setBusy(false) }
  }

  return <div className="prompt-grid">
    <section className="panel prompt-editor">
      <div className="prompt-bar">
        <h2>{recipe.title}</h2>
        {channel && <select aria-label="适用平台" value={channel} disabled={busy} onChange={e => choose(e.target.value)}>
          {channels.map(c => <option key={c}>{c}</option>)}
        </select>}
        <span className="pill">{active ? '生效中 · v' + active : '内置规则'}</span>
      </div>
      <div className="prompt-fields">
        <label>版本名称
          <input value={name} maxLength={40} disabled={busy} placeholder={'例如「' + recipe.name + '」'}
            onChange={e => edit({ name: e.target.value, content })} />
        </label>
        <div>
          <div className="prompt-caption">
            <label htmlFor="prompt-body">补充提示词</label>
            <button disabled={busy} onClick={() => {
              if (!content || window.confirm('用示例替换当前编辑内容？已保存的版本不会改变。')) {
                edit({ name: recipe.name, content: recipe.content })
              }
            }}><WandSparkles />填入示例</button>
          </div>
          <div className="prompt-text">
            <textarea id="prompt-body" rows={6} value={content} maxLength={600} disabled={busy}
              onChange={e => edit({ name, content: e.target.value })} placeholder={recipe.content} />
            <small>{content.length} / 600</small>
          </div>
        </div>
        <div className="prompt-guidance">
          <LockKeyhole />
          <p>事实依据、输出格式与人工审核规则始终保留。仅在你确认调用模型后才会发送补充提示词，请勿填写密钥或隐私信息。本地模板不使用提示词。</p>
        </div>
        {error && <div role="alert" className="error">{error}
          {conflict && <button className="button small" disabled={busy} onClick={sync}>读取最新版本</button>}
        </div>}
        <div className="prompt-actions">
          {notice && <small role="status"><Check />{notice}</small>}
          <button className="button" onClick={() => setDialog('example')} disabled={busy}><Eye />离线预览</button>
          <button className="button primary" onClick={() => apply()} disabled={!valid || busy || conflict}>
            <Save />{busy ? '处理中…' : '保存并启用'}
          </button>
        </div>
      </div>
    </section>
    <section className="panel prompt-history" aria-label="提示词版本历史">
      <div className="prompt-bar"><History /><h2>版本历史</h2><small>{versions.length} 个自定义版本</small></div>
      <div className="prompt-records">
        {[...versions, { number: 0, name: '内置规则', created_at: '' }].map(v => (
          <button key={v.number} onClick={() => setDialog(v.number)} disabled={busy || conflict}
            aria-label={'查看' + (v.number ? ' v' + v.number + ' ' : '') + v.name}>
            <div>
              <span>{v.number ? 'v' + v.number : '默认'}{v.number === active && <small>生效中</small>}</span>
              <strong>{v.name}</strong>
              <small>{v.number ? dateText(v.created_at) : '不附加自定义内容'}</small>
            </div><ChevronRight />
          </button>
        ))}
      </div>
      <p>{versions.length ? '选择一条记录，对比内容或重新启用。' : '保存后，每次修改都会留下独立版本。随时可以恢复内置规则。'}</p>
    </section>
    {dialog === 'example' && <Example {...{ product, scope, channel, content, channels }} close={() => setDialog(undefined)} />}
    {typeof dialog === 'number' && <VersionDialog {...{ slot, busy }} number={dialog}
      close={() => setDialog(undefined)} activate={apply} />}
  </div>
}
