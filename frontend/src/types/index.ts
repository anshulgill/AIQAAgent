// Shared TypeScript types for ReleaseProof AI

export type ScanStatus = 'queued' | 'running' | 'done' | 'error';
export type Severity = 'high' | 'medium' | 'low';

export interface ScanConfig {
  url: string;
  crawl: boolean;
  max_pages: number;
  check_links: boolean;
  max_links: number;
}

export interface Issue {
  severity: Severity;
  category: string;
  message: string;
  selector: string;
  evidence: Record<string, unknown>;
  element?: string;
  impact?: string;
  suggested_fix?: string;
  page_url?: string;
  issue_key?: string;
}

export interface IssueReview {
  issue_key: string;
  status: 'Open' | 'Accepted' | 'False Positive' | 'Fixed' | 'Waived';
  reviewer: string;
  notes: string;
  reviewed_at: string;
}

export interface ReleaseDecision {
  decision: 'Approved' | 'Blocked';
  reviewer: string;
  notes: string;
  decided_at: string;
}

export interface AuditEvent {
  type: string;
  message: string;
  ts: string;
  reviewer?: string;
  notes?: string;
}

export interface ReleaseReadiness {
  score: number;
  recommended_status: 'Approved' | 'Blocked';
  blockers: string[];
  open_counts: Record<Severity, number>;
  issue_count: number;
  reviewed_count: number;
  pending_review_count: number;
  release_decision: ReleaseDecision | null;
  issue_reviews: Record<string, IssueReview>;
  audit_events: AuditEvent[];
}

export interface PageCounts {
  buttons: number;
  inputs: number;
  links: number;
  images: number;
  issues: number;
}

export interface CheckedLink {
  url: string;
  status: number | null;
  ok: boolean;
  error?: string;
}

export interface PageReport {
  url: string;
  title: string;
  screenshot: string;
  counts: PageCounts;
  sample_buttons: string[];
  sample_links: string[];
  checked_links: CheckedLink[];
  issues: Issue[];
}

export interface CrawlTotals {
  pages: number;
  buttons: number;
  inputs: number;
  links: number;
  images: number;
  issues: number;
  checked_links: number;
}

export interface ScanResult {
  scanned_at: string;
  // Single page
  url?: string;
  title?: string;
  screenshot?: string;
  counts?: PageCounts;
  issues?: Issue[];
  checked_links?: CheckedLink[];
  // Crawl
  mode?: 'crawl';
  start_url?: string;
  totals?: CrawlTotals;
  pages?: PageReport[];
}

export interface LogEntry {
  type: 'log';
  level: 'info' | 'success' | 'warning' | 'error';
  text: string;
  ts: string;
}

export interface ScanSummary {
  id: string;
  status: ScanStatus;
  url: string;
  crawl: boolean;
  created_at: string;
}

export interface ScanDetail {
  id: string;
  status: ScanStatus;
  config: ScanConfig;
  created_at: string;
  result: ScanResult | null;
  error: string | null;
  logs: LogEntry[];
  release_readiness?: ReleaseReadiness;
}

export interface WsMessage {
  type: 'init' | 'log' | 'progress' | 'agent_step' | 'agent_done' | 'agent_error';
  status?: ScanStatus;
  logs?: LogEntry[];
  result?: ScanResult;
  level?: string;
  text?: string;
  ts?: string;
  pages_scanned?: number;
  current_url?: string;
  error?: string;
  action?: string;
  detail?: string;
  screenshot?: string;
  healed_selector?: string;
  journeys?: AgentJourney[];
  agent_steps?: AgentStep[];
  summary?: AgentResult['summary'];
}

export interface KtFile {
  name: string;
  size: number;
  uploaded_at: string;
}

export interface TestCaseResponse {
  test_cases: string;
}

export interface VaultPersona {
  name: string;
  role: string;
  username: string;
  login_url: string;
  encrypted_password: string; // always redacted from API
}

export interface JourneyStep {
  action: 'goto' | 'click' | 'fill' | 'wait';
  selector?: string;
  value?: string;
}

export interface Journey {
  id: string;
  name: string;
  steps: JourneyStep[];
  created_at: string;
}

export interface AgentStep {
  action: string;
  status: 'pass' | 'fail' | 'healed' | 'skip';
  detail: string;
  screenshot: string;
  healed_selector: string;
  ts: string;
}

export interface AgentJourney {
  name: string;
  steps: AgentStep[];
  passed: boolean;
}

export interface AgentResult {
  status: 'done' | 'error';
  target_url?: string;
  journeys: AgentJourney[];
  summary?: {
    total_journeys: number;
    passed: number;
    failed: number;
    all_passed: boolean;
  };
  error?: string;
}
