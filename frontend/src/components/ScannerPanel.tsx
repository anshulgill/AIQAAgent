import { useState } from 'react'
import type { ScanDetail, LogEntry } from '../types'
import LogConsole from './LogConsole'
import ReportViewer from './ReportViewer'

interface ScanConfig {
  url: string
  crawl: boolean
  max_pages: number
  check_links: boolean
  max_links: number
}

interface Props {
  scanning: boolean
  onStartScan: (config: ScanConfig) => void
  activeScan: ScanDetail | null
  logs: LogEntry[]
}

export default function ScannerPanel({ scanning, onStartScan, activeScan, logs }: Props) {
  const [url, setUrl] = useState('https://localuncle.in/en/')
  const [crawl, setCrawl] = useState(false)
  const [maxPages, setMaxPages] = useState(5)
  const [checkLinks, setCheckLinks] = useState(false)
  const maxLinks = 10

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!url.trim()) return
    onStartScan({ url: url.trim(), crawl, max_pages: maxPages, check_links: checkLinks, max_links: maxLinks })
  }

  const hasResult = activeScan?.result != null
  const isCrawl = activeScan?.result?.mode === 'crawl'

  return (
    <div>
      <div className="page-header">
        <h2>Website Scanner</h2>
        <p>Crawl a website and automatically detect UI, accessibility, and broken link issues.</p>
      </div>

      {/* Scan Form */}
      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-title">Scan Configuration</div>
        <form className="scanner-form" onSubmit={handleSubmit}>
          <div className="input-group">
            <div className="field" style={{ flex: 1 }}>
              <label>Target URL</label>
              <input
                type="url"
                value={url}
                onChange={e => setUrl(e.target.value)}
                placeholder="https://example.com"
                required
                disabled={scanning}
              />
            </div>
            <button type="submit" className="btn btn-primary" disabled={scanning} style={{ marginBottom: 1 }}>
              {scanning ? (
                <><span className="dot" style={{ width: 8, height: 8, marginRight: 4 }} />Scanning…</>
              ) : (
                <>
                  <svg width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24"><polygon points="5 3 19 12 5 21 5 3" /></svg>
                  Start Scan
                </>
              )}
            </button>
          </div>

          <div className="options-row">
            <label className="toggle-label">
              <span className="toggle">
                <input type="checkbox" checked={crawl} onChange={e => setCrawl(e.target.checked)} disabled={scanning} />
                <span className="toggle-track" />
                <span className="toggle-thumb" />
              </span>
              Multi-page Crawl
            </label>

            <label className="toggle-label">
              <span className="toggle">
                <input type="checkbox" checked={checkLinks} onChange={e => setCheckLinks(e.target.checked)} disabled={scanning} />
                <span className="toggle-track" />
                <span className="toggle-thumb" />
              </span>
              Check Broken Links
            </label>
          </div>

          {crawl && (
            <div className="field animate-in">
              <label>Max Pages: <span style={{ color: 'var(--accent)' }}>{maxPages}</span></label>
              <div className="slider-row">
                <input
                  type="range" min={1} max={20} value={maxPages}
                  onChange={e => setMaxPages(Number(e.target.value))}
                  disabled={scanning}
                />
                <span className="slider-val">{maxPages}</span>
              </div>
            </div>
          )}
        </form>
      </div>

      {/* Status + Logs */}
      {(scanning || logs.length > 0) && (
        <div className="card animate-in" style={{ marginBottom: 20 }}>
          <div className="card-title" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span>Live Console</span>
            {scanning && <span className="scanning-badge"><span className="dot" />Scanning</span>}
            {activeScan?.status === 'done' && (
              <span style={{ fontSize: 12, color: 'var(--success)', fontWeight: 600 }}>✔ Complete</span>
            )}
            {activeScan?.status === 'error' && (
              <span style={{ fontSize: 12, color: 'var(--danger)', fontWeight: 600 }}>✘ Error</span>
            )}
          </div>
          <LogConsole logs={logs} />
        </div>
      )}

      {/* Error */}
      {activeScan?.error && (
        <div className="error-banner animate-in">⚠ {activeScan.error}</div>
      )}

      {/* Results */}
      {hasResult && activeScan?.result && (
        <div className="animate-in">
          <ReportViewer result={activeScan.result} isCrawl={isCrawl} scanId={activeScan.id} />
        </div>
      )}
    </div>
  )
}
