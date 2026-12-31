import { ArrowUpRight, BookOpen, Check, ChartNoAxesCombined, Lightbulb, ListChecks, MessagesSquare, Plus, Rss } from 'lucide-react'
import { categories, type Signal } from './api'
import { sourceLabel, type BriefingDesk, type Finding, type Report } from './briefingApi'

function Sources({ items }: { items: Signal[] }) {
  return <details className="brief-sources">
    <summary>查看来源 · {items.length} 条</summary>
    {items.map(item => <div className="intel-citation" key={item.id}>
      <strong>#{item.id} {item.title}{item.archived && '（已归档）'}</strong>
      <p>{item.summary}</p>
      <small>{item.category} · {item.observed_on} · {item.source}</small>
    </div>)}
  </details>
}

function Findings({ items, sources }: { items: Finding[]; sources: Signal[] }) {
  return items.length ? items.map((item, i) => <div className="brief-finding" key={i}>
    <p>{item.text}</p>
    <Sources items={sources.filter(s => item.signal_ids.includes(s.id))} />
  </div>) : <p className="muted">本版没有相关线索。</p>
}

export function BriefingReport({ report, disabled, adopt }: {
  report: Report; disabled: boolean; adopt: (index: number) => void
}) {
  const { content, signals, focus } = report
  return <div className="brief-column">
    <section className="panel brief-analysis" aria-label="简报内容">
      <div className="brief-action">
        <div className="intel-row">
          <h2><ListChecks />行动建议</h2>
          <small>{sourceLabel(report)}{report.id && ' · #' + report.id}</small>
        </div>
        <Findings items={[content.action]} sources={signals} />
      </div>
      <div className="brief-findings">
        <div><h2><ChartNoAxesCombined />行业动向</h2><Findings items={content.changes} sources={signals} /></div>
        <div><h2><MessagesSquare />潜在需求</h2><Findings items={content.needs} sources={signals} /></div>
      </div>
    </section>
    <section className="panel brief-topics" aria-label="推荐选题">
      <div className="intel-row">
        <h2><Lightbulb />推荐选题</h2>
        <small>{focus.channel} · {focus.kind}</small>
      </div>
      <small>优先级仅供选材参考。加入选题库后仍需核实依据和人工审稿。</small>
      {content.ideas.map((idea, i) => {
        const references = signals.filter(s => idea.signal_ids.includes(s.id))
        const archived = references.some(s => s.archived)
        const linked = report.idea_ids[i]
        return <article className="intel-idea brief-topic" key={i}>
          <div className="intel-meta">
            <span className="pill" data-priority={idea.priority}>{idea.priority}</span>
            <h3>{idea.topic}</h3>
          </div>
          <p>{idea.angle}</p>
          <p className="intel-reason"><strong>推荐理由</strong>{idea.reason}</p>
          <div className="intel-row">
            <Sources items={references} />
            {linked ? <span className="brief-adopted"><Check />已加入选题库 · #{linked}</span>
              : archived ? <small className="brief-warning">引用已归档，请先在情报库恢复。</small>
                : <button className="button small" disabled={disabled} onClick={() => adopt(i)}
                  title={report.id ? '加入候选选题' : '将保存本版简报并加入候选选题'}>
                  <Plus />加入选题库
                </button>}
          </div>
        </article>
      })}
      {!report.id && <small>加入选题库时将同时保存本版简报。</small>}
    </section>
  </div>
}

export function DayOverview({ data, report, disabled, feeds }: {
  data: BriefingDesk; report?: Report | null; disabled: boolean; feeds: () => void
}) {
  const total = Object.values(data.counts).reduce((sum, n) => sum + n, 0)
  const focus = report?.focus
  return <aside className="brief-column">
    <section className="panel brief-metrics" aria-label="当日概况">
      <div className="intel-row">
        <h2><Rss />当日概况</h2>
        <button disabled={disabled} onClick={feeds}>RSS 收件箱<ArrowUpRight /></button>
      </div>
      <dl>
        <div><dt>RSS 采集</dt><dd>{data.collected}</dd></div>
        <div><dt>待筛选</dt><dd>{data.pending}</dd></div>
        <div><dt>库内情报</dt><dd>{total}</dd></div>
      </dl>
      <div className="brief-categories">
        {categories.map(category => <div key={category}>
          <span>{category}</span>
          <meter min={0} max={total || 1} value={data.counts[category] || 0} aria-label={category} />
          <strong>{data.counts[category] || 0}</strong>
        </div>)}
      </div>
      <small>以上为所选日期的当前统计。采集按采集日，库内情报按观察日，已归档的情报不计入。</small>
    </section>
    {report && focus && <section className="panel brief-focus" aria-label="分析范围">
      <h2><BookOpen />分析范围</h2>
      <dl>
        <div><dt>项目</dt><dd>{focus.name}</dd></div>
        <div><dt>场景</dt><dd>{focus.scene}</dd></div>
        <div><dt>读者</dt><dd>{focus.audience}</dd></div>
        {focus.goal && <div><dt>目标</dt><dd>{focus.goal}</dd></div>}
      </dl>
      <small>按项目关键词和分类，从当日已入库情报中选取最多 5 条。本版采用 {report.signals.length} 条。</small>
      <Sources items={report.signals} />
    </section>}
  </aside>
}
