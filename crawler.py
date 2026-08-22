from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urldefrag, urljoin, urlparse

from scanner import scan_page


def _same_site(base_url: str, candidate_url: str) -> bool:
    base = urlparse(base_url)
    candidate = urlparse(candidate_url)
    return candidate.scheme in {"http", "https"} and candidate.netloc == base.netloc


def _normalize_url(base_url: str, href: str) -> str | None:
    if not href:
        return None

    absolute_url = urljoin(base_url, href)
    absolute_url = urldefrag(absolute_url).url
    parsed = urlparse(absolute_url)

    if parsed.scheme not in {"http", "https"}:
        return None

    return absolute_url


def collect_internal_links(page, base_url: str, max_links: int) -> list[str]:
    hrefs = page.locator("a").evaluate_all(
        """elements => elements
            .map(element => element.href || element.getAttribute('href') || '')
            .filter(Boolean)"""
    )

    links = []
    seen = set()

    for href in hrefs:
        normalized = _normalize_url(base_url, href)
        if not normalized or not _same_site(base_url, normalized):
            continue

        if normalized in seen:
            continue

        seen.add(normalized)
        links.append(normalized)

        if len(links) >= max_links:
            break

    return links


def crawl_site(
    browser,
    start_url: str,
    *,
    check_links: bool,
    max_links: int,
    max_pages: int,
    screenshots_dir: Path,
) -> dict[str, Any]:
    pages_to_scan = [start_url]
    visited = set()
    page_reports = []

    while pages_to_scan and len(page_reports) < max_pages:
        current_url = pages_to_scan.pop(0)
        if current_url in visited:
            continue

        visited.add(current_url)
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        console_errors = []
        page.on(
            "console",
            lambda message: console_errors.append(
                {"type": message.type, "text": message.text}
            )
            if message.type == "error"
            else None,
        )

        try:
            page.goto(current_url, wait_until="domcontentloaded", timeout=30000)
            screenshot_path = screenshots_dir / f"page_{len(page_reports) + 1}.png"
            page.screenshot(path=str(screenshot_path), full_page=True)

            scan_report = scan_page(
                page,
                current_url,
                check_links=check_links,
                console_errors=console_errors,
                max_links=max_links,
            )
            scan_report["screenshot"] = str(screenshot_path)
            page_reports.append(scan_report)

            if len(page_reports) + len(pages_to_scan) < max_pages:
                candidates = collect_internal_links(page, current_url, max_pages * 5)
                for link in candidates:
                    if len(page_reports) + len(pages_to_scan) >= max_pages:
                        break
                    if link not in visited and link not in pages_to_scan:
                        pages_to_scan.append(link)
        except Exception as error:
            page_reports.append(
                {
                    "url": current_url,
                    "title": "",
                    "screenshot": "",
                    "counts": {
                        "buttons": 0,
                        "inputs": 0,
                        "links": 0,
                        "images": 0,
                        "issues": 1,
                    },
                    "sample_buttons": [],
                    "sample_links": [],
                    "checked_links": [],
                    "issues": [
                        {
                            "severity": "high",
                            "category": "page_load",
                            "message": "Page failed to load during crawl.",
                            "selector": "page.goto",
                            "evidence": {"error": str(error)},
                        }
                    ],
                }
            )
        finally:
            page.close()

    totals = {
        "pages": len(page_reports),
        "buttons": sum(report["counts"]["buttons"] for report in page_reports),
        "inputs": sum(report["counts"]["inputs"] for report in page_reports),
        "links": sum(report["counts"]["links"] for report in page_reports),
        "images": sum(report["counts"]["images"] for report in page_reports),
        "issues": sum(report["counts"]["issues"] for report in page_reports),
        "checked_links": sum(len(report["checked_links"]) for report in page_reports),
    }

    return {
        "mode": "crawl",
        "start_url": start_url,
        "totals": totals,
        "pages": page_reports,
    }
