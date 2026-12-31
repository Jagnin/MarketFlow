import { apiResponse } from '../../shared/api'
import { download } from '../review/coverApi'

export function logLink() {
  return /^#settings\/logs(?:\/job\/([1-9]\d{0,18}))?$/.exec(location.hash)
}

export const levels = { error: '错误', warning: '警告', info: '信息' }
export const sources = {
  system: '系统', settings: '系统设置', backup: '数据备份', database: '数据库',
  assets: '素材中心',
  calendar: '内容日历',
  campaigns: '营销活动',
  intelligence: '市场情报',
  prompts: '提示词管理',
  projects: '项目设置',
  dashboard: '运营概览', library: '项目资料', writing: 'AI 写稿', planning: '图文策划', image: '配图',
  review: '稿件审核', publishing: '发布中心', accounts: '账号中心', jobs: '后台任务', api: '接口',
}
export type Level = keyof typeof levels
export type Source = keyof typeof sources
export type Filters = { days: 1 | 7 | 30; level?: Level; source?: Source; q?: string }

export type LogEvent = {
  id: string
  at: string
  level: Level
  source: Source
  code: string
  message: string
  hint: string
  trace_id: string | null
  job_id: number | null
  status: number | null
  elapsed_ms: number | null
}

export type LogPage = {
  items: LogEvent[]
  total: number
  counts: Record<Level, number>
  next_cursor: string | null
  storage: 'disk' | 'memory'
}

export async function listLogs(filters: Filters, signal: AbortSignal, cursor?: string): Promise<LogPage> {
  const params = new URLSearchParams({ days: String(filters.days), limit: '25' })
  if (filters.level) params.set('level', filters.level)
  if (filters.source) params.set('source', filters.source)
  if (filters.q) params.set('q', filters.q)
  if (cursor) params.set('cursor', cursor)
  const response = await apiResponse('/settings/logs?' + params, { signal })
  return response.json()
}

export async function exportReport(filters: Filters) {
  const response = await apiResponse('/settings/logs/report', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ confirmed: true, filters }),
  })
  if (!response.headers.get('Content-Type')?.startsWith('application/json')) {
    throw new Error('诊断报告格式异常，未下载文件。')
  }
  const header = response.headers.get('Content-Disposition') ?? ''
  const filename = header.match(/marketflow-diagnostics-\d{8}T\d{6}Z\.json/)?.[0] ?? 'marketflow-diagnostics.json'
  download(await response.blob(), filename)
}
