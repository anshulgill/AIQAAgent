import { useState, useEffect } from 'react'
import type { AgentJourney, AgentStep, Issue, IssueReview, ReleaseReadiness, ScanResult, PageReport, KtFile, VaultPersona, WsMessage } from '../types'
import MetricsGrid from './MetricsGrid'
import IssuesList from './IssuesList'
import {
  createWebSocket,
  decideRelease,
  downloadReportHtml,
  downloadReportJson,
  generateTestCases,
  getReleaseReview,
  getScan,
  listKtFiles,
  listVaultPersonas,
  reviewIssue,
  runAgent,
  screenshotUrl,
} from '../api/client'

interface Props {
  result: ScanResult
  isCrawl: boolean
  scanId: string
}

export default function ReportViewer({ result, isCrawl, scanId }: Props) {
  const [activeReportTab, setActiveReportTab] = useState<'details' | 'ai' | 'agent' | 'audit'>('details')
  const [activePageIdx, setActivePageIdx] = useState(0)
  const [screenshotModal, setScreenshotModal] = useState<string | null>(null)
  const [readiness, setReadiness] = useState<ReleaseReadiness | null>(null)
  const [reviewer, setReviewer] = useState('QA Reviewer')
  const [decisionNotes, setDecisionNotes] = useState('')

  const pages = result.pages ?? []
  const activePage: PageReport | undefined = pages[activePageIdx]

  const singlePage: PageReport = {
    url: result.url ?? '',
    title: result.title ?? '',
    screenshot: result.screenshot ?? '',
    counts: result.counts ?? { buttons: 0, inputs: 0, links: 0, images: 0, issues: 0 },
    sample_buttons: [],
    sample_links: [],
    checked_links: result.checked_links ?? [],
    issues: result.issues ?? [],
  }

  useEffect(() => {
    getReleaseReview(scanId).then(setReadiness).catch(() => undefined)
  }, [scanId])

  async function handleIssueReview(issue: Issue, status: IssueReview['status'], notes: string) {
    if (!issue.issue_key) return
    const updated = await reviewIssue(scanId, {
      issue_key: issue.issue_key,
      status,
      reviewer,
      notes,
    })
    setReadiness(updated)
  }

  async function handleReleaseDecision(decision: 'Approved' | 'Blocked') {
    const updated = await decideRelease(scanId, {
      decision,
      reviewer,
      notes: decisionNotes,
    })
    setReadiness(updated)
  }

  return (
    <div>
      {readiness && (
        <ReleaseReadinessPanel
          readiness={readiness}
          reviewer={reviewer}
          onReviewerChange={setReviewer}
          decisionNotes={decisionNotes}
          onDecisionNotesChange={setDecisionNotes}
          onDecision={handleReleaseDecision}
        />
      )}

      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, marginBottom: 16 }}>
        <button className="btn btn-ghost" onClick={() => downloadReportJson(scanId)}>
          Download JSON
        </button>
        <button className="btn btn-ghost" onClick={() => downloadReportHtml(scanId)}>
          Download HTML
        </button>
      </div>

      {/* Main Tabs */}
      <div className="page-tabs" style={{ marginBottom: 20, borderBottom: '1px solid var(--border)', paddingBottom: 12, display: 'flex', gap: '8px' }}>
        <button
          className={`page-tab ${activeReportTab === 'details' ? 'active' : ''}`}
          onClick={() => setActiveReportTab('details')}
          style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
        >
          📊 Scan Details Report
        </button>
        <button
          className={`page-tab ${activeReportTab === 'ai' ? 'active' : ''}`}
          onClick={() => setActiveReportTab('ai')}
          style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
        >
          ✨ AI Test Cases
        </button>
        <button
          className={`page-tab ${activeReportTab === 'agent' ? 'active' : ''}`}
          onClick={() => setActiveReportTab('agent')}
          style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
        >
          🤖 Agent Runner
        </button>
        <button
          className={`page-tab ${activeReportTab === 'audit' ? 'active' : ''}`}
          onClick={() => setActiveReportTab('audit')}
          style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
        >
          📝 Audit Log
        </button>
      </div>

      {activeReportTab === 'details' ? (
        isCrawl ? (
          <div>
            <div className="card" style={{ marginBottom: 20 }}>
              <div className="card-title">Crawl Summary — {pages.length} Pages</div>
              <MetricsGrid counts={{ buttons: 0, inputs: 0, links: 0, images: 0, issues: 0 }} totals={result.totals as unknown as Record<string, number>} isCrawl />
            </div>

            {pages.length > 1 && (
              <div className="page-tabs" style={{ marginBottom: 16 }}>
                {pages.map((p, i) => (
                  <button
                    key={i}
                    className={`page-tab ${activePageIdx === i ? 'active' : ''}`}
                    onClick={() => setActivePageIdx(i)}
                  >
                    Page {i + 1}
                    {p.counts.issues > 0 && (
                      <span style={{ marginLeft: 4, color: 'var(--danger)', fontWeight: 700 }}>
                        ({p.counts.issues})
                      </span>
                    )}
                  </button>
                ))}
              </div>
            )}

            {activePage && (
              <PageDetail
                page={activePage}
                onScreenshot={setScreenshotModal}
                reviews={readiness?.issue_reviews ?? {}}
                onReview={handleIssueReview}
              />
            )}
          </div>
        ) : (
          <PageDetail
            page={singlePage}
            onScreenshot={setScreenshotModal}
            reviews={readiness?.issue_reviews ?? {}}
            onReview={handleIssueReview}
          />
        )
      ) : activeReportTab === 'ai' ? (
        <AiTestCasesTab scanId={scanId} />
      ) : activeReportTab === 'agent' ? (
        <AgentRunnerTab scanId={scanId} onScreenshot={setScreenshotModal} reviewer={reviewer} onHealApproved={setReadiness} />
      ) : (
        <div className="card">
          <div className="card-title">Traceability & Audit Trail</div>
          {readiness?.audit_events?.length ? (
            <table className="issues-table" style={{ marginTop: 16 }}>
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Action</th>
                  <th>Reviewer</th>
                  <th>Notes</th>
                </tr>
              </thead>
              <tbody>
                {readiness.audit_events.map((e, idx) => (
                  <tr key={idx}>
                    <td style={{ whiteSpace: 'nowrap' }}>{new Date(e.ts).toLocaleString()}</td>
                    <td><strong style={{ color: 'var(--accent)' }}>{e.type}:</strong> {e.message}</td>
                    <td>{e.reviewer ?? '-'}</td>
                    <td>{e.notes ?? '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="empty-state">No audit events logged yet.</div>
          )}
        </div>
      )}

      {screenshotModal && (
        <ScreenshotModal src={screenshotModal} onClose={() => setScreenshotModal(null)} />
      )}
    </div>
  )
}

// ── Sub-components ─────────────────────────────────────────────────────────────

function ReleaseReadinessPanel({
  readiness,
  reviewer,
  onReviewerChange,
  decisionNotes,
  onDecisionNotesChange,
  onDecision,
}: {
  readiness: ReleaseReadiness;
  reviewer: string;
  onReviewerChange: (value: string) => void;
  decisionNotes: string;
  onDecisionNotesChange: (value: string) => void;
  onDecision: (decision: 'Approved' | 'Blocked') => void;
}) {
  const finalDecision = readiness.release_decision?.decision ?? 'Not signed off'
  return (
    <div className="card readiness-card">
      <div>
        <div className="card-title">Release Readiness</div>
        <div className="readiness-score">
          <span>{readiness.score}</span>
          <small>/100</small>
        </div>
        <div className={`release-status status-${readiness.recommended_status.toLowerCase()}`}>
          Recommended: {readiness.recommended_status}
        </div>
      </div>

      <div className="readiness-metrics">
        <div><strong>{readiness.issue_count}</strong><span>Total Issues</span></div>
        <div><strong>{readiness.reviewed_count}</strong><span>Human Reviewed</span></div>
        <div><strong>{readiness.pending_review_count}</strong><span>Pending Review</span></div>
        <div><strong>{finalDecision}</strong><span>Final Decision</span></div>
      </div>

      <div className="signoff-panel">
        <input value={reviewer} onChange={event => onReviewerChange(event.target.value)} placeholder="Reviewer name" />
        <input value={decisionNotes} onChange={event => onDecisionNotesChange(event.target.value)} placeholder="Release sign-off notes" />
        <div style={{ display: 'flex', gap: 8 }}>
          <button className="btn btn-ghost" onClick={() => onDecision('Blocked')}>Block Release</button>
          <button className="btn btn-primary" onClick={() => onDecision('Approved')}>Approve Release</button>
        </div>
      </div>

      {readiness.blockers.length > 0 && (
        <div className="blocker-list">
          {readiness.blockers.map((blocker, index) => <span key={index}>{blocker}</span>)}
        </div>
      )}
    </div>
  )
}

function PageDetail({
  page,
  onScreenshot,
  reviews,
  onReview,
}: {
  page: PageReport;
  onScreenshot: (src: string) => void;
  reviews: Record<string, IssueReview>;
  onReview: (issue: Issue, status: IssueReview['status'], notes: string) => void;
}) {
  return (
    <div className="report-grid">
      {/* Header */}
      <div className="card">
        <div className="card-title">Page Overview</div>
        <div style={{ marginBottom: 8 }}>
          <span style={{ color: 'var(--text-muted)', fontSize: 12, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.5px' }}>URL</span><br />
          <a href={page.url} target="_blank" rel="noreferrer" style={{ color: 'var(--accent)', fontSize: 13 }}>{page.url}</a>
        </div>
        {page.title && (
          <div>
            <span style={{ color: 'var(--text-muted)', fontSize: 12, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.5px' }}>Title</span><br />
            <span style={{ fontSize: 14 }}>{page.title}</span>
          </div>
        )}
      </div>

      {/* Metrics */}
      <MetricsGrid counts={page.counts} />

      {/* Screenshot + Issues side by side */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 2fr', gap: 20 }}>
        {page.screenshot && (
          <div className="card" style={{ padding: 12 }}>
            <div className="card-title">Screenshot</div>
            <img
              src={screenshotUrl(page.screenshot)}
              alt="Page screenshot"
              className="screenshot-thumb"
              onClick={() => onScreenshot(screenshotUrl(page.screenshot))}
            />
            <p style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 8, textAlign: 'center' }}>
              Click to enlarge
            </p>
          </div>
        )}
        <div className="card">
          <div className="card-title">Issues ({page.issues.length})</div>
          <IssuesList issues={page.issues} reviews={reviews} onReview={onReview} />
        </div>
      </div>

      {/* Broken Links */}
      {page.checked_links.length > 0 && (
        <div className="card">
          <div className="card-title">Checked Links ({page.checked_links.length})</div>
          <table className="issues-table">
            <thead>
              <tr><th>Status</th><th>HTTP</th><th>URL</th></tr>
            </thead>
            <tbody>
              {page.checked_links.map((link, i) => (
                <tr key={i}>
                  <td>
                    <span className={`severity-badge ${link.ok ? 'badge-low' : 'badge-high'}`}>
                      {link.ok ? 'OK' : 'FAILED'}
                    </span>
                  </td>
                  <td style={{ color: link.ok ? 'var(--success)' : 'var(--danger)', fontFamily: 'var(--font-mono)', fontSize: 12 }}>
                    {link.status ?? 'ERR'}
                  </td>
                  <td>
                    <a href={link.url} target="_blank" rel="noreferrer" style={{ color: 'var(--accent)', fontSize: 12 }}>
                      {link.url}
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function ScreenshotModal({ src, onClose }: { src: string; onClose: () => void }) {
  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-box" onClick={e => e.stopPropagation()}>
        <button className="modal-close" onClick={onClose}>✕</button>
        <img src={src} alt="Screenshot full size" style={{ maxWidth: '80vw', maxHeight: '80vh', borderRadius: 8 }} />
      </div>
    </div>
  )
}

// ── AI Test Cases Generator & Markdown Parser ───────────────────────────────

function AiTestCasesTab({ scanId }: { scanId: string }) {
  const [ktFiles, setKtFiles] = useState<KtFile[]>([])
  const [selectedFiles, setSelectedFiles] = useState<string[]>([])
  const [generating, setGenerating] = useState(false)
  const [testCases, setTestCases] = useState<string>('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    loadFiles()
  }, [])

  async function loadFiles() {
    try {
      const list = await listKtFiles()
      setKtFiles(list)
    } catch {
      setError('Could not fetch Knowledge Base documents.')
    }
  }

  function toggleFile(name: string) {
    setSelectedFiles(prev =>
      prev.includes(name) ? prev.filter(f => f !== name) : [...prev, name]
    )
  }

  async function handleGenerate() {
    setGenerating(true)
    setError(null)
    setTestCases('')
    try {
      const response = await generateTestCases(scanId, selectedFiles)
      setTestCases(response.test_cases)
    } catch (err: any) {
      setError(err.message || 'An error occurred during test case generation. Make sure GEMINI_API_KEY is configured in your .env file.')
    } finally {
      setGenerating(false)
    }
  }

  return (
    <div className="animate-in">
      <div className="card" style={{ marginBottom: 20 }}>
        <h3 style={{ color: 'var(--text-primary)', marginBottom: 8, fontSize: 16 }}>
          ✨ AI-Powered QA Test Case Generator
        </h3>
        <p style={{ color: 'var(--text-secondary)', fontSize: 13.5, marginBottom: 16 }}>
          Select reference documents from your Knowledge Base to act as the context for generating customized test scenarios.
          If no documents are selected, Gemini will generate test cases based solely on the website structure and issues found.
        </p>

        {error && (
          <div className="error-banner" style={{ marginBottom: 16 }}>
            <span>⚠️ {error}</span>
          </div>
        )}

        <div style={{ marginBottom: 20 }}>
          <h4 style={{ fontSize: 12, fontWeight: 600, textTransform: 'uppercase', color: 'var(--text-muted)', letterSpacing: '0.5px', marginBottom: 10 }}>
            Select Context Documents ({selectedFiles.length} selected)
          </h4>

          {ktFiles.length === 0 ? (
            <div style={{ padding: '16px', background: 'rgba(255,255,255,0.02)', border: '1px dashed var(--border)', borderRadius: '8px', color: 'var(--text-muted)', fontSize: 13 }}>
              No documents in Knowledge Base. Go to the <span style={{ color: 'var(--accent)' }}>Knowledge Base</span> tab in the sidebar to upload files first.
            </div>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: 10 }}>
              {ktFiles.map(file => (
                <label
                  key={file.name}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 10,
                    padding: '10px 14px',
                    background: selectedFiles.includes(file.name) ? 'var(--accent-dim)' : 'rgba(255,255,255,0.03)',
                    border: '1px solid',
                    borderColor: selectedFiles.includes(file.name) ? 'var(--accent)' : 'var(--border)',
                    borderRadius: '8px',
                    cursor: 'pointer',
                    fontSize: 13,
                    transition: 'all 0.15s ease',
                    userSelect: 'none'
                  }}
                >
                  <input
                    type="checkbox"
                    checked={selectedFiles.includes(file.name)}
                    onChange={() => toggleFile(file.name)}
                    style={{
                      accentColor: 'var(--accent)',
                      width: 16,
                      height: 16,
                      cursor: 'pointer'
                    }}
                  />
                  <div style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    <div style={{ fontWeight: 500, color: selectedFiles.includes(file.name) ? 'var(--accent)' : 'var(--text-primary)' }}>{file.name}</div>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>{(file.size / 1024).toFixed(1)} KB</div>
                  </div>
                </label>
              ))}
            </div>
          )}
        </div>

        <button
          className="btn btn-primary"
          onClick={handleGenerate}
          disabled={generating}
          style={{ width: '100%', justifyContent: 'center', padding: '12px' }}
        >
          {generating ? (
            <>
              <span className="dot" style={{ width: 8, height: 8 }} />
              Analyzing with Google Gemini…
            </>
          ) : (
            <>
              🪄 Generate Manual, BDD & Playwright Test Cases
            </>
          )}
        </button>
      </div>

      {generating && (
        <div className="card" style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', padding: '40px 20px', color: 'var(--text-muted)' }}>
          <div style={{ fontSize: '32px', marginBottom: '16px', animation: 'spin 1.5s linear infinite' }}>🪄</div>
          <h3 style={{ color: 'var(--text-primary)', marginBottom: '8px' }}>Generating QA Assets</h3>
          <p style={{ fontSize: '13.5px', textAlign: 'center', maxWidth: '400px' }}>
            Gemini is analyzing the site structure, identified issues, and selected knowledge base documents to write manual scripts, BDD specifications, and Playwright code. This may take up to 15 seconds...
          </p>
        </div>
      )}

      {testCases && (
        <div className="card animate-in">
          <div className="card-title" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span>Generated Test Cases</span>
            <button
              onClick={() => {
                navigator.clipboard.writeText(testCases);
                alert('Copied all test cases to clipboard!');
              }}
              style={{ background: 'transparent', border: 'none', color: 'var(--accent)', cursor: 'pointer', fontSize: 13, display: 'flex', alignItems: 'center', gap: 6 }}
            >
              📋 Copy Markdown
            </button>
          </div>
          <BeautifulMarkdown md={testCases} />
        </div>
      )}
    </div>
  )
}

import { approveHeal, listJourneys } from '../api/client'
import type { Journey } from '../types'

function AgentRunnerTab({ scanId, onScreenshot, reviewer, onHealApproved }: { scanId: string; onScreenshot: (src: string) => void; reviewer: string; onHealApproved: (r: ReleaseReadiness) => void }) {
  const [personas, setPersonas] = useState<VaultPersona[]>([])
  const [selectedPersona, setSelectedPersona] = useState('')
  const [customJourneys, setCustomJourneys] = useState<Journey[]>([])
  const [selectedJourney, setSelectedJourney] = useState('')
  const [running, setRunning] = useState(false)
  const [steps, setSteps] = useState<AgentStep[]>([])
  const [journeys, setJourneys] = useState<AgentJourney[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    listVaultPersonas()
      .then(setPersonas)
      .catch(() => setError('Could not load vault personas.'))
    
    listJourneys()
      .then(setCustomJourneys)
      .catch(() => {})
  }, [])

  async function handleRun() {
    setRunning(true)
    setError(null)
    setSteps([])
    setJourneys([])

    try {
      const response = await runAgent(scanId, selectedPersona || null, selectedJourney || null)
      const ws = createWebSocket(response.agent_run_id)
      let completed = false

      ws.onmessage = event => {
        const msg: WsMessage = JSON.parse(event.data)
        if (msg.type === 'init') {
          if (msg.agent_steps?.length) setSteps(msg.agent_steps)
          const agentResult = msg.result as unknown as { journeys?: AgentJourney[] } | null
          if (agentResult?.journeys) setJourneys(agentResult.journeys)
          if (msg.status === 'done' || msg.status === 'error') {
            completed = true
            setRunning(false)
            ws.close()
          }
        }
        const agentStatus = (msg as unknown as { status?: AgentStep['status'] }).status
        if (msg.type === 'agent_step' && msg.action && agentStatus) {
          setSteps(prev => [
            ...prev,
            {
              action: msg.action!,
              status: agentStatus,
              detail: msg.detail ?? '',
              screenshot: msg.screenshot ?? '',
              healed_selector: msg.healed_selector ?? '',
              ts: msg.ts ?? '',
            },
          ])
        }
        if (msg.type === 'agent_done') {
          completed = true
          setJourneys(msg.journeys ?? [])
          setRunning(false)
          ws.close()
        }
        if (msg.type === 'agent_error') {
          completed = true
          setError(msg.error ?? 'Agent run failed.')
          setRunning(false)
          ws.close()
        }
      }

      async function recoverFinalState() {
        try {
          const detail = await getScan(response.agent_run_id)
          const agentResult = detail.result as unknown as { journeys?: AgentJourney[] } | null
          const savedSteps = (detail as unknown as { agent_steps?: AgentStep[] }).agent_steps ?? []
          if (savedSteps.length) setSteps(savedSteps)
          if (agentResult?.journeys) setJourneys(agentResult.journeys)
          if (detail.status === 'error') setError(detail.error ?? 'Agent run failed.')
        } catch {
          setError('Agent stream disconnected.')
        } finally {
          setRunning(false)
        }
      }

      ws.onerror = () => {
        if (!completed) recoverFinalState()
      }

      ws.onclose = () => {
        if (!completed) recoverFinalState()
      }
    } catch (err: any) {
      setError(err.message || 'Could not start agent run.')
      setRunning(false)
    }
  }

  const visibleSteps = steps.length > 0 ? steps : journeys.flatMap(journey => journey.steps)

  return (
    <div className="animate-in">
      {error && <div className="error-banner">{error}</div>}

      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-title">E2E Agent Runner</div>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 12, alignItems: 'end' }}>
          <div className="field">
            <label>Credential Persona</label>
            <select
              value={selectedPersona}
              onChange={event => setSelectedPersona(event.target.value)}
              style={{
                background: 'rgba(255,255,255,0.05)',
                border: '1px solid var(--border)',
                borderRadius: 'var(--radius-sm)',
                color: 'var(--text-primary)',
                padding: '10px 14px',
                fontSize: 14,
              }}
            >
              <option value="">No login persona</option>
              {personas.map(persona => (
                <option key={persona.name} value={persona.name}>
                  {persona.name} ({persona.role})
                </option>
              ))}
            </select>
          </div>
          
          <div className="field">
            <label>Custom Journey</label>
            <select
              value={selectedJourney}
              onChange={event => setSelectedJourney(event.target.value)}
              style={{
                background: 'rgba(255,255,255,0.05)',
                border: '1px solid var(--border)',
                borderRadius: 'var(--radius-sm)',
                color: 'var(--text-primary)',
                padding: '10px 14px',
                fontSize: 14,
              }}
            >
              <option value="">No custom journey</option>
              {customJourneys.map(j => (
                <option key={j.id} value={j.id}>{j.name}</option>
              ))}
            </select>
          </div>

          <button className="btn btn-primary" onClick={handleRun} disabled={running}>
            {running ? 'Running...' : 'Run E2E Agent'}
          </button>
        </div>
      </div>

      <div className="card">
        <div className="card-title">Live Steps ({visibleSteps.length})</div>
        {visibleSteps.length === 0 ? (
          <div className="empty-state">
            <p>Run the agent to stream journey steps here.</p>
          </div>
        ) : (
          <table className="issues-table">
            <thead>
              <tr>
                <th>Status</th>
                <th>Action</th>
                <th>Detail</th>
                <th>Screenshot</th>
              </tr>
            </thead>
            <tbody>
              {visibleSteps.map((step, index) => (
                <tr key={`${step.action}-${index}`}>
                  <td>
                    <span className={`severity-badge ${
                      step.status === 'fail' ? 'badge-high' :
                      step.status === 'healed' ? 'badge-medium' : 'badge-low'
                    }`}>
                      {step.status}
                    </span>
                  </td>
                  <td>{step.action}</td>
                  <td>
                    <div>{step.detail}</div>
                    {step.healed_selector && (
                      <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginTop: 4 }}>
                        <code className="selector">Healed: {step.healed_selector}</code>
                        {step.status === 'healed' && (
                          <button 
                            className="btn btn-primary" 
                            style={{ padding: '2px 8px', fontSize: 11 }}
                            onClick={async () => {
                              try {
                                const r = await approveHeal(scanId, { selector: step.healed_selector, reviewer });
                                onHealApproved(r);
                                alert('Heal approved and logged to audit trail.');
                              } catch (e: any) {
                                alert(e.message);
                              }
                            }}
                          >
                            Approve Fix
                          </button>
                        )}
                      </div>
                    )}
                  </td>
                  <td>
                    {step.screenshot ? (
                      <button className="btn btn-ghost" onClick={() => onScreenshot(screenshotUrl(step.screenshot))}>
                        View
                      </button>
                    ) : (
                      <span style={{ color: 'var(--text-muted)' }}>-</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}

interface CodeBlock {
  type: 'code';
  language: string;
  code: string;
}

interface TableBlock {
  type: 'table';
  headers: string[];
  rows: string[][];
}

interface TextBlock {
  type: 'text' | 'heading1' | 'heading2' | 'heading3' | 'list_item';
  content: string;
}

type ParsedBlock = CodeBlock | TableBlock | TextBlock;

function parseMarkdown(md: string): ParsedBlock[] {
  const lines = md.split('\n');
  const blocks: ParsedBlock[] = [];
  
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    
    // Code block
    if (line.trim().startsWith('```')) {
      const lang = line.trim().slice(3).trim();
      let code = '';
      i++;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        code += lines[i] + '\n';
        i++;
      }
      blocks.push({ type: 'code', language: lang, code: code.trim() });
      i++;
      continue;
    }
    
    // Table block
    if (line.trim().startsWith('|') && lines[i+1]?.trim().startsWith('|') && lines[i+1]?.includes('-')) {
      // Parse header row
      const headers = line.split('|').map(s => s.trim()).filter((_, idx, arr) => idx > 0 && idx < arr.length - 1);
      // Skip delimiter row
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        const row = lines[i].split('|').map(s => s.trim()).filter((_, idx, arr) => idx > 0 && idx < arr.length - 1);
        rows.push(row);
        i++;
      }
      blocks.push({ type: 'table', headers, rows });
      continue;
    }
    
    // Headings
    if (line.startsWith('# ')) {
      blocks.push({ type: 'heading1', content: line.slice(2).trim() });
      i++;
      continue;
    }
    if (line.startsWith('## ')) {
      blocks.push({ type: 'heading2', content: line.slice(3).trim() });
      i++;
      continue;
    }
    if (line.startsWith('### ')) {
      blocks.push({ type: 'heading3', content: line.slice(4).trim() });
      i++;
      continue;
    }
    
    // List item
    const listMatch = line.match(/^(\s*)([-*]|\d+\.)\s+(.*)/);
    if (listMatch) {
      blocks.push({ type: 'list_item', content: line.trim() });
      i++;
      continue;
    }
    
    // Plain line or blank
    if (line.trim() !== '') {
      blocks.push({ type: 'text', content: line.trim() });
    }
    i++;
  }
  
  return blocks;
}

function parseInlineStyles(text: string) {
  let html = text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
    
  // Convert escaped <br> tags back to real line breaks
  html = html.replace(/&lt;br\s*\/?&gt;/gi, '<br />');
    
  html = html
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/`(.*?)`/g, '<code class="inline-code">$1</code>');
    
  return <span dangerouslySetInnerHTML={{ __html: html }} />;
}

function BeautifulMarkdown({ md }: { md: string }) {
  const blocks = parseMarkdown(md);
  
  return (
    <div className="markdown-body">
      {blocks.map((block, idx) => {
        if (block.type === 'heading1') {
          return <h1 key={idx}>{parseInlineStyles(block.content)}</h1>;
        }
        if (block.type === 'heading2') {
          return <h2 key={idx}>{parseInlineStyles(block.content)}</h2>;
        }
        if (block.type === 'heading3') {
          return <h3 key={idx}>{parseInlineStyles(block.content)}</h3>;
        }
        if (block.type === 'code') {
          return (
            <div key={idx} className="code-container">
              <div className="code-header">
                <span>{block.language || 'code'}</span>
                <button 
                  onClick={() => {
                    navigator.clipboard.writeText(block.code);
                    alert('Copied code to clipboard!');
                  }}
                >
                  📋 Copy Code
                </button>
              </div>
              <pre>
                <code>{block.code}</code>
              </pre>
            </div>
          );
        }
        if (block.type === 'table') {
          return (
            <div key={idx} style={{ overflowX: 'auto', marginTop: '12px', marginBottom: '16px' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', border: '1px solid var(--border)' }}>
                <thead>
                  <tr style={{ background: 'rgba(255,255,255,0.03)', borderBottom: '1px solid var(--border)' }}>
                    {block.headers.map((h, i) => (
                      <th key={i} style={{ padding: '10px 12px', fontWeight: 600, fontSize: '13px', textAlign: 'left' }}>{parseInlineStyles(h)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {block.rows.map((row, rIdx) => (
                    <tr key={rIdx} style={{ borderBottom: '1px solid var(--border)' }}>
                      {row.map((cell, cIdx) => (
                        <td key={cIdx} style={{ padding: '10px 12px', fontSize: '13px' }}>{parseInlineStyles(cell)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        if (block.type === 'list_item') {
          const content = block.content.replace(/^[-*\d+\.]\s+/, '');
          return (
            <div key={idx} style={{ display: 'flex', gap: '8px', paddingLeft: '16px', marginBottom: '6px', fontSize: '14px' }}>
              <span style={{ color: 'var(--accent)' }}>•</span>
              <div style={{ flex: 1 }}>{parseInlineStyles(content)}</div>
            </div>
          );
        }
        return (
          <p key={idx}>
            {parseInlineStyles(block.content)}
          </p>
        );
      })}
    </div>
  );
}
