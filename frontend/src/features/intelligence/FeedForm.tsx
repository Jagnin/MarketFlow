import { useState } from 'react'
import { Dialog } from '../../shared/Dialog'
import { categories } from './api'
import { intervals, type Feed, type Subscription } from './feedsApi'

export const cadence = (hours: number) => hours ? '每 ' + hours + ' 小时' : '仅手动'

type Props = {
  feed?: Feed
  busy: boolean
  error: string
  save: (input: Subscription) => void
  close: () => void
}

export function FeedForm({ feed, busy, error, save, close }: Props) {
  const [initial] = useState<Subscription>({
    name: feed?.name ?? '', url: feed?.url ?? '', category: feed?.category ?? '行业动态',
    interval_hours: feed?.interval_hours ?? 0,
  })
  const [sub, edit] = useState(initial)
  const [consent, confirm] = useState(false)
  const automatic = sub.interval_hours > 0
  const authorize = !feed || automatic && sub.interval_hours !== initial.interval_hours
  const dirty = (Object.keys(initial) as (keyof Subscription)[]).some(k => initial[k] !== sub[k])
  const valid = dirty && sub.name.trim() && sub.url.trim() && (!authorize || consent)

  function dismiss() {
    if (!busy && (!dirty || window.confirm('订阅尚未保存，确定放弃修改？'))) close()
  }

  return <Dialog title={feed ? '编辑订阅' : '添加订阅'} close={dismiss} busy={busy}>
    <form className="intel-form" onSubmit={e => {
      e.preventDefault()
      if (!busy && valid) save({ ...sub, name: sub.name.trim(), url: sub.url.trim() })
    }}>
      <label>订阅名称
        <input data-focus required maxLength={40} placeholder="例如，产品更新周报" value={sub.name}
          disabled={busy} onChange={e => edit({ ...sub, name: e.target.value })} />
      </label>
      {feed ? <div><strong>订阅地址</strong><p className="muted">{feed.url}</p></div> :
        <label>订阅地址
          <input type="url" required maxLength={500} placeholder="https://example.org/feed.xml"
            autoComplete="off" spellCheck={false} value={sub.url} disabled={busy}
            onChange={e => { confirm(false); edit({ ...sub, url: e.target.value }) }} />
        </label>}
      <div className="intel-pair">
        <label>默认分类
          <select disabled={busy} value={sub.category}
            onChange={e => edit({ ...sub, category: e.target.value as Subscription['category'] })}>
            {categories.map(c => <option key={c}>{c}</option>)}
          </select>
        </label>
        <label>采集频率
          <select disabled={busy} value={sub.interval_hours} onChange={e => {
            confirm(false)
            edit({ ...sub, interval_hours: Number(e.target.value) as Subscription['interval_hours'] })
          }}>
            {intervals.map(n => <option key={n} value={n}>{cadence(n)}</option>)}
          </select>
        </label>
      </div>
      <p className="muted">{feed ? '修改默认分类只影响新采集的条目。' : '保存时不会联网。'}
        {feed?.paused ? '订阅已暂停，恢复后才可采集。' : automatic
          ? '仅在 MarketFlow 运行时按计划采集，也可以手动采集。' : '点击「立即采集」才会请求订阅源。'}
      </p>
      {authorize && <label className="feed-consent">
        <input required type="checkbox" disabled={busy} checked={consent} onChange={e => confirm(e.target.checked)} />
        我确认这是允许订阅的公开 HTTPS 地址，不含账号、密码或密钥，授权本机按所选频率访问该 RSS 或 Atom 源。
      </label>}
      {error && <p role="alert" className="error">{error}</p>}
      <div className="form-actions">
        <button type="button" className="button" disabled={busy} onClick={dismiss}>取消</button>
        <button className="button primary" disabled={busy || !valid}>{busy ? '正在保存…' : '保存订阅'}</button>
      </div>
    </form>
  </Dialog>
}
