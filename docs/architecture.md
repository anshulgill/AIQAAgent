# ReleaseProof AI — Architecture & Design

## Overview
ReleaseProof AI is a human-governed Quality Assurance platform. It wraps AI-powered testing agents inside a strict governance and audit layer to ensure that releases are safe, verified, and officially signed off by a human.

## Agentic Architecture

The system is composed of several specialized agents working in tandem:

### 1. Browser Scout Agent (Crawler)
- **Role:** Maps the surface area of the application.
- **Capabilities:** Discovers linked pages, bypasses duplicate paths, and builds a comprehensive map of the app's public state.

### 2. Issue Enrichment Agent (Scanner)
- **Role:** Audits individual pages for structural, accessibility, and functional defects.
- **Capabilities:** Evaluates DOM elements, cross-references with WCAG guidelines, and captures console/network errors. Outputs *actionable* human-readable issues rather than raw technical rules.

### 3. Credentialed E2E Runner Agent
- **Role:** Simulates real user behavior.
- **Capabilities:** Pulls secure credentials from the Vault, executes multi-step login flows, and performs target actions (e.g., search, checkout). Integrates the **Self-Healing Locator Agent** to automatically fix broken Playwright selectors via DOM context analysis using LLMs.

### 4. Report & Evidence Agent
- **Role:** Compiles the final Evidence Pack.
- **Capabilities:** Generates the 0-100 Release Readiness Score based on critical blockers and human reviews. Produces downloadable HTML and JSON reports.

## Human Governance Workflow

ReleaseProof AI enforces a strict pipeline to prevent AI hallucinations from polluting the release decision:

1. **Scan Execution:** The user configures a target URL and triggers the Scout/Enrichment agents.
2. **E2E Verification:** The user triggers the E2E Runner Agent with a specific Vault Persona to verify authenticated flows.
3. **Issue Review:** A human reviewer inspects the generated issues and marks them as `Accepted`, `False Positive`, `Waived`, or `Fixed`.
4. **Self-Healing Approval:** Any DOM locators healed by the AI must be explicitly approved by the human reviewer.
5. **Release Decision:** The system calculates the Readiness Score. The human reviewer provides final sign-off (`Approved` or `Blocked`), which is permanently logged in the audit trail.

## Database & Storage Design
- **Scans:** In-memory tracking of active scans (`app.py:scans`).
- **Evidence Packs:** JSON artifacts stored in `reports/` (e.g., `{scan_id}.json`).
- **Governance Reviews:** JSON artifacts stored in `reviews/` tracking the audit trail (e.g., `{scan_id}.json`).
- **Vault:** Encrypted JSON file (`vault/personas.json`) using Fernet symmetric encryption.
- **Journey Templates:** JSON artifacts stored in `journeys/` for custom user flows.

## QA Test Plan for the Platform
To verify the ReleaseProof AI platform itself, we execute:
- **Scan Validation:** Run against known vulnerable sites (e.g., intentionally broken accessibility pages) and verify all issues are caught.
- **Auth Validation:** Configure a mock persona and verify the E2E agent can successfully log in and reach a protected dashboard.
- **Audit Validation:** Perform a scan, review an issue, block a release, download the JSON, and verify the `audit_events` array accurately reflects the chronological actions.
