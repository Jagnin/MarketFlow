import { useState, type ReactNode } from 'react'
import { Dialog } from '../../shared/Dialog'
import { campaigns, states, type Campaign, type Desk, type PlanItem, type Expense, type State } from './api'

export type FormProps = {
  product: number
  data: Desk
  busy: boolean
  error: string
  close: () => void
  submit: (send: () => Promise<Desk>, notice: string) => void
}
export type Action = 'create' | 'edit' | 'state' | 'archive' | 'plan' | 'expense'
  | { unlink: PlanItem } | { void: Expense }

export function Actions({ close, busy, error, children, disabled }: Pick<FormProps, 'close' | 'busy' | 'error'> & {
  children: ReactNode; disabled?: boolean
}) {
  return <>
    {error && <p className="error" role="alert">{error}</p>}
    <div className="form-actions">
      <button type="button" className="button" onClick={close} disabled={busy}>取消</button>
      <button className="button primary" disabled={disabled || busy}>{busy ? '保存中…' : children}</button>
    </div>
  </>
}

export const money = (fen: number) => '¥' + (fen / 100).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
export const amountPattern = '[0-9]{1,7}(?:[.][0-9]{1,2})?'

// Split the typed decimal first so user-entered amounts never need floating-point rounding.
export function inFen(yuan: string) {
  const [whole, cents = ''] = yuan.split('.')
  return Number(whole) * 100 + Number(cents.padEnd(2, '0'))
}

export function ExpenseForm({ campaign, ...props }: FormProps & { campaign: Campaign }) {
  const { product, data, busy, close, submit } = props
  const [amount, setAmount] = useState('')
  const [note, setNote] = useState('')
  const latest = data.now.slice(0, 10) < campaign.end_on ? data.now.slice(0, 10) : campaign.end_on
  const [day, setDay] = useState(latest)
  const excess = campaign.spent_fen + inFen(amount) - campaign.budget_fen
  return <Dialog title="登记费用" close={close} busy={busy}>
    <form className="campaign-form" onSubmit={e => {
      e.preventDefault()
      const expense = { amount_fen: inFen(amount), spent_on: day, note: note.trim() }
      submit(() => campaigns.expense(product, campaign, expense), '已登记费用')
    }}>
      <p className="form-hint">仅在本机记账，不会产生扣款。费用日期应在活动周期内，且不晚于今天。</p>
      <label>金额（元）<input data-focus value={amount} required inputMode="decimal" pattern={amountPattern}
        title="最多 7 位整数和 2 位小数" placeholder="0.00" onChange={e => setAmount(e.target.value)} /></label>
      {excess > 0 && <p role="status" className="cp-warning">登记后将超出预算 {money(excess)}</p>}
      <label>费用日期<input type="date" value={day} min={campaign.start_on} max={latest}
        onChange={e => setDay(e.target.value)} required /></label>
      <label>用途<input value={note} required maxLength={100} placeholder="如印刷、场地租赁"
        onChange={e => setNote(e.target.value)} /></label>
      <Actions {...props} disabled={!note.trim() || !(inFen(amount) > 0)}>确认登记</Actions>
    </form>
  </Dialog>
}

type Confirm = { title: string; text: string; send: () => Promise<Desk>; notice: string }
export function ConfirmForm({ campaign, action, ...props }: FormProps & {
  campaign: Campaign; action: Extract<Action, 'state' | 'archive' | object>
}) {
  const { product, busy, close, submit } = props
  const [state, choose] = useState<State>(campaign.state)
  function describe(): Confirm {
    if (action === 'state') return {
      title: '调整活动状态', text: '状态由你手动管理。标记完成后，若要继续编辑，请先切回其他状态。',
      send: () => campaigns.state(product, campaign, state), notice: '活动状态已更新',
    }
    if (action === 'archive') return {
      title: campaign.archived ? '恢复活动' : '归档活动',
      text: campaign.archived ? '将活动移回活动列表，保留原状态。' : '归档后活动只读。已有日历排期仍然保留，可随时恢复活动。',
      send: () => campaigns.archive(product, campaign), notice: campaign.archived ? '已恢复活动' : '已归档活动',
    }
    if ('unlink' in action) return {
      title: '解除关联', text: '将「' + action.unlink.topic + '」移出活动。保留日历排期、稿件和发布记录。',
      send: () => campaigns.unlink(product, campaign, action.unlink), notice: '已解除关联',
    }
    return {
      title: '撤销费用', text: '撤销「' + action.void.note + '」' + money(action.void.amount_fen) + '？将保留历史记录，金额不再计入支出。',
      send: () => campaigns.void(product, campaign, action.void), notice: '已撤销费用',
    }
  }
  const { title, text, send, notice } = describe()
  return <Dialog title={title} close={close} busy={busy}>
    <form className="campaign-form" onSubmit={e => { e.preventDefault(); submit(send, notice) }}>
      <strong>{campaign.name}</strong>
      {action === 'state' && <label>活动状态<select data-focus value={state} onChange={e => choose(e.target.value as State)}>
        {Object.entries(states).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
      </select></label>}
      <p className="form-hint">{text}</p>
      <Actions {...props} disabled={action === 'state' && state === campaign.state}>
        {action === 'state' ? '保存状态' : '确认' + title}
      </Actions>
    </form>
  </Dialog>
}
