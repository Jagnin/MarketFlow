import { useState, type SubmitEvent } from 'react'
import { Info } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { accountsApi, platforms, type Account, type Entry, type Overview, type Platform } from './api'

type Props = {
  product: number
  close: () => void
  done: (data: Overview, message: string) => void
}

function useSave({ done }: Props) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(save: () => Promise<Overview>, message: string) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      done(await save(), message)
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return { busy, submit, error, clear: () => setError('') }
}

export function AccountForm(props: Props & { account?: Account; initial?: Platform; fixedChannel?: boolean }) {
  const { account, product, close } = props
  const [channel, setChannel] = useState(account?.channel ?? props.initial ?? platforms[0])
  const [name, setName] = useState(account?.name ?? '')
  const [archived, setArchived] = useState(account?.archived ?? false)
  const { error, busy, submit, clear } = useSave(props)
  const statusChanged = account && archived !== account.archived
  const unchanged = !statusChanged && name.trim() === account?.name

  function save(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!name.trim() || unchanged) return
    if (!account) {
      submit(() => accountsApi.create(product, channel, name.trim()), '已添加账号，可以录入每日数据。')
    } else {
      const message = statusChanged ? (archived ? '账号已归档，历史记录已保留。' : '账号已恢复。') : '已更新账号名称。'
      submit(() => accountsApi.edit(product, account.id, name.trim(), archived), message)
    }
  }

  return <Dialog title={account ? '账号设置' : '添加账号'} close={close} busy={busy}>
    <form className="account-form" onSubmit={save} onChange={clear}>
      <label>所属平台
        <select value={channel} disabled={busy || !!account || props.fixedChannel} onChange={e => setChannel(e.target.value as Platform)}>
          {platforms.map(p => <option key={p}>{p}</option>)}
        </select>
      </label>
      <label>账号名称
        <input data-focus maxLength={60} placeholder="例如，松页课堂" autoComplete="off" required
          disabled={busy} value={name} onChange={e => setName(e.target.value)} />
      </label>
      {account && <label>账号状态
        <select value={archived ? 'archived' : 'active'} disabled={busy}
          onChange={e => setArchived(e.target.value === 'archived')}>
          <option value="active">使用中</option>
          <option value="archived">已归档</option>
        </select>
      </label>}
      <p className="form-hint"><Info />{account
        ? '归档后停止录入，保留历史记录。可从「已归档」中恢复。'
        : '只需填写虚构名称，无需登录。请勿输入密码、密钥或其他凭据。'}</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="form-actions">
        <button className="button" type="button" disabled={busy} onClick={close}>取消</button>
        <button className="button primary" disabled={busy || !name.trim() || unchanged}>
          {busy ? '保存中…' : !account ? '确认添加' : !statusChanged ? '保存修改' : archived ? '确认归档' : '恢复账号'}
        </button>
      </div>
    </form>
  </Dialog>
}

const labels = { followers: '粉丝总数', views: '浏览量', likes: '点赞', comments: '评论', shares: '分享' }
type Metric = keyof typeof labels
const fields = Object.keys(labels) as Metric[]
type Changes = Partial<Record<Metric, string>>

export function EntryForm(props: Props & { account: Account; today: string; initialDay: string }) {
  const { account, product, today, initialDay, close } = props
  const [day, setDay] = useState(initialDay)
  const [edits, setEdits] = useState<Record<string, Changes>>({})
  const { error, busy, submit, clear } = useSave(props)
  const previous = account.entries.find(e => e.day === day) ?? null
  const value = (key: Metric) => edits[day]?.[key] ?? String(previous?.[key] ?? '')
  const valid = !!day && day <= today &&
    fields.every(key => /^\d+$/.test(value(key)) && Number.isSafeInteger(Number(value(key))))
  const unchanged = !!previous && fields.every(key => previous[key] === Number(value(key)))

  function save(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!valid || unchanged) return
    const entry: Entry = {
      day, followers: Number(value('followers')), views: Number(value('views')),
      likes: Number(value('likes')), comments: Number(value('comments')), shares: Number(value('shares')),
    }
    submit(() => accountsApi.record(product, account.id, entry, previous),
      (previous ? '已更正 ' : '已保存 ') + day + ' 的数据。')
  }

  return <Dialog title="录入每日数据" busy={busy} close={close}>
    <form className="account-form" onSubmit={save} onChange={clear}>
      <p className="destination"><span className="channel-label" data-name={account.channel}>{account.channel}</span>{account.name}</p>
      <div className="account-fields">
        <label>记录日期
          <input type="date" required max={today} value={day} disabled={busy} onChange={e => setDay(e.target.value)} />
        </label>
        {fields.map(key => <label key={key}>{labels[key]}
          <input type="text" inputMode="numeric" pattern="[0-9]+" required autoComplete="off"
            placeholder={key === 'followers' ? '截至当日' : '当日次数'} value={value(key)} disabled={busy || !day}
            onChange={e => setEdits({ ...edits, [day]: { ...edits[day], [key]: e.target.value } })} />
        </label>)}
      </div>
      <p className="form-hint"><Info />按北京时间填写虚构示例。粉丝填当日总数，其余填当天次数。确认为零请填 0，未知时请暂缓录入。</p>
      {previous && <p className="source-change">当天已有记录。保存更正会替换这一天的数据。</p>}
      {fields.some(key => value(key) && (!/^\d+$/.test(value(key)) || !Number.isSafeInteger(Number(value(key))))) &&
        <p className="error" role="alert">请输入 0 到 9007199254740991 之间的整数。</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="form-actions">
        <button className="button" type="button" onClick={close} disabled={busy}>取消</button>
        <button className="button primary" disabled={busy || !valid || unchanged}>
          {busy ? '保存中…' : previous ? '保存更正' : '保存记录'}
        </button>
      </div>
    </form>
  </Dialog>
}
