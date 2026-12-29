import type { Account, Entry } from './api'

export function period(today: string, days: number) {
  // The server provides a Beijing calendar date. UTC arithmetic avoids local time zone shifts.
  const end = Date.parse(today)
  return Array.from({ length: days }, (_, i) =>
    new Date(end - (days - 1 - i) * 86400000).toISOString().slice(0, 10))
}

export type Totals = { views: bigint; interactions: bigint; count: number }
export type Row = { account: Account; totals: Totals; dates: Set<string> }

export function daily(entry: Entry): Totals {
  return {
    count: 1,
    views: BigInt(entry.views),
    interactions: BigInt(entry.likes) + BigInt(entry.comments) + BigInt(entry.shares),
  }
}

export function sum(records: Totals[]): Totals {
  return records.reduce((a, b) => ({
    count: a.count + b.count,
    views: a.views + b.views,
    interactions: a.interactions + b.interactions,
  }), { count: 0, views: 0n, interactions: 0n })
}

export function summarize(account: Account, days: string[]): Row {
  const entries = account.entries.filter(e => e.day >= days[0] && e.day <= days[days.length - 1])
  return { account, totals: sum(entries.map(daily)), dates: new Set(entries.map(e => e.day)) }
}

export function count(value: number | bigint | undefined) {
  return value === undefined ? '—' : value.toLocaleString('zh-CN')
}
