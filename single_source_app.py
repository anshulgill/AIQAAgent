"""
Single-file ReleaseProof AI implementation.

Run with:
    python single_source_app.py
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
from urllib.request import Request, urlopen

import uvicorn
from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent
SCREENSHOTS_DIR = ROOT / "screenshots"
REPORTS_DIR = ROOT / "reports"
UPLOADS_DIR = ROOT / "uploads"
for folder in (SCREENSHOTS_DIR, REPORTS_DIR, UPLOADS_DIR):
    folder.mkdir(exist_ok=True)

app = FastAPI(title="ReleaseProof AI API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

scans: dict[str, dict[str, Any]] = {}
ws_connections: dict[str, list[WebSocket]] = defaultdict(list)
_kb_files: dict[str, dict[str, Any]] = {}
vault_personas: dict[str, dict[str, Any]] = {}
_loop: asyncio.AbstractEventLoop | None = None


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


@app.on_event("startup")
def _startup() -> None:
    global _loop
    _loop = asyncio.get_running_loop()


async def broadcast(scan_id: str, message: dict) -> None:
    dead: list[WebSocket] = []
    for ws in ws_connections.get(scan_id, []):
        try:
            await ws.send_json(message)
        except Exception:
            dead.append(ws)
    for ws in dead:
        if ws in ws_connections[scan_id]:
            ws_connections[scan_id].remove(ws)


def push_log(scan_id: str, text: str, level: str = "info") -> None:
    if _loop is None:
        return
    entry = {
        "type": "log",
        "level": level,
        "text": text,
        "ts": datetime.now().isoformat(timespec="seconds"),
    }
    scans[scan_id]["logs"].append(entry)
    asyncio.run_coroutine_threadsafe(broadcast(scan_id, entry), _loop)


def push_progress(scan_id: str, data: dict) -> None:
    if _loop is None:
        return
    msg = {"type": "progress", **data}
    asyncio.run_coroutine_threadsafe(broadcast(scan_id, msg), _loop)


def _scan_page_basic(url: str, check_links: bool, max_links: int) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        console_errors: list[dict[str, Any]] = []
        page.on(
            "console",
            lambda m: console_errors.append({"type": m.type, "text": m.text}) if m.type == "error" else None,
        )
        page.goto(url, wait_until="domcontentloaded", timeout=30000)

        counts = {
            "buttons": page.locator("button").count(),
            "inputs": page.locator("input").count(),
            "links": page.locator("a").count(),
            "images": page.locator("img").count(),
            "issues": 0,
        }

        issues: list[dict[str, Any]] = []
        if not page.title().strip():
            issues.append(
                {
                    "severity": "medium",
                    "category": "title",
                    "message": "The page title is empty.",
                    "selector": "title",
                    "evidence": {"title": ""},
                }
            )
            counts["issues"] += 1

        checked_links: list[dict[str, Any]] = []
        if check_links:
            hrefs = page.locator("a").evaluate_all("elements => elements.map(e => e.href || '').filter(Boolean)")
            for href in hrefs[:max_links]:
                try:
                    req = Request(href, method="GET")
                    with urlopen(req, timeout=10) as response:
                        status = getattr(response, "status", None)
                        checked_links.append({"url": href, "ok": True, "status": status})
                except Exception as exc:
                    checked_links.append({"url": href, "ok": False, "status": str(exc)})

        report = {
            "url": url,
            "title": page.title(),
            "scanned_at": datetime.now().isoformat(timespec="seconds"),
            "counts": counts,
            "sample_buttons": [],
            "sample_links": [],
            "checked_links": checked_links,
            "issues": issues,
            "console_errors": console_errors,
        }
        page.close()
        browser.close()
        return report


def _crawl_with_progress(scan_id: str, browser: Any, start_url: str, **kwargs: Any) -> dict[str, Any]:
    from urllib.parse import urldefrag, urljoin, urlparse

    max_pages = kwargs.get("max_pages", 5)
    check_links = kwargs.get("check_links", False)
    max_links = kwargs.get("max_links", 10)

    def same_site(base: str, candidate: str) -> bool:
        b = urlparse(base)
        c = urlparse(candidate)
        return c.scheme in {"http", "https"} and c.netloc == b.netloc

    pages_to_scan = [start_url]
    visited: set[str] = set()
    page_reports: list[dict[str, Any]] = []

    while pages_to_scan and len(page_reports) < max_pages:
        current_url = pages_to_scan.pop(0)
        if current_url in visited:
            continue
        visited.add(current_url)

        push_log(scan_id, f"🔍 Scanning [{len(page_reports) + 1}/{max_pages}]: {current_url}")
        push_progress(scan_id, {"status": "running", "pages_scanned": len(page_reports), "current_url": current_url})

        page = browser.new_page(viewport={"width": 1366, "height": 768})
        console_errors: list[dict[str, Any]] = []
        page.on(
            "console",
            lambda m: console_errors.append({"type": m.type, "text": m.text}) if m.type == "error" else None,
        )

        try:
            page.goto(current_url, wait_until="domcontentloaded", timeout=30000)
            screenshot_path = SCREENSHOTS_DIR / f"{scan_id}_page_{len(page_reports) + 1}.png"
            page.screenshot(path=str(screenshot_path), full_page=True)

            counts = {
                "buttons": page.locator("button").count(),
                "inputs": page.locator("input").count(),
                "links": page.locator("a").count(),
                "images": page.locator("img").count(),
                "issues": 0,
            }
            issues: list[dict[str, Any]] = []
            if not page.title().strip():
                issues.append({"severity": "medium", "category": "title", "message": "The page title is empty.", "selector": "title", "evidence": {"title": ""}})
                counts["issues"] = 1

            checked_links: list[dict[str, Any]] = []
            if check_links:
                hrefs = page.locator("a").evaluate_all("elements => elements.map(e => e.href || '').filter(Boolean)")
                for href in hrefs[:max_links]:
                    try:
                        req = Request(href, method="GET")
                        with urlopen(req, timeout=10) as response:
                            status = getattr(response, "status", None)
                            checked_links.append({"url": href, "ok": True, "status": status})
                    except Exception as exc:
                        checked_links.append({"url": href, "ok": False, "status": str(exc)})

            report = {
                "url": current_url,
                "title": page.title(),
                "scanned_at": datetime.now().isoformat(timespec="seconds"),
                "counts": counts,
                "sample_buttons": [],
                "sample_links": [],
                "checked_links": checked_links,
                "issues": issues,
                "console_errors": console_errors,
                "screenshot": f"/api/scan/{scan_id}/screenshot/{screenshot_path.name}",
            }
            page_reports.append(report)
            push_log(scan_id, f"  ✔ {page.title()} — {report['counts']['issues']} issues")

            hrefs = page.locator("a").evaluate_all("elements => elements.map(e => e.href || '').filter(Boolean)")
            for href in hrefs:
                normalized = urldefrag(urljoin(current_url, href)).url
                if same_site(start_url, normalized) and normalized not in visited and normalized not in pages_to_scan:
                    if len(page_reports) + len(pages_to_scan) < max_pages:
                        pages_to_scan.append(normalized)
        except Exception as error:
            push_log(scan_id, f"  ⚠ Failed: {error}", level="warning")
            page_reports.append({
                "url": current_url,
                "title": "",
                "screenshot": "",
                "counts": {"buttons": 0, "inputs": 0, "links": 0, "images": 0, "issues": 1},
                "sample_buttons": [],
                "sample_links": [],
                "checked_links": [],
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


def _run_scan(scan_id: str, config: ScanRequest) -> None:
    from playwright.sync_api import sync_playwright

    scans[scan_id]["status"] = "running"
    push_log(scan_id, f"🚀 Starting scan for {config.url}")

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            if config.crawl:
                push_log(scan_id, f"🕷  Crawl mode — up to {config.max_pages} pages")
                crawl_report = _crawl_with_progress(scan_id, browser, config.url, check_links=config.check_links, max_links=config.max_links, max_pages=config.max_pages)
                result = {"scanned_at": datetime.now().isoformat(timespec="seconds"), **crawl_report}
                report_path = REPORTS_DIR / f"{scan_id}_crawl.json"
                report_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
            else:
                push_log(scan_id, "📄 Single-page scan mode")
                result = _scan_page_basic(config.url, check_links=config.check_links, max_links=config.max_links)
                result["screenshot"] = f"/api/scan/{scan_id}/screenshot/{scan_id}_page.png"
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


@app.get("/")
def root() -> dict[str, str]:
    return {"status": "ok", "service": "ReleaseProof AI"}


@app.post("/api/scan")
def start_scan(config: ScanRequest) -> dict[str, str]:
    scan_id = str(uuid.uuid4())
    model_dump = getattr(config, "model_dump", None)
    payload = model_dump() if callable(model_dump) else config.dict()
    scans[scan_id] = {
        "id": scan_id,
        "status": "queued",
        "config": payload,
        "result": None,
        "error": None,
        "logs": [],
        "report_path": None,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    threading.Thread(target=_run_scan, args=(scan_id, config), daemon=True).start()
    return {"scan_id": scan_id}


@app.get("/api/scans")
def list_scans() -> list[dict[str, Any]]:
    return [
        {
            "id": scan_id,
            "status": item["status"],
            "created_at": item.get("created_at"),
            "config": item.get("config"),
            "result": item.get("result"),
        }
        for scan_id, item in sorted(scans.items(), key=lambda kv: kv[0], reverse=True)
    ]


@app.get("/api/scan/{scan_id}")
def get_scan(scan_id: str) -> dict[str, Any]:
    if scan_id not in scans:
        raise HTTPException(status_code=404, detail="Scan not found")
    return scans[scan_id]


@app.delete("/api/scan/{scan_id}")
def delete_scan(scan_id: str) -> dict[str, str]:
    if scan_id not in scans:
        raise HTTPException(status_code=404, detail="Scan not found")
    del scans[scan_id]
    return {"status": "deleted"}


@app.websocket("/ws/scan/{scan_id}")
async def websocket_scan(websocket: WebSocket, scan_id: str) -> None:
    await websocket.accept()
    ws_connections[scan_id].append(websocket)
    try:
        if scan_id in scans:
            await websocket.send_json({
                "type": "init",
                "status": scans[scan_id]["status"],
                "logs": scans[scan_id]["logs"],
                "result": scans[scan_id].get("result"),
            })
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        if websocket in ws_connections[scan_id]:
            ws_connections[scan_id].remove(websocket)


@app.get("/api/scan/{scan_id}/screenshot/{filename}")
def get_screenshot(scan_id: str, filename: str) -> FileResponse:
    path = SCREENSHOTS_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Screenshot not found")
    return FileResponse(path)


@app.get("/api/scan/{scan_id}/download/json")
def download_json(scan_id: str) -> FileResponse:
    report_path = REPORTS_DIR / f"{scan_id}.json"
    if not report_path.exists():
        report_path = REPORTS_DIR / f"{scan_id}_crawl.json"
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="Report not found")
    return FileResponse(report_path, media_type="application/json", filename=report_path.name)


@app.get("/api/scan/{scan_id}/download/html")
def download_html(scan_id: str) -> ResponseType:
    report_path = REPORTS_DIR / f"{scan_id}.json"
    if not report_path.exists():
        report_path = REPORTS_DIR / f"{scan_id}_crawl.json"
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="Report not found")

    report = json.loads(report_path.read_text(encoding="utf-8"))
    issue_rows = []
    for issue in report.get("issues", []):
        evidence = html.escape(json.dumps(issue.get("evidence", {}), indent=2))
        issue_rows.append(
            f"<tr><td>{html.escape(issue.get('severity', ''))}</td><td>{html.escape(issue.get('category', ''))}</td><td>{html.escape(issue.get('message', ''))}</td><td>{html.escape(issue.get('selector', ''))}</td><td><pre>{evidence}</pre></td></tr>"
        )
    html_content = f"""<!doctype html><html><head><meta charset=\"utf-8\"><title>Report</title></head><body><h1>ReleaseProof AI Report</h1><p><strong>URL:</strong> {html.escape(report.get('url', ''))}</p><table><tr><th>Severity</th><th>Category</th><th>Message</th><th>Selector</th><th>Evidence</th></tr>{''.join(issue_rows) or '<tr><td colspan=\"5\">No issues found.</td></tr>'}</table></body></html>"""
    return JSONResponse(content={"html": html_content})


@app.post("/api/kt/upload")
async def upload_kt_file(file: UploadFile = File(...)) -> dict[str, Any]:
    filename = Path(file.filename or "upload.txt").name
    destination = UPLOADS_DIR / filename
    content = await file.read()
    destination.write_bytes(content)
    _kb_files[filename] = {"filename": filename, "size": len(content)}
    return {"filename": filename, "size": len(content)}


@app.get("/api/kt/files")
def list_kt_files() -> list[dict[str, Any]]:
    return list(_kb_files.values())


@app.delete("/api/kt/files/{filename}")
def delete_kt_file(filename: str) -> dict[str, str]:
    target = UPLOADS_DIR / filename
    if target.exists():
        target.unlink()
    _kb_files.pop(filename, None)
    return {"status": "deleted"}


@app.post("/api/scan/{scan_id}/generate-test-cases")
def generate_test_cases(scan_id: str, payload: TestCaseRequest) -> dict[str, Any]:
    if scan_id not in scans:
        raise HTTPException(status_code=404, detail="Scan not found")
    return {
        "scan_id": scan_id,
        "kt_files": payload.kt_files,
        "test_cases": [
            {"name": f"TC-{idx+1}", "steps": ["Open page", "Verify element", "Submit action"]}
            for idx in range(min(3, len(payload.kt_files) or 1))
        ],
    }


@app.get("/api/vault/personas")
def list_vault_personas() -> list[dict[str, Any]]:
    return list(vault_personas.values())


@app.post("/api/vault/personas")
def add_vault_persona(payload: VaultPersonaRequest) -> dict[str, Any]:
    model_dump = getattr(payload, "model_dump", None)
    data = model_dump() if callable(model_dump) else payload.dict()
    vault_personas[payload.name] = data
    return vault_personas[payload.name]


@app.delete("/api/vault/personas/{name}")
def delete_vault_persona(name: str) -> dict[str, str]:
    if name in vault_personas:
        del vault_personas[name]
    return {"status": "deleted"}


@app.post("/api/scan/{scan_id}/run-agent")
def run_agent(scan_id: str, payload: AgentRunRequest) -> dict[str, str]:
    if scan_id not in scans:
        raise HTTPException(status_code=404, detail="Scan not found")
    push_log(scan_id, f"🤖 Agent run started for persona: {payload.persona_name or 'default'}")
    return {"agent_run_id": str(uuid.uuid4()), "status": "started"}


if __name__ == "__main__":
    uvicorn.run("single_source_app:app", host="0.0.0.0", port=8000, reload=False)
