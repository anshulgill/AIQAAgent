// API client for ReleaseProof AI backend
import type { ReleaseReadiness, ScanConfig, ScanDetail, ScanSummary } from '../types';

const BASE = import.meta.env.VITE_API_BASE ?? 'http://localhost:8001';

export async function startScan(config: ScanConfig): Promise<{ scan_id: string }> {
  const res = await fetch(`${BASE}/api/scan`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  });
  if (!res.ok) throw new Error(`Failed to start scan: ${res.statusText}`);
  return res.json();
}

export async function listScans(): Promise<ScanSummary[]> {
  const res = await fetch(`${BASE}/api/scans`);
  if (!res.ok) throw new Error(`Failed to list scans: ${res.statusText}`);
  return res.json();
}

export async function getScan(scanId: string): Promise<ScanDetail> {
  const res = await fetch(`${BASE}/api/scan/${scanId}`);
  if (!res.ok) throw new Error(`Failed to get scan: ${res.statusText}`);
  return res.json();
}

export async function deleteScan(scanId: string): Promise<void> {
  const res = await fetch(`${BASE}/api/scan/${scanId}`, { method: 'DELETE' });
  if (!res.ok) throw new Error(`Failed to delete scan: ${res.statusText}`);
}

export function createWebSocket(scanId: string): WebSocket {
  const wsBase = BASE.replace(/^http/, 'ws');
  return new WebSocket(`${wsBase}/ws/scan/${scanId}`);
}

export function screenshotUrl(path: string): string {
  // path is like /api/scan/{id}/screenshot/{filename}
  return `${BASE}${path}`;
}

export async function uploadKtFile(file: File): Promise<import('../types').KtFile> {
  const formData = new FormData();
  formData.append('file', file);

  const res = await fetch(`${BASE}/api/kt/upload`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) throw new Error(`Failed to upload file: ${res.statusText}`);
  return res.json();
}

export async function listKtFiles(): Promise<import('../types').KtFile[]> {
  const res = await fetch(`${BASE}/api/kt/files`);
  if (!res.ok) throw new Error(`Failed to list KT files: ${res.statusText}`);
  return res.json();
}

export async function deleteKtFile(filename: string): Promise<void> {
  const res = await fetch(`${BASE}/api/kt/files/${filename}`, {
    method: 'DELETE',
  });
  if (!res.ok) throw new Error(`Failed to delete KT file: ${res.statusText}`);
}

export async function generateTestCases(scanId: string, ktFiles: string[]): Promise<import('../types').TestCaseResponse> {
  const res = await fetch(`${BASE}/api/scan/${scanId}/generate-test-cases`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ kt_files: ktFiles }),
  });
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || `Failed to generate test cases: ${res.statusText}`);
  }
  return res.json();
}

// ── Vault API ────────────────────────────────────────────────────────────────

export async function listVaultPersonas(): Promise<import('../types').VaultPersona[]> {
  const res = await fetch(`${BASE}/api/vault/personas`);
  if (!res.ok) throw new Error(`Failed to list vault personas: ${res.statusText}`);
  return res.json();
}

export async function addVaultPersona(data: {
  name: string;
  username: string;
  password: string;
  login_url: string;
  role: string;
}): Promise<import('../types').VaultPersona> {
  const res = await fetch(`${BASE}/api/vault/personas`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to add persona: ${res.statusText}`);
  }
  return res.json();
}

export async function deleteVaultPersona(name: string): Promise<void> {
  const res = await fetch(`${BASE}/api/vault/personas/${encodeURIComponent(name)}`, {
    method: 'DELETE',
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to delete persona: ${res.statusText}`);
  }
}

// ── Journeys API ─────────────────────────────────────────────────────────────

export async function listJourneys(): Promise<import('../types').Journey[]> {
  const res = await fetch(`${BASE}/api/journeys`);
  if (!res.ok) throw new Error(`Failed to list journeys: ${res.statusText}`);
  return res.json();
}

export async function createJourney(data: { name: string; steps: import('../types').JourneyStep[] }): Promise<import('../types').Journey> {
  const res = await fetch(`${BASE}/api/journeys`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to create journey: ${res.statusText}`);
  }
  return res.json();
}

export async function deleteJourney(journeyId: string): Promise<void> {
  const res = await fetch(`${BASE}/api/journeys/${encodeURIComponent(journeyId)}`, {
    method: 'DELETE',
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to delete journey: ${res.statusText}`);
  }
}

// ── Report Download helpers ──────────────────────────────────────────────────

export function downloadReportJson(scanId: string): void {
  window.open(`${BASE}/api/scan/${scanId}/download/json`, '_blank');
}

export function downloadReportHtml(scanId: string): void {
  window.open(`${BASE}/api/scan/${scanId}/download/html`, '_blank');
}

// ── Agent Runner API ─────────────────────────────────────────────────────────

export async function runAgent(scanId: string, personaName: string | null, journeyId: string | null = null): Promise<{ agent_run_id: string; status: string }> {
  const res = await fetch(`${BASE}/api/scan/${scanId}/run-agent`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ persona_name: personaName, journey_id: journeyId }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to start agent: ${res.statusText}`);
  }
  return res.json();
}

export async function getReleaseReview(scanId: string): Promise<ReleaseReadiness> {
  const res = await fetch(`${BASE}/api/scan/${scanId}/release-review`);
  if (!res.ok) throw new Error(`Failed to get release review: ${res.statusText}`);
  return res.json();
}

export async function reviewIssue(scanId: string, data: {
  issue_key: string;
  status: string;
  reviewer: string;
  notes: string;
}): Promise<ReleaseReadiness> {
  const res = await fetch(`${BASE}/api/scan/${scanId}/issue-review`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to review issue: ${res.statusText}`);
  }
  return res.json();
}

export async function decideRelease(scanId: string, data: {
  decision: 'Approved' | 'Blocked';
  reviewer: string;
  notes: string;
}): Promise<ReleaseReadiness> {
  const res = await fetch(`${BASE}/api/scan/${scanId}/release-decision`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to save release decision: ${res.statusText}`);
  }
  return res.json();
}

export async function approveHeal(scanId: string, data: {
  selector: string;
  reviewer: string;
}): Promise<ReleaseReadiness> {
  const res = await fetch(`${BASE}/api/scan/${scanId}/approve-heal`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to approve heal: ${res.statusText}`);
  }
  return res.json();
}
