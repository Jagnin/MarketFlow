import { daily, sum, type Totals } from '../accounts/stats'
import type { DashboardData } from './api'

export type DailyPoint = { day: string; drafts: number } & Totals
export type AccountSummary = {
  id: string
  name?: string
  channel: string
  accounts: number
  reporting: number
  followers: bigint
  totals: Totals
}

// Every input counter is safe as a number. Sums across accounts need bigint.
export function statistics({ operations, channels }: DashboardData) {
  const days = new Map<string, DailyPoint>(operations.production.map(point =>
    [point.day, { ...point, ...sum([]) }]))
  const platforms = new Map<string, AccountSummary>()
  const accounts = channels.accounts.map(({ id, channel, entries, name }) => {
    const totals = sum(entries.map(entry => {
      const item = daily(entry)
      const point = days.get(entry.day)!
      Object.assign(point, sum([point, item]))
      return item
    }))
    const followers = BigInt(entries.at(-1)?.followers ?? 0)
    const reporting = entries.length ? 1 : 0
    const group = platforms.get(channel) ?? {
      id: channel, channel, accounts: 0, reporting: 0, followers: 0n, totals: sum([]),
    }
    group.accounts++
    group.reporting += reporting
    group.followers += followers
    group.totals = sum([group.totals, totals])
    platforms.set(channel, group)
    return { id: String(id), channel, name, accounts: 1, reporting, followers, totals }
  })
  const trend = Array.from(days.values())
  const drafts = trend.reduce((total, point) => total + point.drafts, 0)
  return {
    drafts, trend, totals: sum(trend),
    accounts: accounts.sort(compareViews), platforms: Array.from(platforms.values()).sort(compareViews),
  }
}

function compareViews(a: AccountSummary, b: AccountSummary) {
  if (!a.reporting || !b.reporting) return Number(!!b.reporting) - Number(!!a.reporting)
  return a.totals.views === b.totals.views ? 0 : a.totals.views > b.totals.views ? -1 : 1
}
