import type { View } from '../App'

interface Props {
  view: View
  onNavigate: (v: View) => void
  historyCount: number
}

const IconScanner = () => (
  <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" viewBox="0 0 24 24">
    <circle cx="11" cy="11" r="8" /><path d="M21 21l-4.35-4.35" />
  </svg>
)

const IconHistory = () => (
  <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" viewBox="0 0 24 24">
    <circle cx="12" cy="12" r="10" /><path d="M12 6v6l4 2" />
  </svg>
)

const IconBook = () => (
  <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" viewBox="0 0 24 24">
    <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
    <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
  </svg>
)

const IconVault = () => (
  <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" viewBox="0 0 24 24">
    <rect x="3" y="10" width="18" height="11" rx="2" />
    <path d="M7 10V7a5 5 0 0 1 10 0v3" />
    <circle cx="12" cy="15.5" r="1.5" />
  </svg>
)

const IconBolt = () => (
  <svg width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
    <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
  </svg>
)

const IconMap = () => (
  <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" viewBox="0 0 24 24">
    <polygon points="3 6 9 3 15 6 21 3 21 18 15 21 9 18 3 21" />
    <line x1="9" y1="3" x2="9" y2="18" />
    <line x1="15" y1="6" x2="15" y2="21" />
  </svg>
)

export default function Sidebar({ view, onNavigate, historyCount }: Props) {
  return (
    <aside className="sidebar">
      <div className="sidebar-logo">
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
          <IconBolt />
          <h1>ReleaseProof AI</h1>
        </div>
        <span>Human-governed release QA</span>
      </div>

      <nav className="sidebar-nav">
        <button
          className={`nav-item ${view === 'scanner' ? 'active' : ''}`}
          onClick={() => onNavigate('scanner')}
        >
          <IconScanner />
          Release QA
        </button>
        <button
          className={`nav-item ${view === 'history' ? 'active' : ''}`}
          onClick={() => onNavigate('history')}
        >
          <IconHistory />
          Scan History
          {historyCount > 0 && (
            <span style={{
              marginLeft: 'auto',
              background: 'rgba(255,255,255,0.08)',
              borderRadius: 999,
              padding: '1px 7px',
              fontSize: 11,
              fontWeight: 700,
              color: 'var(--text-muted)',
            }}>
              {historyCount}
            </span>
          )}
        </button>
        <button
          className={`nav-item ${view === 'knowledge' ? 'active' : ''}`}
          onClick={() => onNavigate('knowledge')}
        >
          <IconBook />
          Knowledge Base
        </button>
        <button
          className={`nav-item ${view === 'vault' ? 'active' : ''}`}
          onClick={() => onNavigate('vault')}
        >
          <IconVault />
          Credential Vault
        </button>
        <button
          className={`nav-item ${view === 'journeys' ? 'active' : ''}`}
          onClick={() => onNavigate('journeys')}
        >
          <IconMap />
          Journey Builder
        </button>
      </nav>

      <div className="sidebar-footer">
        <p>&copy; 2026 ReleaseProof AI</p>
        <p style={{ marginTop: 2 }}>Phase 3 - v3.0</p>
      </div>
    </aside>
  )
}
