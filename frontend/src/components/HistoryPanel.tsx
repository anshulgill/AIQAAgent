import type { ScanSummary } from '../types'

interface Props {
  history: ScanSummary[]
  activeScanId: string | null
  onSelect: (s: ScanSummary) => void
  onDelete: (id: string) => void
}

function fmt(iso: string) {
  try {
    return new Date(iso).toLocaleString()
  } catch { return iso }
}

const statusLabel: Record<string, string> = {
  queued: 'Queued',
  running: 'Scanning…',
  done: 'Done',
  error: 'Error',
}

export default function HistoryPanel({ history, activeScanId, onSelect, onDelete }: Props) {
  return (
    <div>
      <div className="page-header">
        <h2>Scan History</h2>
        <p>Click any scan to view its full report in the Scanner view.</p>
      </div>

      {history.length === 0 ? (
        <div className="empty-state">
          <svg width="48" height="48" fill="none" stroke="currentColor" strokeWidth="1.2" viewBox="0 0 24 24">
            <circle cx="12" cy="12" r="10" /><path d="M12 6v6l4 2" />
          </svg>
          <p>No scans yet. Start a scan from the Scanner tab.</p>
        </div>
      ) : (
        <div className="history-list">
          {history.map(item => (
            <div
              key={item.id}
              className={`history-item ${activeScanId === item.id ? 'selected' : ''}`}
              onClick={() => onSelect(item)}
            >
              <span className={`status-dot ${item.status}`} title={statusLabel[item.status]} />
              <div style={{ flex: 1, overflow: 'hidden' }}>
                <div className="history-url">{item.url}</div>
                <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>
                  {item.crawl ? '🕷 Crawl' : '📄 Single page'} · {statusLabel[item.status]}
                </div>
              </div>
              <div className="history-meta">
                <div>{fmt(item.created_at)}</div>
              </div>
              <button
                className="btn btn-danger"
                style={{ padding: '4px 10px', fontSize: 12 }}
                onClick={e => { e.stopPropagation(); onDelete(item.id) }}
                title="Delete scan"
              >
                ✕
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
