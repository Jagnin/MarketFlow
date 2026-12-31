import { request } from '../../shared/api'
import type { Account, Platform } from '../accounts/api'
import type { Job } from '../jobs/api'

export type Interval = 7 | 30
export type Destination = 'board' | 'queue' | 'jobs' | 'accounts' | 'publish' | 'settings'
export type Navigate = (page: Destination) => void

export type Cost = { kind: 'writing' | 'plan' | 'intelligence' | 'briefing'; estimated_micro: number; held_micro: number }
export type Operations = {
  production: { day: string; drafts: number }[]
  review: { draft: number; pending: number; approved: number; returned: number }
  jobs: Record<Job['status'], number>
  costs: Cost[]
}

export type Publication = {
  channel: Platform
  kind: 'manual' | 'simulation'
  posts: number
  measured: number
  view_posts: number
  views: string | null
  likes: string | null
  comments: string | null
  saves: string | null
}

export type DashboardData = {
  generated_at: string
  start: string
  end: string
  operations: Operations
  channels: { accounts: Omit<Account, 'archived'>[]; publications: Publication[] }
}

export function loadDashboard(product: number, days: Interval, signal: AbortSignal) {
  return request<DashboardData>(`/${product}/dashboard?days=${days}`, { signal })
}
