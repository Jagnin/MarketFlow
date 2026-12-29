import { useEffect, useState } from 'react'
import { Bookmark, Check, Eye, Heart, MessageCircle } from 'lucide-react'
import type { Counts, Post } from './api'

const labels = [
  ['views', '浏览', Eye], ['likes', '点赞', Heart], ['saves', '收藏', Bookmark], ['comments', '评论', MessageCircle],
] as const

type Props = {
  post: Post
  busy: boolean
  setDirty: (value: boolean) => void
  save: (data: Counts) => void
  read: () => void
  undo?: () => void
}

const fields = (post: Post) => labels.map(([key]) => post.metrics?.[key]?.toString() ?? '')

export function PostMetrics({ post, busy, setDirty, save, read, undo }: Props) {
  const [values, set] = useState(() => fields(post))
  const [editing, edit] = useState(!post.metrics)
  const [error, warn] = useState('')
  const dirty = editing && fields(post).some((v, i) => v !== values[i])
  useEffect(() => {
    setDirty(dirty)
    return () => setDirty(false)
  }, [dirty, setDirty])

  function submit() {
    if (!values.some(Boolean)) return warn('至少填一项数据，实际为零请填 0。')
    const metrics: Counts = { views: null, likes: null, saves: null, comments: null }
    for (const [i, [name, label]] of labels.entries()) {
      const raw = values[i]
      if (!raw) continue
      if (!/^[0-9]+$/.test(raw) || !Number.isSafeInteger(Number(raw))) {
        return warn(label + '需要填写非负整数，最大为 9007199254740991。')
      }
      metrics[name] = Number(raw)
    }
    warn('')
    save(metrics)
  }

  return <>
    <div className="pub-line"><h3>{editing ? '回填单篇数据' : '单篇表现'}</h3><small>手动录入 · 累计值</small></div>
    <div className="pub-numbers">
      {labels.map(([name, label, Icon], i) => <label key={name}>
        <span><Icon />{label}</span>
        {editing ? <input inputMode="numeric" autoComplete="off" placeholder="—" value={values[i]} disabled={busy}
          onChange={e => { set(values.map((v, j) => j === i ? e.target.value : v)); warn('') }} /> :
          <strong>{post.metrics?.[name]?.toLocaleString('zh-CN') ?? '—'}</strong>}
      </label>)}
    </div>
    <small>{editing && '未知可留空，实际为零请填 0。'}单篇数据不会计入账号中心的每日统计。</small>
    {error && <p role="alert" className="error">{error}</p>}
    <div className="pub-actions">
      {undo && <button className="setup-link" onClick={undo} disabled={busy}>{post.note_url ? '撤销登记' : '撤销模拟'}</button>}
      <button className="button small" onClick={read} disabled={busy}>查看内容</button>
      {editing ? <>
        {post.metrics && <button className="button small" disabled={busy} onClick={() => {
          edit(false); set(fields(post)); warn('')
        }}>取消</button>}
        <button className="button small primary" onClick={submit} disabled={busy || (!!post.metrics && !dirty)}>
          <Check />保存数据</button>
      </> : <button className="button small primary" disabled={busy} onClick={() => edit(true)}>修改数据</button>}
    </div>
  </>
}
