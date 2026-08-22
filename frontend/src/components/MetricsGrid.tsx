import type { PageCounts } from '../types'

interface Props {
  counts: PageCounts
  totals?: Record<string, number>
  isCrawl?: boolean
}

interface MetricDef {
  label: string
  key: string
  danger?: boolean
}

const PAGE_METRICS: MetricDef[] = [
  { label: 'Buttons', key: 'buttons' },
  { label: 'Inputs', key: 'inputs' },
  { label: 'Links', key: 'links' },
  { label: 'Images', key: 'images' },
  { label: 'Issues', key: 'issues', danger: true },
]

const CRAWL_METRICS: MetricDef[] = [
  { label: 'Pages', key: 'pages' },
  { label: 'Buttons', key: 'buttons' },
  { label: 'Inputs', key: 'inputs' },
  { label: 'Links', key: 'links' },
  { label: 'Images', key: 'images' },
  { label: 'Checked Links', key: 'checked_links' },
  { label: 'Issues', key: 'issues', danger: true },
]

export default function MetricsGrid({ counts, totals, isCrawl }: Props) {
  const data: Record<string, number> = isCrawl ? (totals ?? {}) : (counts as unknown as Record<string, number>)
  const metrics = isCrawl ? CRAWL_METRICS : PAGE_METRICS

  return (
    <div className="metrics-grid">
      {metrics.map(m => (
        <div key={m.key} className={`metric-card ${m.danger && (data[m.key] ?? 0) > 0 ? 'danger' : ''}`}>
          <div className="value">{data[m.key] ?? 0}</div>
          <div className="label">{m.label}</div>
        </div>
      ))}
    </div>
  )
}
