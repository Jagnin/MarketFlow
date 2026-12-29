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
  kind: 'manual' | 'pre-upgrade'
}
export type BackupList = { items: Backup[]; total: number }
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
  backups: (signal?: AbortSignal) => read<BackupList>('/backups', signal),
  backup: () => post<Backup>('/backups', { confirmed: true }),
  verify: (name: string) => post<{ name: string; schema_version: string }>('/backups/verify', { name }),
  diagnose: (signal?: AbortSignal) => read<Diagnostics>('/diagnostics', signal),
}
