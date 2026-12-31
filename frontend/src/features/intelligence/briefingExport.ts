import { download } from '../review/coverApi'
import { sourceLabel, type Finding, type Report } from './briefingApi'

// Place untrusted text in indented Markdown code blocks. Feed snippets, project fields and
// model output must not become HTML, clickable links or remote images in a Markdown viewer.
function plain(text: string) {
  return text.split(/\r\n?|\n/).map(row => '    ' + row).join('\n')
}

export function exportBriefing(report: Report) {
  const { day, focus, content, signals } = report
  const refs = (ids: number[]) => '情报 ' + ids.map(id => '#' + id).join('、')
  const entries = (items: Finding[]) => items.length
    ? items.map(f => plain(f.text + '  ·  ' + refs(f.signal_ids))) : ['暂无相关线索。']
  const lines = [
    '# 每日简报 · ' + day,
    '仅供内部核对，包含情报摘要和来源。请先核实，再决定是否使用。',
    plain([focus.name, sourceLabel(report), report.id ? '版本 #' + report.id : '实时整理'].join('  ·  ')),
    '## 项目定位',
    plain([focus.scene, focus.audience, focus.channel, focus.kind, focus.goal].filter(Boolean).join('  ·  ')),
    '## 行动建议', ...entries([content.action]),
    '## 行业动向', ...entries(content.changes),
    '## 潜在需求', ...entries(content.needs),
    '## 推荐选题',
    ...content.ideas.flatMap((item, i) => [
      '### ' + (i + 1) + ' · ' + item.priority,
      plain([item.topic, item.angle, item.reason, refs(item.signal_ids)].join('\n')),
    ]),
    '## 参考情报',
    ...signals.flatMap(s => [
      '### 情报 #' + s.id + (s.archived ? '（已归档）' : ''),
      plain([s.title, s.category + '  ·  ' + s.observed_on, s.summary, s.source].join('\n')),
    ]),
  ]
  const body = new Blob([lines.join('\n\n') + '\n'], { type: 'text/markdown;charset=utf-8' })
  download(body, 'marketflow-briefing-' + day + '-' + (report.id ?? 'live') + '.md')
}
