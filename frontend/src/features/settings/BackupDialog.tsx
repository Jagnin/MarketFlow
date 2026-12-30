import { useState } from 'react'
import { LoaderCircle } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { dateText } from '../../shared/api'
import type { Backup, BackupSchedule } from './api'

export type BackupAction =
  | { type: 'backup' }
  | { type: 'schedule'; plan: BackupSchedule }
  | { type: 'restore'; item: Backup }
  | { type: 'cancel'; name: string }

const labels = {
  backup: ['创建本机备份', '确认创建'],
  schedule: ['自动备份设置', '保存计划'],
  restore: ['恢复工作区', '确认安排恢复'],
  cancel: ['取消待恢复任务', '确认取消恢复'],
}

export function BackupDialog({ action, busy, close, submit }: {
  action: BackupAction
  busy: boolean
  close: () => void
  submit: (action: BackupAction) => void
}) {
  const [checked, check] = useState(false)
  const [title, button] = labels[action.type]
  return <Dialog title={title} busy={busy} close={close}>
    {action.type === 'schedule' ? <ScheduleForm initial={action.plan} busy={busy} close={close}
      save={plan => submit({ type: 'schedule', plan })} /> :
      <div className="settings-confirm">
        {action.type === 'backup' && <>
          <p>确认将当前工作区的全部项目资料、稿件、配图、任务、账号记录和设置保存到新的数据库快照？</p>
          <p className="muted">备份不含 .env、模型文件和未保存的预览。文件仅保存在本机，请勿上传至公开仓库。</p>
        </>}
        {action.type === 'restore' && <>
          <div className="backup-chosen">
            <strong>{dateText(action.item.created_at)}</strong>
            <code>{action.item.name}</code>
          </div>
          <p>请先保存修改并等待后台任务结束。确认后将暂停写入，直到取消恢复或重启 MarketFlow。重启时程序会再次校验备份，保存恢复前的工作区，再恢复所有项目。</p>
          <p className="settings-warn">备份之后的更改将从当前工作区移除。用量记录也会回退，实际费用不会退还。请核对账单和预算后再调用模型。</p>
          <label className="backup-ack">
            <input type="checkbox" checked={checked} onChange={e => check(e.target.checked)} disabled={busy} />
            我已核对备份，确认要恢复整个工作区
          </label>
        </>}
        {action.type === 'cancel' && <>
          <p>取消后，下次启动将继续使用当前工作区，备份文件仍会保留。</p>
          <code className="backup-chosen">{action.name}</code>
        </>}
        <div className="form-actions">
          <button className="button" data-focus disabled={busy} onClick={close}>{action.type === 'cancel' ? '返回' : '取消'}</button>
          <button className="button primary" disabled={busy || (action.type === 'restore' && !checked)}
            onClick={() => submit(action)}>
            {busy && <LoaderCircle className="spin" />}{button}
          </button>
        </div>
      </div>}
  </Dialog>
}

function ScheduleForm({ initial, busy, close, save }: {
  initial: BackupSchedule; busy: boolean; close: () => void; save: (value: BackupSchedule) => void
}) {
  const [enabled, enable] = useState(initial.enabled)
  const [hour, setHour] = useState(initial.hour)
  const [keep, setKeep] = useState(initial.keep)
  const changed = enabled !== initial.enabled || hour !== initial.hour || keep !== initial.keep
  return <form className="backup-form" onSubmit={e => {
    e.preventDefault()
    if (!busy && changed) save({ enabled, hour, keep })
  }}>
    <div className="settings-row">
      <strong>每日自动备份</strong>
      <button type="button" className="settings-switch" role="switch" aria-checked={enabled}
        data-focus aria-label="每日自动备份" disabled={busy} onClick={() => enable(!enabled)} />
    </div>
    <div className="settings-limits">
      <label>时间（北京时间）
        <select disabled={busy || !enabled} value={hour} onChange={e => setHour(Number(e.target.value))}>
          {Array.from({ length: 24 }, (_, i) => <option key={i} value={i}>{String(i).padStart(2, '0')}:00</option>)}
        </select>
      </label>
      <label>保留自动备份
        <select disabled={busy || !enabled} value={keep} onChange={e => setKeep(Number(e.target.value))}>
          {Array.from({ length: 30 }, (_, i) => <option key={i} value={i + 1}>{i + 1} 份</option>)}
        </select>
      </label>
    </div>
    <p className="muted">程序运行时执行，错过计划会在下次启动后补备一次。备份含未加密的私人资料，仅保存在本机。</p>
    <p className="muted">新自动备份通过校验后，清理超出保留数量的旧自动备份。手动、升级前和恢复前的备份都会保留。</p>
    <div className="form-actions">
      <button type="button" className="button" onClick={close} disabled={busy}>取消</button>
      <button type="submit" className="button primary" disabled={busy || !changed}>
        {busy && <LoaderCircle className="spin" />}{labels.schedule[1]}
      </button>
    </div>
  </form>
}
