import { apiResponse } from '../../shared/api'
import type { ProviderId, ProviderInfo } from '../providers/types'
import type { Desk } from '../writing/api'

// Money is an integer count of micro-yuan, just like the generation ledger.
export type Preferences = {
  generator: ProviderId
  planning_generator?: ProviderId | null
  daily_limit: number
  monthly_limit: number
  local_art: boolean
}
export type Overview = {
  version: string
  defaults: Preferences
  effective: Preferences
  customized: boolean
  budget: Desk['budget']
  providers?: ProviderInfo[]
  model: string
  installed: boolean
  app_version: string
  schema_version: string
}
export type Backup = {
  name: string
  created_at: string
  size_bytes: number
  kind: 'manual' | 'pre-upgrade' | 'auto' | 'pre-restore'
}
export type BackupList = { items: Backup[]; total: number }
export type BackupSchedule = { enabled: boolean; hour: number; keep: number }
export type BackupStatus = {
  schedule: BackupSchedule & { last_success: string | null; last_error: string | null; next_due: string | null }
  pending: string | null
  result: { name: string; success: boolean; message: string; at: string } | null
}
export type Diagnostics = {
  app_version: string
  schema_version: string
  python_version: string
  sqlite_version: string
  database_bytes: number
  free_bytes: number
  active_jobs: number
  checked_at: string
}

async function read<T>(path: string, signal?: AbortSignal): Promise<T> {
  return (await apiResponse('/settings' + path, { signal })).json()
}

async function post<T>(path: string, body: object): Promise<T> {
  return (await apiResponse('/settings' + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })).json()
}

export const system = {
  load: (signal?: AbortSignal) => read<Overview>('', signal),
  save: (version: string, preferences: Preferences | null) => post<Overview>('', { version, preferences }),
  checkProvider: (id: ProviderId, version: string) =>
    post<{ model: string }>('/providers/' + id + '/check', { version, confirmed: true }),
  backups(offset: number, kind: Backup['kind'] | '', signal: AbortSignal) {
    if (!offset && !kind) return read<BackupList>('/backups', signal)
    const params = new URLSearchParams({ offset: String(offset) })
    if (kind) params.set('kind', kind)
    return read<BackupList>('/backups?' + params, signal)
  },
  backupStatus: (signal: AbortSignal) => read<BackupStatus>('/backups/status', signal),
  schedule: (plan: BackupSchedule) => post<BackupStatus>('/backups/schedule', { ...plan, confirmed: true }),
  restore: (name: string) => post<BackupStatus>('/backups/restore', { name, confirmed: true }),
  cancelRestore: (name: string) => post<BackupStatus>('/backups/cancel', { name, confirmed: true }),
  backup: () => post<Backup>('/backups', { confirmed: true }),
  verify: (name: string) => post<{ name: string; schema_version: string }>('/backups/verify', { name }),
  diagnose: (signal?: AbortSignal) => read<Diagnostics>('/diagnostics', signal),
}
