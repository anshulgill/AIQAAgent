"""
ReleaseProof AI — FastAPI Web Server
Serves REST APIs and WebSocket streams for the React dashboard.
"""
from __future__ import annotations

import asyncio
import html
import json
import threading
import uuid
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

import os
import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from crawler import crawl_site
from scanner import scan_page

# ─── Paths ───────────────────────────────────────────────────────────────────
SCREENSHOTS_DIR = Path("screenshots")
REPORTS_DIR = Path("reports")
UPLOADS_DIR = Path("uploads")
REVIEWS_DIR = Path("reviews")
SCREENSHOTS_DIR.mkdir(exist_ok=True)
REPORTS_DIR.mkdir(exist_ok=True)
UPLOADS_DIR.mkdir(exist_ok=True)
REVIEWS_DIR.mkdir(exist_ok=True)


# ─── In-memory scan store ─────────────────────────────────────────────────────
# scan_id -> {status, config, result, logs}
scans: dict[str, dict[str, Any]] = {}
# scan_id -> list of active WebSocket connections
ws_connections: dict[str, list[WebSocket]] = defaultdict(list)

# ─── App ──────────────────────────────────────────────────────────────────────
app = FastAPI(title="ReleaseProof AI API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173", "http://127.0.0.1:5173",
        "http://localhost:5174", "http://127.0.0.1:5174",
        "http://localhost:5175", "http://127.0.0.1:5175",
        "http://localhost:5176", "http://127.0.0.1:5176"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Request Models ───────────────────────────────────────────────────────────
class ScanRequest(BaseModel):
    url: str
    crawl: bool = False
    max_pages: int = 5
    check_links: bool = False
    max_links: int = 10


class TestCaseRequest(BaseModel):
    kt_files: list[str] = []


class VaultPersonaRequest(BaseModel):
    name: str
    username: str
    password: str
    login_url: str
    role: str = "generic"


class AgentRunRequest(BaseModel):
    persona_name: str | None = None
    journey_id: str | None = None


class IssueReviewRequest(BaseModel):
    issue_key: str
    status: str
    reviewer: str
    notes: str = ""


class ReleaseDecisionRequest(BaseModel):
    decision: str
    reviewer: str
    notes: str

class ApproveHealRequest(BaseModel):
    selector: str
    reviewer: str = ""



# ─── Helpers ─────────────────────────────────────────────────────────────────
async def broadcast(scan_id: str, message: dict) -> None:
    """Send a message to all WebSocket clients watching this scan."""
    dead = []
    for ws in ws_connections[scan_id]:
        try:
            await ws.send_json(message)
        except Exception:
            dead.append(ws)
    for ws in dead:
        ws_connections[scan_id].remove(ws)


def push_log(scan_id: str, text: str, level: str = "info") -> None:
    """Append a log line and notify WebSocket clients (thread-safe)."""
    entry = {"type": "log", "level": level, "text": text, "ts": datetime.now().isoformat(timespec="seconds")}
    scans[scan_id]["logs"].append(entry)
    asyncio.run_coroutine_threadsafe(broadcast(scan_id, entry), _loop)


def push_progress(scan_id: str, data: dict) -> None:
    """Push a progress update and notify WebSocket clients (thread-safe)."""
    msg = {"type": "progress", **data}
    asyncio.run_coroutine_threadsafe(broadcast(scan_id, msg), _loop)


def _review_path(scan_id: str) -> Path:
    return REVIEWS_DIR / f"{scan_id}.json"


def _load_review(scan_id: str) -> dict[str, Any]:
    path = _review_path(scan_id)
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"scan_id": scan_id, "issue_reviews": {}, "release_decision": None, "audit_events": []}


def _save_review(scan_id: str, review: dict[str, Any]) -> None:
    _review_path(scan_id).write_text(json.dumps(review, indent=2), encoding="utf-8")


def _issue_key(issue: dict[str, Any], page_url: str = "") -> str:
    basis = "|".join([
        page_url or issue.get("page_url", ""),
        issue.get("category", ""),
        issue.get("severity", ""),
        issue.get("element", ""),
        issue.get("message", ""),
    ])
    return str(uuid.uuid5(uuid.NAMESPACE_URL, basis))


def _scan_issues(result: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not result:
        return []
    if result.get("mode") == "crawl":
        issues: list[dict[str, Any]] = []
        for page_report in result.get("pages", []):
            page_url = page_report.get("url", "")
            for issue in page_report.get("issues", []):
                enriched = {**issue, "page_url": issue.get("page_url") or page_url}
                enriched["issue_key"] = _issue_key(enriched, page_url)
                issues.append(enriched)
        return issues

    page_url = result.get("url", "")
    issues = []
    for issue in result.get("issues", []):
        enriched = {**issue, "page_url": issue.get("page_url") or page_url}
        enriched["issue_key"] = _issue_key(enriched, page_url)
        issues.append(enriched)
    return issues


def _result_with_issue_keys(result: dict[str, Any] | None) -> dict[str, Any] | None:
    if not result:
        return None
    copied = json.loads(json.dumps(result))
    if copied.get("mode") == "crawl":
        for page_report in copied.get("pages", []):
            page_url = page_report.get("url", "")
            for issue in page_report.get("issues", []):
                issue["page_url"] = issue.get("page_url") or page_url
                issue["issue_key"] = _issue_key(issue, page_url)
        return copied

    page_url = copied.get("url", "")
    for issue in copied.get("issues", []):
        issue["page_url"] = issue.get("page_url") or page_url
        issue["issue_key"] = _issue_key(issue, page_url)
    return copied


def _release_readiness(scan_id: str) -> dict[str, Any]:
    scan = scans.get(scan_id)
    result = scan.get("result") if scan else None
    issues = _scan_issues(result)
    review = _load_review(scan_id)
    issue_reviews = review.get("issue_reviews", {})

    score = 100
    blockers: list[str] = []
    open_counts = {"high": 0, "medium": 0, "low": 0}
    reviewed_count = 0

    for issue in issues:
        decision = issue_reviews.get(issue["issue_key"], {})
        status = decision.get("status", "Open")
        if status != "Open":
            reviewed_count += 1
        if status in {"False Positive", "Waived", "Fixed"}:
            continue

        severity = issue.get("severity", "low")
        if severity in open_counts:
            open_counts[severity] += 1
        score -= {"high": 25, "medium": 10, "low": 4}.get(severity, 4)
        if severity == "high":
            blockers.append(issue.get("message", "High severity issue"))

    agent_summary = None
    for candidate in scans.values():
        if candidate.get("parent_scan_id") == scan_id and candidate.get("result"):
            agent_summary = candidate["result"].get("summary")
    if agent_summary and not agent_summary.get("all_passed", False):
        score -= 25
        blockers.append("Credentialed user journey failed")

    score = max(0, min(100, score))
    recommended_status = "Approved" if score >= 85 and not blockers and reviewed_count == len(issues) else "Blocked"
    if not issues and score >= 90:
        recommended_status = "Approved"

    return {
        "score": score,
        "recommended_status": recommended_status,
        "blockers": blockers[:5],
        "open_counts": open_counts,
        "issue_count": len(issues),
        "reviewed_count": reviewed_count,
        "pending_review_count": max(0, len(issues) - reviewed_count),
        "release_decision": review.get("release_decision"),
        "issue_reviews": issue_reviews,
        "audit_events": review.get("audit_events", []),
    }


# ─── Background scan worker ───────────────────────────────────────────────────
def _run_scan(scan_id: str, config: ScanRequest) -> None:
    from playwright.sync_api import sync_playwright

    scans[scan_id]["status"] = "running"
    push_log(scan_id, f"🚀 Starting scan for {config.url}")

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            if config.crawl:
                push_log(scan_id, f"🕷  Crawl mode — up to {config.max_pages} pages")

                # Monkey-patch crawl_site to emit progress
                crawl_report = _crawl_with_progress(
                    scan_id, browser, config.url,
                    check_links=config.check_links,
                    max_links=config.max_links,
                    max_pages=config.max_pages,
                )
                result = {
                    "scanned_at": datetime.now().isoformat(timespec="seconds"),
                    **crawl_report,
                }
                report_path = REPORTS_DIR / f"{scan_id}_crawl.json"
                report_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

            else:
                push_log(scan_id, "📄 Single-page scan mode")
                page = browser.new_page(viewport={"width": 1366, "height": 768})
                console_errors: list[dict] = []
                page.on(
                    "console",
                    lambda m: console_errors.append({"type": m.type, "text": m.text})
                    if m.type == "error" else None,
                )
                page.goto(config.url, wait_until="domcontentloaded", timeout=30000)
                push_log(scan_id, f"✅ Page loaded: {page.title()}")

                screenshot_path = SCREENSHOTS_DIR / f"{scan_id}_page.png"
                page.screenshot(path=str(screenshot_path), full_page=True)
                push_log(scan_id, "📸 Screenshot captured")

                scan_report = scan_page(
                    page, config.url,
                    check_links=config.check_links,
                    console_errors=console_errors,
                    max_links=config.max_links,
                )
                scan_report["screenshot"] = f"/api/scan/{scan_id}/screenshot/{screenshot_path.name}"
                page.close()

                result = {
                    "scanned_at": datetime.now().isoformat(timespec="seconds"),
                    **scan_report,
                }
                report_path = REPORTS_DIR / f"{scan_id}.json"
                report_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

            browser.close()

        scans[scan_id]["status"] = "done"
        scans[scan_id]["result"] = result
        scans[scan_id]["report_path"] = str(report_path)
        push_log(scan_id, "🏁 Scan complete!", level="success")
        push_progress(scan_id, {"status": "done", "result": result})

    except Exception as exc:
        scans[scan_id]["status"] = "error"
        scans[scan_id]["error"] = str(exc)
        push_log(scan_id, f"❌ Error: {exc}", level="error")
        push_progress(scan_id, {"status": "error", "error": str(exc)})


def _crawl_with_progress(scan_id: str, browser, start_url: str, **kwargs) -> dict:
    """Wrap crawl_site to emit per-page progress messages."""
    from urllib.parse import urldefrag, urljoin, urlparse
    from scanner import scan_page as _scan_page

    max_pages = kwargs.get("max_pages", 5)
    check_links = kwargs.get("check_links", False)
    max_links = kwargs.get("max_links", 10)

    pages_to_scan = [start_url]
    visited: set[str] = set()
    page_reports: list[dict] = []

    def same_site(base: str, candidate: str) -> bool:
        b = urlparse(base)
        c = urlparse(candidate)
        return c.scheme in {"http", "https"} and c.netloc == b.netloc

    while pages_to_scan and len(page_reports) < max_pages:
        current_url = pages_to_scan.pop(0)
        if current_url in visited:
            continue
        visited.add(current_url)

        push_log(scan_id, f"🔍 Scanning [{len(page_reports)+1}/{max_pages}]: {current_url}")
        push_progress(scan_id, {
            "status": "running",
            "pages_scanned": len(page_reports),
            "current_url": current_url,
        })

        page = browser.new_page(viewport={"width": 1366, "height": 768})
        console_errors: list[dict] = []
        page.on("console", lambda m: console_errors.append({"type": m.type, "text": m.text}) if m.type == "error" else None)

        try:
            page.goto(current_url, wait_until="domcontentloaded", timeout=30000)
            screenshot_path = SCREENSHOTS_DIR / f"{scan_id}_page_{len(page_reports)+1}.png"
            page.screenshot(path=str(screenshot_path), full_page=True)

            report = _scan_page(page, current_url, check_links=check_links, console_errors=console_errors, max_links=max_links)
            report["screenshot"] = f"/api/scan/{scan_id}/screenshot/{screenshot_path.name}"
            page_reports.append(report)
            push_log(scan_id, f"  ✔ {page.title()} — {report['counts']['issues']} issues")

            # Collect more links
            hrefs = page.locator("a").evaluate_all("elements => elements.map(e => e.href || '').filter(Boolean)")
            for href in hrefs:
                from urllib.parse import urldefrag
                normalized = urldefrag(urljoin(current_url, href)).url
                if same_site(start_url, normalized) and normalized not in visited and normalized not in pages_to_scan:
                    if len(page_reports) + len(pages_to_scan) < max_pages:
                        pages_to_scan.append(normalized)
        except Exception as error:
            push_log(scan_id, f"  ⚠ Failed: {error}", level="warning")
            page_reports.append({
                "url": current_url, "title": "", "screenshot": "",
                "counts": {"buttons": 0, "inputs": 0, "links": 0, "images": 0, "issues": 1},
                "sample_buttons": [], "sample_links": [], "checked_links": [],
                "issues": [{"severity": "high", "category": "page_load", "message": "Page failed to load.", "selector": "page.goto", "evidence": {"error": str(error)}}],
            })
        finally:
            page.close()

    totals = {
        "pages": len(page_reports),
        "buttons": sum(r["counts"]["buttons"] for r in page_reports),
        "inputs": sum(r["counts"]["inputs"] for r in page_reports),
        "links": sum(r["counts"]["links"] for r in page_reports),
        "images": sum(r["counts"]["images"] for r in page_reports),
        "issues": sum(r["counts"]["issues"] for r in page_reports),
        "checked_links": sum(len(r["checked_links"]) for r in page_reports),
    }
    return {"mode": "crawl", "start_url": start_url, "totals": totals, "pages": page_reports}


# ─── Routes ───────────────────────────────────────────────────────────────────

@app.get("/api/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}


@app.post("/api/scan")
async def start_scan(req: ScanRequest):
    scan_id = str(uuid.uuid4())
    scans[scan_id] = {
        "id": scan_id,
        "status": "queued",
        "config": req.model_dump(),
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "result": None,
        "error": None,
        "logs": [],
    }
    thread = threading.Thread(target=_run_scan, args=(scan_id, req), daemon=True)
    thread.start()
    return {"scan_id": scan_id, "status": "queued"}


@app.get("/api/scans")
async def list_scans():
    return [
        {
            "id": s["id"],
            "status": s["status"],
            "url": s["config"]["url"],
            "crawl": s["config"]["crawl"],
            "created_at": s["created_at"],
        }
        for s in reversed(list(scans.values()))
    ]


@app.get("/api/scan/{scan_id}")
async def get_scan(scan_id: str):
    if scan_id not in scans:
        raise HTTPException(status_code=404, detail="Scan not found")
    s = scans[scan_id]
    return {
        "id": s["id"],
        "status": s["status"],
        "config": s["config"],
        "created_at": s["created_at"],
        "result": _result_with_issue_keys(s["result"]),
        "error": s.get("error"),
        "logs": s["logs"],
        "agent_steps": s.get("agent_steps", []),
        "release_readiness": _release_readiness(scan_id),
    }


@app.get("/api/scan/{scan_id}/release-review")
async def get_release_review(scan_id: str):
    if scan_id not in scans:
        raise HTTPException(status_code=404, detail="Scan not found")
    return _release_readiness(scan_id)


@app.post("/api/scan/{scan_id}/issue-review")
async def review_issue(scan_id: str, req: IssueReviewRequest):
    if scan_id not in scans:
        raise HTTPException(status_code=404, detail="Scan not found")
    allowed = {"Open", "Accepted", "False Positive", "Fixed", "Waived"}
    if req.status not in allowed:
        raise HTTPException(status_code=400, detail=f"Status must be one of: {', '.join(sorted(allowed))}")
    if not req.reviewer.strip():
        raise HTTPException(status_code=400, detail="Reviewer is required")

    review = _load_review(scan_id)
    entry = {
        "issue_key": req.issue_key,
        "status": req.status,
        "reviewer": req.reviewer.strip(),
        "notes": req.notes.strip(),
        "reviewed_at": datetime.now().isoformat(timespec="seconds"),
    }
    review["issue_reviews"][req.issue_key] = entry
    review["audit_events"].append({
        "type": "issue_review",
        "message": f"{entry['reviewer']} marked issue {req.issue_key} as {req.status}",
        "ts": entry["reviewed_at"],
        "reviewer": entry["reviewer"],
        "notes": entry["notes"],
    })
    _save_review(scan_id, review)
    return _release_readiness(scan_id)


@app.post("/api/scan/{scan_id}/release-decision")
async def release_decision(scan_id: str, req: ReleaseDecisionRequest):
    if scan_id not in scans:
        raise HTTPException(status_code=404, detail="Scan not found")
    allowed = {"Approved", "Blocked"}
    if req.decision not in allowed:
        raise HTTPException(status_code=400, detail="Decision must be Approved or Blocked")
    if not req.reviewer.strip():
        raise HTTPException(status_code=400, detail="Reviewer is required")

    review = _load_review(scan_id)
    decision = {
        "decision": req.decision,
        "reviewer": req.reviewer.strip(),
        "notes": req.notes.strip(),
        "decided_at": datetime.now().isoformat(timespec="seconds"),
        "readiness": _release_readiness(scan_id),
    }
    review["release_decision"] = decision
    review["audit_events"].append({
        "type": "release_decision",
        "message": f"{decision['reviewer']} marked release as {req.decision}",
        "ts": decision["decided_at"],
        "reviewer": decision["reviewer"],
        "notes": decision["notes"],
    })
    _save_review(scan_id, review)
    return _release_readiness(scan_id)

@app.post("/api/scan/{scan_id}/approve-heal")
async def approve_heal(scan_id: str, req: ApproveHealRequest):
    if scan_id not in scans:
        raise HTTPException(status_code=404, detail="Scan not found")
    if not req.reviewer.strip():
        raise HTTPException(status_code=400, detail="Reviewer is required")

    review = _load_review(scan_id)
    review["audit_events"].append({
        "type": "heal_approved",
        "message": f"{req.reviewer} approved AI-healed locator: '{req.selector}'",
        "ts": datetime.now().isoformat(timespec="seconds"),
        "reviewer": req.reviewer.strip(),
        "notes": f"Selector: {req.selector}"
    })
    _save_review(scan_id, review)
    return _release_readiness(scan_id)


@app.delete("/api/scan/{scan_id}")
async def delete_scan(scan_id: str):
    if scan_id not in scans:
        raise HTTPException(status_code=404, detail="Scan not found")
    del scans[scan_id]
    return {"deleted": scan_id}


@app.get("/api/scan/{scan_id}/screenshot/{filename}")
async def get_screenshot(scan_id: str, filename: str):
    path = SCREENSHOTS_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Screenshot not found")
    return FileResponse(path, media_type="image/png")


# ─── KT Upload Routes ──────────────────────────────────────────────────────────

@app.post("/api/kt/upload")
async def upload_kt_file(file: UploadFile = File(...)):
    filename = Path(file.filename).name
    if not filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    
    file_path = UPLOADS_DIR / filename
    contents = await file.read()
    file_path.write_bytes(contents)
    
    return {
        "name": filename,
        "size": len(contents),
        "uploaded_at": datetime.now().isoformat(timespec="seconds")
    }


@app.get("/api/kt/files")
async def list_kt_files():
    files = []
    for f in UPLOADS_DIR.glob("*"):
        if f.is_file():
            stats = f.stat()
            files.append({
                "name": f.name,
                "size": stats.st_size,
                "uploaded_at": datetime.fromtimestamp(stats.st_mtime).isoformat(timespec="seconds")
            })
    return sorted(files, key=lambda x: x["uploaded_at"], reverse=True)


@app.delete("/api/kt/files/{filename}")
async def delete_kt_file(filename: str):
    clean_name = Path(filename).name
    file_path = UPLOADS_DIR / clean_name
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    file_path.unlink()
    return {"deleted": clean_name}


@app.post("/api/scan/{scan_id}/generate-test-cases")
async def generate_scan_test_cases(scan_id: str, req: TestCaseRequest):
    if scan_id not in scans:
        raise HTTPException(status_code=404, detail="Scan not found")
        
    scan_item = scans[scan_id]
    if scan_item["status"] != "done" or not scan_item.get("result"):
        raise HTTPException(status_code=400, detail="Scan is not complete yet")
        
    # Read KT files context
    kt_contents = []
    for filename in req.kt_files:
        clean_name = Path(filename).name
        file_path = UPLOADS_DIR / clean_name
        if file_path.exists() and file_path.is_file():
            try:
                content = file_path.read_text(encoding="utf-8")
                kt_contents.append((clean_name, content))
            except Exception:
                try:
                    content = file_path.read_text(encoding="latin-1")
                    kt_contents.append((clean_name, content))
                except Exception:
                    pass
                    
    # Generate test cases using Gemini
    try:
        from dotenv import load_dotenv
        load_dotenv(override=True)
        
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ValueError(
                "GEMINI_API_KEY environment variable is not configured. "
                "Please add GEMINI_API_KEY=your_key to a .env file in the backend root directory."
            )
            
        import google.generativeai as genai
        genai.configure(api_key=api_key)
        
        # Format prompts
        kt_context = ""
        if kt_contents:
            kt_context = "\n### Reference Knowledge Base / Business Logic Documents:\n"
            for name, content in kt_contents:
                kt_context += f"--- START FILE: {name} ---\n{content}\n--- END FILE: {name} ---\n\n"
                
        scan_data = scan_item["result"]
        scan_summary = f"URL Scanned: {scan_data.get('url', scan_data.get('start_url'))}\n"
        if scan_data.get("mode") == "crawl":
            scan_summary += f"Crawl Summary: {scan_data['totals']['pages']} pages crawled.\n"
            scan_summary += f"Totals: {scan_data['totals']['buttons']} buttons, {scan_data['totals']['inputs']} inputs, {scan_data['totals']['links']} links, {scan_data['totals']['images']} images, {scan_data['totals']['issues']} issues.\n"
            scan_summary += "\nDiscovered Pages & Issues:\n"
            for p in scan_data.get("pages", []):
                scan_summary += f"- Page: {p['url']} (Title: {p['title']})\n"
                scan_summary += f"  - Element counts: {p['counts']}\n"
                if p.get("issues"):
                    scan_summary += "  - Identified Issues:\n"
                    for issue in p["issues"]:
                        element = issue.get("element") or issue.get("page_url") or issue.get("category", "Issue")
                        fix = issue.get("suggested_fix", "Review and fix the affected page behavior.")
                        scan_summary += f"    * [{issue['severity'].upper()}] {element}: {issue['message']} Fix: {fix}\n"
        else:
            scan_summary += f"Page Title: {scan_data.get('title')}\n"
            scan_summary += f"Element counts: {scan_data.get('counts')}\n"
            if scan_data.get("issues"):
                scan_summary += "Identified Issues:\n"
                for issue in scan_data["issues"]:
                    element = issue.get("element") or issue.get("page_url") or issue.get("category", "Issue")
                    fix = issue.get("suggested_fix", "Review and fix the affected page behavior.")
                    scan_summary += f"- [{issue['severity'].upper()}] {element}: {issue['message']} Fix: {fix}\n"

        prompt = f"""You are an expert QA Automation Engineer. Generate QA test cases for the scanned website based on the structural audit (elements and issues found) and the business logic specified in the uploaded reference documents.

{kt_context}

### Website Audit Summary:
{scan_summary}

### Your Instructions:
Generate a detailed QA Test Case document with 3 main sections:
1. **Manual Test Scenarios**: A list of structured step-by-step manual test cases covering core functionalities, sanity checks (e.g. broken links, unlabelled buttons, console errors), and verifying business rules from the reference documents.
2. **Gherkin BDD Scenarios**: Write 3-5 high-priority Gherkin scenarios (Given-When-Then format) covering both happy paths and edge cases (especially based on the business rules).
3. **Playwright Automation Scripts**: Provide ready-to-run Playwright TypeScript scripts that automated QA engineers can use to test these scenarios, including proper handling or verification for the elements and issues reported.

Ensure the output is formatted in clean Markdown. Be precise, highly professional, and direct. Use appropriate headers, tables, and code blocks.
"""
        
        # Dynamically determine the best model name available with this API key
        model_name = "gemini-2.5-flash"
        try:
            available_models = [m.name for m in genai.list_models() if 'generateContent' in m.supported_generation_methods]
            available_names = [name.replace("models/", "") for name in available_models]
            
            preferred_models = [
                "gemini-3.5-flash",
                "gemini-2.5-flash",
                "gemini-2.0-flash",
                "gemini-1.5-flash",
                "gemini-flash-latest",
                "gemini-pro-latest"
            ]
            for pref in preferred_models:
                if pref in available_names:
                    model_name = pref
                    break
        except Exception:
            pass # Keep default
            
        model = genai.GenerativeModel(model_name)
        response = model.generate_content(prompt)
        test_cases = response.text
        
        return {"test_cases": test_cases}
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Gemini API Error: {str(e)}"
        )



# ─── Report Download Routes ───────────────────────────────────────────────────

@app.get("/api/scan/{scan_id}/download/json")
async def download_json(scan_id: str):
    """Download the full scan result as a JSON file."""
    if scan_id not in scans:
        raise HTTPException(status_code=404, detail="Scan not found")
    s = scans[scan_id]
    if s["status"] != "done" or not s.get("result"):
        raise HTTPException(status_code=400, detail="Scan not complete")

    payload = json.dumps({
        "product": "ReleaseProof AI",
        "scan_id": scan_id,
        "scan": _result_with_issue_keys(s["result"]),
        "release_readiness": _release_readiness(scan_id),
    }, indent=2, ensure_ascii=False)
    filename = f"releaseproof_evidence_{scan_id[:8]}.json"

    return StreamingResponse(
        iter([payload.encode("utf-8")]),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/scan/{scan_id}/download/html")
async def download_html(scan_id: str):
    """Download a self-contained HTML report for the scan."""
    if scan_id not in scans:
        raise HTTPException(status_code=404, detail="Scan not found")
    s = scans[scan_id]
    if s["status"] != "done" or not s.get("result"):
        raise HTTPException(status_code=400, detail="Scan not complete")

    result = _result_with_issue_keys(s["result"]) or {}
    readiness = _release_readiness(scan_id)
    issue_reviews = readiness.get("issue_reviews", {})
    url_scanned = result.get("url") or result.get("start_url", "(unknown)")
    scanned_at = result.get("scanned_at", "")
    is_crawl = result.get("mode") == "crawl"

    def severity_color(sev: str) -> str:
        return {"high": "#ef4444", "medium": "#f59e0b", "low": "#3b82f6"}.get(sev, "#888")

    def render_issues(issues: list) -> str:
        if not issues:
            return "<p style='color:#6b7280'>No issues found ✅</p>"
        def esc(value: Any) -> str:
            return html.escape(str(value or ""))

        rows = "".join(
            f"""<tr>
              <td><span style='color:{severity_color(i.get("severity", "low"))};font-weight:700'>{esc(i.get("severity", "low")).upper()}</span></td>
              <td style='font-size:13px'><b>{esc(i.get("message"))}</b><br><span style='color:#94a3b8'>{esc(i.get("impact"))}</span></td>
              <td>{esc(i.get("element") or i.get("page_url") or i.get("category"))}</td>
              <td>{esc(i.get("suggested_fix") or "Review and fix the affected page behavior.")}</td>
              <td>{esc(issue_reviews.get(i.get("issue_key", ""), {}).get("status", "Open"))}</td>
            </tr>""" for i in issues
        )
        return f"""<table style='width:100%;border-collapse:collapse;font-size:13px'>
          <thead><tr style='background:#1e293b'>
            <th style='padding:8px;text-align:left'>Severity</th>
            <th style='padding:8px;text-align:left'>Issue</th>
            <th style='padding:8px;text-align:left'>Element / Page</th>
            <th style='padding:8px;text-align:left'>Suggested Fix</th>
            <th style='padding:8px;text-align:left'>Human Review</th>
          </tr></thead><tbody>{''.join(rows.split())}</tbody></table>""".replace(
            "{''.join(rows.split())}", rows
        )

    # Build page sections
    if is_crawl:
        totals = result.get("totals", {})
        summary = f"""
        <div class='summary'>
          <span>📄 Pages: <b>{totals.get('pages',0)}</b></span>
          <span>🔲 Buttons: <b>{totals.get('buttons',0)}</b></span>
          <span>🔗 Links: <b>{totals.get('links',0)}</b></span>
          <span>🖼 Images: <b>{totals.get('images',0)}</b></span>
          <span>⚠️ Issues: <b style='color:#ef4444'>{totals.get('issues',0)}</b></span>
        </div>"""
        pages_html = ""
        for idx, pg in enumerate(result.get("pages", []), 1):
            pages_html += f"""
            <div class='page-block'>
              <h3>Page {idx}: <a href='{pg["url"]}' style='color:#60a5fa'>{pg["url"]}</a></h3>
              <p style='color:#94a3b8;font-size:12px'>Title: {pg.get('title','')}</p>
              {render_issues(pg.get('issues', []))}
            </div>"""
        body_content = summary + pages_html
    else:
        counts = result.get("counts", {})
        summary = f"""
        <div class='summary'>
          <span>🔲 Buttons: <b>{counts.get('buttons',0)}</b></span>
          <span>📝 Inputs: <b>{counts.get('inputs',0)}</b></span>
          <span>🔗 Links: <b>{counts.get('links',0)}</b></span>
          <span>🖼 Images: <b>{counts.get('images',0)}</b></span>
          <span>⚠️ Issues: <b style='color:#ef4444'>{counts.get('issues',0)}</b></span>
        </div>"""
        body_content = summary + render_issues(result.get("issues", []))

    readiness_html = f"""
    <div class='page-block'>
      <h3>Release Readiness</h3>
      <div class='summary'>
        <span>Score: <b>{readiness.get('score', 0)}/100</b></span>
        <span>Status: <b>{html.escape(readiness.get('recommended_status', 'Blocked'))}</b></span>
        <span>Reviewed: <b>{readiness.get('reviewed_count', 0)}/{readiness.get('issue_count', 0)}</b></span>
        <span>Pending Review: <b>{readiness.get('pending_review_count', 0)}</b></span>
      </div>
      <p style='color:#94a3b8;font-size:13px'>Final human decision: {html.escape(str((readiness.get('release_decision') or {}).get('decision', 'Not signed off')))}</p>
    </div>
    """

    report_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>ReleaseProof AI Evidence Report - {url_scanned}</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
           background: #0f172a; color: #e2e8f0; padding: 32px; margin: 0; }}
    h1 {{ font-size: 24px; color: #f8fafc; margin-bottom: 4px; }}
    h2 {{ font-size: 18px; color: #94a3b8; margin-top: 0; font-weight: 400; }}
    h3 {{ font-size: 15px; color: #e2e8f0; margin-bottom: 8px; }}
    .badge {{ background: #1e293b; border-radius: 6px; padding: 4px 10px;
              font-size: 12px; color: #64748b; }}
    .summary {{ display: flex; gap: 24px; flex-wrap: wrap; background: #1e293b;
                border-radius: 10px; padding: 16px 24px; margin: 16px 0 24px; }}
    .summary span {{ font-size: 14px; }}
    .page-block {{ background: #1e293b; border-radius: 10px;
                   padding: 20px; margin-bottom: 16px; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ padding: 8px 12px; border-bottom: 1px solid #334155; text-align: left; }}
    th {{ color: #94a3b8; font-weight: 600; font-size: 12px; text-transform: uppercase; }}
    tr:hover {{ background: rgba(255,255,255,0.03); }}
    a {{ color: #60a5fa; text-decoration: none; }}
  </style>
</head>
<body>
  <h1>ReleaseProof AI - QA Evidence Report</h1>
  <h2>{url_scanned}</h2>
  <p class='badge'>Scanned at: {scanned_at} &nbsp;|&nbsp;
     {'Crawl Mode' if is_crawl else 'Single Page Mode'}</p>
  {readiness_html}
  {body_content}
  <p style='color:#475569;font-size:12px;margin-top:32px'>Generated by ReleaseProof AI - human-governed release QA evidence layer</p>
</body>
</html>"""

    filename = f"releaseproof_evidence_{scan_id[:8]}.html"
    return StreamingResponse(
        iter([report_html.encode("utf-8")]),
        media_type="text/html",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ─── Vault Routes ─────────────────────────────────────────────────────────────

@app.post("/api/vault/personas")
async def vault_add_persona(req: VaultPersonaRequest):
    """Add or update an encrypted credential persona."""
    try:
        from vault import add_persona
        record = add_persona(
            name=req.name,
            username=req.username,
            password=req.password,
            login_url=req.login_url,
            role=req.role,
        )
        return record
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/vault/personas")
async def vault_list_personas():
    """List all personas (passwords redacted)."""
    try:
        from vault import list_personas
        return list_personas()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.delete("/api/vault/personas/{name}")
async def vault_delete_persona(name: str):
    """Delete a persona by name."""
    try:
        from vault import delete_persona
        found = delete_persona(name)
        if not found:
            raise HTTPException(status_code=404, detail=f"Persona '{name}' not found")
        return {"deleted": name}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# ─── Journeys API ─────────────────────────────────────────────────────────────

class JourneyCreateRequest(BaseModel):
    name: str
    steps: list[dict]

@app.get("/api/journeys")
async def list_journeys_api():
    try:
        from journey import list_journeys
        return list_journeys()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

@app.post("/api/journeys")
async def create_journey(req: JourneyCreateRequest):
    try:
        from journey import save_journey
        return save_journey(req.name, req.steps)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

@app.delete("/api/journeys/{journey_id}")
async def delete_journey_api(journey_id: str):
    try:
        from journey import delete_journey
        found = delete_journey(journey_id)
        if not found:
            raise HTTPException(status_code=404, detail="Journey not found")
        return {"deleted": journey_id}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

# ─── Agent Runner Route ────────────────────────────────────────────────────────

@app.post("/api/scan/{scan_id}/run-agent")
async def run_agent_for_scan(scan_id: str, req: AgentRunRequest):
    """Start an E2E agent run for the given scan's target URL."""
    if scan_id not in scans:
        raise HTTPException(status_code=404, detail="Scan not found")
    s = scans[scan_id]
    target_url = s["config"]["url"]
    agent_run_id = f"{scan_id}_agent"

    # Re-use the agent_run_id as a pseudo-scan entry for WS streaming
    scans[agent_run_id] = {
        "id": agent_run_id,
        "status": "running",
        "config": {"url": target_url, "crawl": False, "max_pages": 1,
                    "check_links": False, "max_links": 0},
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "result": None,
        "error": None,
        "logs": [],
        "agent_steps": [],
        "parent_scan_id": scan_id,
    }

    def _push_agent_step(step: dict) -> None:
        scans[agent_run_id]["agent_steps"].append(step)
        msg = {"type": "agent_step", **step}
        asyncio.run_coroutine_threadsafe(broadcast(agent_run_id, msg), _loop)

    def _worker():
        from agent_executor import run_agent
        try:
            result = run_agent(
                scan_id=agent_run_id,
                url=target_url,
                persona_name=req.persona_name,
                journey_id=req.journey_id,
                on_step=_push_agent_step,
            )
            scans[agent_run_id]["result"] = result
            scans[agent_run_id]["status"] = "done"
            asyncio.run_coroutine_threadsafe(
                broadcast(agent_run_id, {"type": "agent_done", **result}), _loop
            )
        except Exception as exc:
            scans[agent_run_id]["status"] = "error"
            scans[agent_run_id]["error"] = str(exc)
            asyncio.run_coroutine_threadsafe(
                broadcast(agent_run_id, {"type": "agent_error", "error": str(exc)}), _loop
            )

    threading.Thread(target=_worker, daemon=True).start()
    return {"agent_run_id": agent_run_id, "status": "running"}


# ─── WebSocket ────────────────────────────────────────────────────────────────

@app.websocket("/ws/scan/{scan_id}")
async def ws_scan(websocket: WebSocket, scan_id: str):
    await websocket.accept()
    ws_connections[scan_id].append(websocket)

    # Send current state immediately
    if scan_id in scans:
        s = scans[scan_id]
        await websocket.send_json({
            "type": "init",
            "status": s["status"],
            "logs": s["logs"],
            "result": s["result"],
            "agent_steps": s.get("agent_steps", []),
        })

    try:
        while True:
            await websocket.receive_text()  # keep connection alive
    except WebSocketDisconnect:
        if websocket in ws_connections[scan_id]:
            ws_connections[scan_id].remove(websocket)


# ─── Entry point ──────────────────────────────────────────────────────────────
_loop: asyncio.AbstractEventLoop | None = None


def _set_loop():
    global _loop
    _loop = asyncio.get_event_loop()


@app.on_event("startup")
async def startup():
    global _loop
    _loop = asyncio.get_running_loop()


if __name__ == "__main__":
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
