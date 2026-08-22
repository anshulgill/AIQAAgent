from __future__ import annotations

import argparse
import html
import json
import sys
from datetime import datetime
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

from crawler import crawl_site
from scanner import scan_page


SCREENSHOTS_DIR = Path("screenshots")
REPORTS_DIR = Path("reports")


def render_single_page_html(report: dict) -> str:
    issue_rows = []
    for issue in report["issues"]:
        evidence = html.escape(json.dumps(issue["evidence"], indent=2))
        issue_rows.append(
            f"""
            <tr>
                <td><span class="severity {html.escape(issue["severity"])}">{html.escape(issue["severity"])}</span></td>
                <td>{html.escape(issue["category"])}</td>
                <td>{html.escape(issue["message"])}</td>
                <td><code>{html.escape(issue["selector"])}</code></td>
                <td><pre>{evidence}</pre></td>
            </tr>
            """
        )

    checked_link_rows = []
    for link in report["checked_links"]:
        status = "OK" if link["ok"] else "FAILED"
        checked_link_rows.append(
            f"""
            <tr>
                <td>{html.escape(status)}</td>
                <td>{html.escape(str(link.get("status", "")))}</td>
                <td>{html.escape(link["url"])}</td>
            </tr>
            """
        )

    return f"""<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>ReleaseProof AI Report</title>
    <style>
        body {{
            color: #1f2937;
            font-family: Arial, sans-serif;
            line-height: 1.45;
            margin: 32px;
        }}
        h1, h2 {{
            color: #111827;
        }}
        .summary {{
            display: grid;
            gap: 12px;
            grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
            margin: 20px 0;
        }}
        .metric {{
            border: 1px solid #d1d5db;
            border-radius: 8px;
            padding: 12px;
        }}
        .metric strong {{
            display: block;
            font-size: 24px;
        }}
        table {{
            border-collapse: collapse;
            width: 100%;
        }}
        th, td {{
            border: 1px solid #d1d5db;
            padding: 8px;
            text-align: left;
            vertical-align: top;
        }}
        th {{
            background: #f3f4f6;
        }}
        pre {{
            max-width: 520px;
            overflow: auto;
            white-space: pre-wrap;
        }}
        .severity {{
            border-radius: 999px;
            color: white;
            display: inline-block;
            font-size: 12px;
            padding: 3px 8px;
            text-transform: uppercase;
        }}
        .high {{ background: #b91c1c; }}
        .medium {{ background: #b45309; }}
        .low {{ background: #2563eb; }}
    </style>
</head>
<body>
    <h1>ReleaseProof AI Report</h1>
    <p><strong>URL:</strong> {html.escape(report["url"])}</p>
    <p><strong>Title:</strong> {html.escape(report["title"])}</p>
    <p><strong>Scanned at:</strong> {html.escape(report["scanned_at"])}</p>
    <p><strong>Screenshot:</strong> {html.escape(report["screenshot"])}</p>

    <div class="summary">
        <div class="metric"><strong>{report["counts"]["buttons"]}</strong>Buttons</div>
        <div class="metric"><strong>{report["counts"]["inputs"]}</strong>Inputs</div>
        <div class="metric"><strong>{report["counts"]["links"]}</strong>Links</div>
        <div class="metric"><strong>{report["counts"]["images"]}</strong>Images</div>
        <div class="metric"><strong>{report["counts"]["issues"]}</strong>Issues</div>
    </div>

    <h2>Issues</h2>
    <table>
        <thead>
            <tr>
                <th>Severity</th>
                <th>Category</th>
                <th>Message</th>
                <th>Selector</th>
                <th>Evidence</th>
            </tr>
        </thead>
        <tbody>
            {''.join(issue_rows) or '<tr><td colspan="5">No issues found.</td></tr>'}
        </tbody>
    </table>

    <h2>Checked Links</h2>
    <table>
        <thead>
            <tr>
                <th>Status</th>
                <th>HTTP</th>
                <th>URL</th>
            </tr>
        </thead>
        <tbody>
            {''.join(checked_link_rows) or '<tr><td colspan="3">Link checking was not enabled.</td></tr>'}
        </tbody>
    </table>
</body>
</html>
"""


def render_crawl_html_report(report: dict) -> str:
    page_sections = []
    for page_report in report["pages"]:
        issue_rows = []
        for issue in page_report["issues"]:
            evidence = html.escape(json.dumps(issue["evidence"], indent=2))
            issue_rows.append(
                f"""
                <tr>
                    <td><span class="severity {html.escape(issue["severity"])}">{html.escape(issue["severity"])}</span></td>
                    <td>{html.escape(issue["category"])}</td>
                    <td>{html.escape(issue["message"])}</td>
                    <td><code>{html.escape(issue["selector"])}</code></td>
                    <td><pre>{evidence}</pre></td>
                </tr>
                """
            )

        page_sections.append(
            f"""
            <section>
                <h2>{html.escape(page_report["title"] or page_report["url"])}</h2>
                <p><strong>URL:</strong> {html.escape(page_report["url"])}</p>
                <p><strong>Screenshot:</strong> {html.escape(page_report.get("screenshot", ""))}</p>
                <div class="summary">
                    <div class="metric"><strong>{page_report["counts"]["buttons"]}</strong>Buttons</div>
                    <div class="metric"><strong>{page_report["counts"]["inputs"]}</strong>Inputs</div>
                    <div class="metric"><strong>{page_report["counts"]["links"]}</strong>Links</div>
                    <div class="metric"><strong>{page_report["counts"]["images"]}</strong>Images</div>
                    <div class="metric"><strong>{page_report["counts"]["issues"]}</strong>Issues</div>
                </div>
                <table>
                    <thead>
                        <tr>
                            <th>Severity</th>
                            <th>Category</th>
                            <th>Message</th>
                            <th>Selector</th>
                            <th>Evidence</th>
                        </tr>
                    </thead>
                    <tbody>
                        {''.join(issue_rows) or '<tr><td colspan="5">No issues found.</td></tr>'}
                    </tbody>
                </table>
            </section>
            """
        )

    return f"""<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>ReleaseProof AI Crawl Report</title>
    <style>
        body {{
            color: #1f2937;
            font-family: Arial, sans-serif;
            line-height: 1.45;
            margin: 32px;
        }}
        h1, h2 {{
            color: #111827;
        }}
        section {{
            border-top: 2px solid #e5e7eb;
            margin-top: 28px;
            padding-top: 18px;
        }}
        .summary {{
            display: grid;
            gap: 12px;
            grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
            margin: 20px 0;
        }}
        .metric {{
            border: 1px solid #d1d5db;
            border-radius: 8px;
            padding: 12px;
        }}
        .metric strong {{
            display: block;
            font-size: 24px;
        }}
        table {{
            border-collapse: collapse;
            width: 100%;
        }}
        th, td {{
            border: 1px solid #d1d5db;
            padding: 8px;
            text-align: left;
            vertical-align: top;
        }}
        th {{
            background: #f3f4f6;
        }}
        pre {{
            max-width: 520px;
            overflow: auto;
            white-space: pre-wrap;
        }}
        .severity {{
            border-radius: 999px;
            color: white;
            display: inline-block;
            font-size: 12px;
            padding: 3px 8px;
            text-transform: uppercase;
        }}
        .high {{ background: #b91c1c; }}
        .medium {{ background: #b45309; }}
        .low {{ background: #2563eb; }}
    </style>
</head>
<body>
    <h1>ReleaseProof AI Crawl Report</h1>
    <p><strong>Start URL:</strong> {html.escape(report["start_url"])}</p>
    <p><strong>Scanned at:</strong> {html.escape(report["scanned_at"])}</p>

    <div class="summary">
        <div class="metric"><strong>{report["totals"]["pages"]}</strong>Pages</div>
        <div class="metric"><strong>{report["totals"]["buttons"]}</strong>Buttons</div>
        <div class="metric"><strong>{report["totals"]["inputs"]}</strong>Inputs</div>
        <div class="metric"><strong>{report["totals"]["links"]}</strong>Links</div>
        <div class="metric"><strong>{report["totals"]["images"]}</strong>Images</div>
        <div class="metric"><strong>{report["totals"]["checked_links"]}</strong>Checked Links</div>
        <div class="metric"><strong>{report["totals"]["issues"]}</strong>Issues</div>
    </div>

    {''.join(page_sections)}
</body>
</html>
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ReleaseProof AI v1")
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Run in command line mode instead of launching the web dashboard.",
    )
    parser.add_argument(
        "--url",
        default="https://localuncle.in/en/",
        help="Website URL to inspect.",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run browser in headless mode.",
    )
    parser.add_argument(
        "--check-links",
        action="store_true",
        help="Check a limited number of links for broken HTTP responses.",
    )
    parser.add_argument(
        "--max-links",
        type=int,
        default=10,
        help="Maximum number of links to check when --check-links is enabled.",
    )
    parser.add_argument(
        "--crawl",
        action="store_true",
        help="Scan multiple internal pages from the start URL.",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=5,
        help="Maximum number of pages to scan when --crawl is enabled.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not args.cli:
        print("Starting ReleaseProof AI Web Server on http://localhost:8000...")
        uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
        return

    SCREENSHOTS_DIR.mkdir(exist_ok=True)
    REPORTS_DIR.mkdir(exist_ok=True)

    print("Launching ReleaseProof AI v1")
    print(f"Target URL: {args.url}")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=args.headless)
        if args.crawl:
            crawl_report = crawl_site(
                browser,
                args.url,
                check_links=args.check_links,
                max_links=args.max_links,
                max_pages=args.max_pages,
                screenshots_dir=SCREENSHOTS_DIR,
            )
            report = {
                "scanned_at": datetime.now().isoformat(timespec="seconds"),
                **crawl_report,
            }

            report_path = REPORTS_DIR / "crawl_report.json"
            html_report_path = REPORTS_DIR / "crawl_report.html"
            report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
            html_report_path.write_text(render_crawl_html_report(report), encoding="utf-8")
            browser.close()

            print("\nCRAWL SUMMARY:")
            print(f"Pages: {report['totals']['pages']}")
            print(f"Buttons: {report['totals']['buttons']}")
            print(f"Inputs: {report['totals']['inputs']}")
            print(f"Links: {report['totals']['links']}")
            print(f"Images: {report['totals']['images']}")
            print(f"Checked Links: {report['totals']['checked_links']}")
            print(f"Issues: {report['totals']['issues']}")
            print(f"\nJSON report saved: {report_path}")
            print(f"HTML report saved: {html_report_path}")
            print("Mission complete.")
            return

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
        page.goto(args.url, wait_until="domcontentloaded")

        screenshot_path = SCREENSHOTS_DIR / "homepage.png"
        page.screenshot(path=str(screenshot_path), full_page=True)

        scan_report = scan_page(
            page,
            args.url,
            check_links=args.check_links,
            console_errors=console_errors,
            max_links=args.max_links,
        )
        report = {
            "scanned_at": datetime.now().isoformat(timespec="seconds"),
            "screenshot": str(screenshot_path),
            **scan_report,
        }

        report_path = REPORTS_DIR / "qa_report.json"
        html_report_path = REPORTS_DIR / "qa_report.html"
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        html_report_path.write_text(render_single_page_html(report), encoding="utf-8")

        browser.close()

    print("\nPAGE TITLE:")
    print(report["title"])
    print("\nELEMENTS FOUND:")
    print(f"Buttons: {report['counts']['buttons']}")
    print(f"Inputs: {report['counts']['inputs']}")
    print(f"Links: {report['counts']['links']}")
    print(f"Images: {report['counts']['images']}")
    print(f"Issues: {report['counts']['issues']}")
    print(f"\nScreenshot saved: {screenshot_path}")
    print(f"JSON report saved: {report_path}")
    print(f"HTML report saved: {html_report_path}")
    print("Mission complete.")


if __name__ == "__main__":
    main()
