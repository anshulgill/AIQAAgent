import { useEffect, useRef } from 'react'
import type { LogEntry } from '../types'

interface Props {
  logs: LogEntry[]
}

const levelColor: Record<string, string> = {
  info: 'var(--text-secondary)',
  success: 'var(--success)',
  warning: 'var(--warning)',
  error: 'var(--danger)',
}

export default function LogConsole({ logs }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [logs])

  return (
    <div className="log-console">
      {logs.length === 0 && (
        <span style={{ color: 'var(--text-muted)' }}>Waiting for scan to start…</span>
      )}
      {logs.map((log, i) => (
        <div key={i} className="log-line">
          <span className="log-ts">{log.ts?.slice(11, 19)}</span>
          <span className={`log-text ${log.level}`} style={{ color: levelColor[log.level] }}>
            {log.text}
          </span>
        </div>
      ))}
      <div ref={bottomRef} />
    </div>
  )
}
