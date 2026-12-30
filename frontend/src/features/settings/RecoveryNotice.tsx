import { useEffect, useState } from 'react'
import { dateText } from '../../shared/api'
import { system, type BackupStatus } from './api'

const acknowledged = 'mf.recovery-seen'

export function RecoveryNotice() {
  const [data, setData] = useState<BackupStatus>()
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    system.backupStatus(signal).then(status => {
      if (!signal.aborted) setData(status)
    }).catch(() => { /* The backup page provides a retry with full error details. */ })
    return () => controller.abort()
  }, [])

  if (!data) return null
  const { pending, result, schedule } = data
  const outcome = result && result.at !== localStorage.getItem(acknowledged) ? result : null
  const text = pending ? '工作区已暂停写入。安全退出并重启后恢复，也可前往数据备份取消。' :
    outcome ? dateText(outcome.at) + '　' + outcome.message : schedule.last_error
  if (!text) return null

  return <div className="recovery-notice" role="status">
    <span>{text}</span>
    <a className="button small" href="#settings/backups">查看数据备份</a>
    {!pending && outcome && <button className="button small" onClick={() => {
      localStorage.setItem(acknowledged, outcome.at)
      setData({ ...data, result: null })
    }}>知道了</button>}
  </div>
}
