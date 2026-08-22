import { Fragment, useState } from 'react'
import type { Issue, IssueReview, Severity } from '../types'

interface Props {
  issues: Issue[]
  reviews?: Record<string, IssueReview>
  onReview?: (issue: Issue, status: IssueReview['status'], notes: string) => void
}

type Filter = 'all' | Severity

function cleanEvidence(evidence: Record<string, unknown>) {
  return Object.entries(evidence).filter(([key, value]) => {
    if (['index', 'stableSelector', 'locator'].includes(key)) return false
    return value !== undefined && value !== null && value !== ''
  })
}

export default function IssuesList({ issues, reviews = {}, onReview }: Props) {
  const [filter, setFilter] = useState<Filter>('all')
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null)
  const [notes, setNotes] = useState<Record<string, string>>({})

  const filtered = filter === 'all' ? issues : issues.filter(i => i.severity === filter)
  const counts = {
    all: issues.length,
    high: issues.filter(i => i.severity === 'high').length,
    medium: issues.filter(i => i.severity === 'medium').length,
    low: issues.filter(i => i.severity === 'low').length,
  }

  return (
    <div>
      <div className="filter-tabs">
        {(['all', 'high', 'medium', 'low'] as const).map(f => (
          <button
            key={f}
            className={`filter-tab ${filter === f ? `active-${f}` : ''}`}
            onClick={() => setFilter(f)}
          >
            {f === 'all' ? 'All' : f.charAt(0).toUpperCase() + f.slice(1)}
            {' '}({counts[f]})
          </button>
        ))}
      </div>

      {filtered.length === 0 ? (
        <div style={{ padding: '20px 0', color: 'var(--text-muted)', fontSize: 13 }}>
          {issues.length === 0 ? 'No issues found on this page.' : 'No issues match this filter.'}
        </div>
      ) : (
        <table className="issues-table">
          <thead>
            <tr>
              <th>Severity</th>
              <th>Issue</th>
              <th>Element / Page</th>
              <th>Suggested Fix</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((issue, i) => {
              const element = issue.element || String(issue.evidence?.element || issue.page_url || issue.category)
              const fix = issue.suggested_fix || 'Review this item and update the affected page behavior.'
              const key = issue.issue_key || `${issue.category}-${i}`
              const review = reviews[key]
              return (
                <Fragment key={`${issue.category}-${i}`}>
                  <tr
                    onClick={() => setExpandedIdx(expandedIdx === i ? null : i)}
                    style={{ cursor: 'pointer' }}
                  >
                    <td>
                      <span className={`severity-badge badge-${issue.severity}`}>
                        {issue.severity}
                      </span>
                    </td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{issue.message}</div>
                      {issue.impact && (
                        <div style={{ color: 'var(--text-muted)', fontSize: 12, marginTop: 4 }}>
                          {issue.impact}
                        </div>
                      )}
                    </td>
                    <td style={{ color: 'var(--text-secondary)' }}>{element}</td>
                    <td>
                      <div>{fix}</div>
                      {review && (
                        <div style={{ color: 'var(--text-muted)', fontSize: 12, marginTop: 6 }}>
                          Human review: {review.status} by {review.reviewer}
                        </div>
                      )}
                    </td>
                  </tr>
                  {expandedIdx === i && (
                    <tr>
                      <td colSpan={4} style={{ background: 'rgba(0,0,0,0.2)', padding: '12px 16px' }}>
                        {onReview && issue.issue_key && (
                          <div className="review-panel">
                            <input
                              value={notes[key] ?? ''}
                              onChange={event => setNotes(prev => ({ ...prev, [key]: event.target.value }))}
                              placeholder="Reviewer note, evidence, or waiver reason"
                            />
                            <div className="review-actions">
                              {(['Accepted', 'Fixed', 'False Positive', 'Waived'] as const).map(status => (
                                <button
                                  key={status}
                                  className="btn btn-ghost"
                                  onClick={() => onReview(issue, status, notes[key] ?? '')}
                                >
                                  {status}
                                </button>
                              ))}
                            </div>
                          </div>
                        )}
                        <div className="issue-detail-grid">
                          <div>
                            <strong>Category</strong>
                            <span>{issue.category}</span>
                          </div>
                          {issue.page_url && (
                            <div>
                              <strong>Page</strong>
                              <span>{issue.page_url}</span>
                            </div>
                          )}
                          {cleanEvidence(issue.evidence).map(([key, value]) => (
                            <div key={key}>
                              <strong>{key.replaceAll('_', ' ')}</strong>
                              <span>{String(value)}</span>
                            </div>
                          ))}
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      )}
    </div>
  )
}
