import { useState, useEffect, useRef } from 'react'
import type { ScanSummary, ScanDetail, WsMessage, LogEntry } from './types'
import { startScan, listScans, deleteScan, createWebSocket } from './api/client'
import Sidebar from './components/Sidebar'
import ScannerPanel from './components/ScannerPanel'
import HistoryPanel from './components/HistoryPanel'
import KnowledgeBase from './components/KnowledgeBase'
import VaultManager from './components/VaultManager'
import { JourneyBuilderPanel } from './components/JourneyBuilderPanel'

export type View = 'scanner' | 'history' | 'knowledge' | 'vault' | 'journeys'

export default function App() {
  const [view, setView] = useState<View>('scanner')
  const [history, setHistory] = useState<ScanSummary[]>([])
  const [activeScanId, setActiveScanId] = useState<string | null>(null)
  const [activeScan, setActiveScan] = useState<ScanDetail | null>(null)
  const [scanning, setScanning] = useState(false)
  const [logs, setLogs] = useState<LogEntry[]>([])
  const wsRef = useRef<WebSocket | null>(null)

  // Load history on mount
  useEffect(() => {
    loadHistory()
    const interval = setInterval(loadHistory, 5000)
    return () => clearInterval(interval)
  }, [])

  async function loadHistory() {
    try {
      const data = await listScans()
      setHistory(data)
    } catch { /* backend not ready yet */ }
  }

  function connectWs(scanId: string) {
    if (wsRef.current) wsRef.current.close()
    const ws = createWebSocket(scanId)
    wsRef.current = ws

    ws.onmessage = (event) => {
      const msg: WsMessage = JSON.parse(event.data)

      if (msg.type === 'init') {
        setLogs(msg.logs ?? [])
        if (msg.result) {
          setActiveScan(prev => prev ? { ...prev, result: msg.result!, status: msg.status ?? prev.status } : null)
        }
        if (msg.status === 'done' || msg.status === 'error') setScanning(false)
      }

      if (msg.type === 'log') {
        setLogs(prev => [...prev, { type: 'log', level: msg.level as LogEntry['level'], text: msg.text!, ts: msg.ts! }])
      }

      if (msg.type === 'progress') {
        if (msg.status === 'done') {
          setScanning(false)
          setActiveScan(prev => prev ? { ...prev, status: 'done', result: msg.result ?? prev.result } : null)
          loadHistory()
        }
        if (msg.status === 'error') {
          setScanning(false)
          setActiveScan(prev => prev ? { ...prev, status: 'error', error: msg.error ?? null } : null)
          loadHistory()
        }
      }
    }

    ws.onerror = () => setScanning(false)
  }

  async function handleStartScan(config: { url: string; crawl: boolean; max_pages: number; check_links: boolean; max_links: number }) {
    setScanning(true)
    setLogs([])
    setActiveScan(null)
    setView('scanner')

    try {
      const { scan_id } = await startScan(config)
      setActiveScanId(scan_id)
      setActiveScan({
        id: scan_id,
        status: 'queued',
        config,
        created_at: new Date().toISOString(),
        result: null,
        error: null,
        logs: [],
      })
      connectWs(scan_id)
      loadHistory()
    } catch (err) {
      setScanning(false)
      alert('Failed to start scan. Is the ReleaseProof backend running?')
    }
  }

  async function handleSelectHistory(summary: ScanSummary) {
    setActiveScanId(summary.id)
    setView('scanner')
    connectWs(summary.id)
    // Fetch full details
    try {
      const { getScan } = await import('./api/client')
      const detail = await getScan(summary.id)
      setActiveScan(detail)
      setLogs(detail.logs)
    } catch {}
  }

  async function handleDelete(scanId: string) {
    try {
      await deleteScan(scanId)
      if (activeScanId === scanId) {
        setActiveScanId(null)
        setActiveScan(null)
        setLogs([])
      }
      loadHistory()
    } catch {}
  }

  return (
    <div className="app-shell">
      <Sidebar view={view} onNavigate={setView} historyCount={history.length} />

      <main className="main-content">
        {view === 'scanner' && (
          <ScannerPanel
            scanning={scanning}
            onStartScan={handleStartScan}
            activeScan={activeScan}
            logs={logs}
          />
        )}
        {view === 'history' && (
          <HistoryPanel
            history={history}
            activeScanId={activeScanId}
            onSelect={handleSelectHistory}
            onDelete={handleDelete}
          />
        )}
        {view === 'knowledge' && <KnowledgeBase />}
        {view === 'vault' && <VaultManager />}
        {view === 'journeys' && <JourneyBuilderPanel />}
      </main>
    </div>
  )
}
