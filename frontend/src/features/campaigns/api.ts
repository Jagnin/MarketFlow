import { request } from '../../shared/api'
import type { Draft, Plan, PlanInput, Publication } from '../calendar/api'
import type { Signal, Idea } from '../intelligence/api'
import type { Target } from '../writing/api'

export const states = { draft: '筹备中', active: '进行中', paused: '已暂停', completed: '已完成' }
export type State = keyof typeof states
export type ExpenseInput = { amount_fen: number; spent_on: string; note: string }
export type Expense = ExpenseInput & { id: number; voided: boolean }
export type PlanItem = Target & {
  plan_id: number | null; version: number | null; planned_at: string | null
  topic: string; run_id: number | null; revision: number | null
  record_id: number | null; published_at: string | null; images: number
  status: 'topic' | 'draft' | 'pending' | 'approved' | 'outdated' | 'manual' | 'simulated'
  overdue: boolean; outside: boolean
}
export type Metrics = {
  views: string | null; likes: string | null; saves: string | null; comments: string | null; view_samples: number
}
type Platform = { channel: string; planned: number; manual: number; simulated: number; metrics: Metrics }
type Progress = {
  items: PlanItem[]; manual: number; simulated: number; overdue: number; images: number
  platforms: Platform[]; totals: Metrics
}
export type Brief = {
  name: string; goal: string; audience: string; start_on: string; end_on: string; channels: string[]
  budget_fen: number; target_posts: number; target_views: number | null; signal_ids: number[]
}
export type Campaign = Brief & {
  id: number; version: number; state: State; archived: boolean
  expenses: Expense[]; spent_fen: number; progress: Progress
}
export type Desk = {
  now: string; campaigns: Campaign[]; signals: Signal[]; ideas: Idea[]
  plans: Plan[]; drafts: Draft[]; records: Publication[]
}
type Schedule = Omit<PlanInput, 'target'> & {
  target: PlanInput['target'] | { idea_id: number; idea_version: number }
}
export type Link = { plan_id: number; plan_version: number } | { record_id: number }

const root = (product: number) => '/' + product + '/campaigns'
function post(product: number, data: object, campaign?: Campaign, action?: string) {
  const path = campaign ? '/' + campaign.id + '/' + action : ''
  return request<Desk>(root(product) + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(campaign ? { ...data, version: campaign.version } : data),
  })
}

export const campaigns = {
  get: (product: number, signal?: AbortSignal) => request<Desk>(root(product), { signal }),
  save: (product: number, campaign: Campaign | undefined, data: Brief) => post(product, data, campaign, 'edit'),
  state: (product: number, campaign: Campaign, state: State) => post(product, { state }, campaign, 'state'),
  archive: (product: number, campaign: Campaign) =>
    post(product, { archived: !campaign.archived, confirmed: true }, campaign, 'archive'),
  expense: (product: number, campaign: Campaign, data: ExpenseInput) => post(product, data, campaign, 'expenses'),
  void: (product: number, campaign: Campaign, expense: Expense) =>
    post(product, { confirmed: true }, campaign, 'expenses/' + expense.id + '/void'),
  schedule: (product: number, campaign: Campaign, data: Schedule) => post(product, data, campaign, 'schedule'),
  link: (product: number, campaign: Campaign, data: Link) => post(product, data, campaign, 'link'),
  unlink: (product: number, campaign: Campaign, item: PlanItem) =>
    post(product, item.plan_id === null
      ? { record_id: item.record_id, confirmed: true }
      : { plan_id: item.plan_id, plan_version: item.version, confirmed: true }, campaign, 'unlink'),
}
