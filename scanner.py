from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen


@dataclass
class Issue:
    severity: str
    category: str
    message: str
    selector: str
    evidence: dict[str, Any]
    element: str = ""
    impact: str = ""
    suggested_fix: str = ""
    page_url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "category": self.category,
            "message": self.message,
            "selector": self.selector,
            "evidence": self.evidence,
            "element": self.element,
            "impact": self.impact,
            "suggested_fix": self.suggested_fix,
            "page_url": self.page_url,
        }


def _visible_elements(page, selector: str) -> list[dict[str, Any]]:
    return page.locator(selector).evaluate_all(
        """elements => elements
            .filter(element => {
                const style = window.getComputedStyle(element);
                const rect = element.getBoundingClientRect();
                return style.visibility !== 'hidden'
                    && style.display !== 'none'
                    && rect.width > 0
                    && rect.height > 0;
            })
            .map((element) => {
                const cssEscape = window.CSS && window.CSS.escape
                    ? window.CSS.escape
                    : value => String(value).replace(/"/g, '\\\\"');
                const attr = name => element.getAttribute(name) || '';
                const normalizedText = (element.innerText || element.textContent || '')
                    .replace(/\\s+/g, ' ')
                    .trim();
                const stableSelector = (() => {
                    if (element.id) return `#${cssEscape(element.id)}`;
                    const testId = attr('data-testid') || attr('data-test') || attr('data-qa');
                    if (testId) return `[data-testid="${cssEscape(testId)}"]`;
                    if (attr('name')) return `${element.tagName.toLowerCase()}[name="${cssEscape(attr('name'))}"]`;
                    if (attr('aria-label')) return `${element.tagName.toLowerCase()}[aria-label="${cssEscape(attr('aria-label'))}"]`;
                    if (element.tagName.toLowerCase() === 'a' && attr('href')) return `a[href="${cssEscape(attr('href'))}"]`;
                    return element.tagName.toLowerCase();
                })();
                return {
                    text: normalizedText,
                    href: element.href || attr('href'),
                    src: element.src || attr('src'),
                    alt: attr('alt'),
                    type: attr('type'),
                    name: attr('name'),
                    id: attr('id'),
                    placeholder: attr('placeholder'),
                    ariaLabel: attr('aria-label'),
                    title: attr('title'),
                    role: attr('role'),
                    stableSelector,
                    imageAlts: Array.from(element.querySelectorAll('img'))
                        .map(img => img.getAttribute('alt') || '')
                        .filter(Boolean)
                        .join(' '),
                    html: element.outerHTML.slice(0, 300)
                };
            })"""
    )


def _safe_texts(elements: list[dict[str, Any]], limit: int = 10) -> list[str]:
    values = []
    for element in elements:
        text = element.get("text", "").strip()
        if text:
            values.append(text)
    return values[:limit]


def _is_checkable_link(href: str) -> bool:
    if not href:
        return False

    parsed = urlparse(href)
    return parsed.scheme in {"http", "https"}


def _check_link(url: str, timeout: int = 10) -> dict[str, Any]:
    request = Request(url, method="HEAD", headers={"User-Agent": "AI-QA-Agent/0.1"})

    try:
        with urlopen(request, timeout=timeout) as response:
            return {"url": url, "status": response.status, "ok": response.status < 400}
    except HTTPError as error:
        return {"url": url, "status": error.code, "ok": error.code < 400}
    except URLError as error:
        return {"url": url, "status": None, "ok": False, "error": str(error.reason)}


def _truncate(value: str, limit: int = 80) -> str:
    value = (value or "").strip()
    return value[:limit] + ("..." if len(value) > limit else "")


def _basename_from_url(value: str) -> str:
    import posixpath

    parsed = urlparse(value or "")
    path = parsed.path or value.split("?")[0]
    return posixpath.basename(path) or value


def _human_label(el: dict[str, Any], kind: str) -> str:
    if kind == "button":
        label = (
            el.get("text", "").strip()
            or el.get("ariaLabel", "").strip()
            or el.get("title", "").strip()
            or el.get("name", "").strip()
        )
        return f'Button "{_truncate(label, 60)}"' if label else "Button with no readable name"

    if kind == "input":
        label = (
            el.get("placeholder", "").strip()
            or el.get("ariaLabel", "").strip()
            or el.get("name", "").strip()
            or el.get("id", "").strip()
            or el.get("title", "").strip()
        )
        input_type = el.get("type", "text") or "text"
        return f'Input "{_truncate(label, 60)}" ({input_type})' if label else f"Input field ({input_type}) with no readable label"

    if kind == "link":
        label = (
            el.get("text", "").strip()
            or el.get("ariaLabel", "").strip()
            or el.get("title", "").strip()
            or el.get("imageAlts", "").strip()
        )
        if label:
            return f'Link "{_truncate(label, 60)}"'
        href = _truncate(el.get("href", "").strip(), 70)
        return f"Link with no readable text ({href or 'empty href'})"

    if kind == "image":
        src = el.get("src", "").strip()
        filename = _basename_from_url(src) if src else ""
        return f'Image "{_truncate(filename, 70)}"' if filename else "Image with no readable source"

    return "Page element"


def _issue_evidence(el: dict[str, Any], url: str, kind: str, **extra: Any) -> dict[str, Any]:
    evidence = {
        "page_url": url,
        "element": _human_label(el, kind),
        "html_snippet": _truncate(el.get("html", "").replace("\n", " "), 220),
    }
    key_map = {
        "text": "visible_text",
        "href": "href",
        "src": "src",
        "alt": "alt",
        "type": "type",
        "name": "name",
        "id": "id",
        "placeholder": "placeholder",
        "ariaLabel": "aria_label",
        "title": "title",
        "role": "role",
        "stableSelector": "locator",
    }
    for source_key, output_key in key_map.items():
        value = el.get(source_key, "")
        if value:
            evidence[output_key] = value
    evidence.update({key: value for key, value in extra.items() if value not in ("", None)})
    return evidence


def scan_page(
    page,
    url: str,
    *,
    check_links: bool = False,
    console_errors: list[dict[str, str]] | None = None,
    max_links: int = 10,
) -> dict[str, Any]:
    title = page.title()
    buttons = _visible_elements(page, "button")
    inputs = _visible_elements(page, "input, textarea, select")
    links = _visible_elements(page, "a")
    images = _visible_elements(page, "img")

    issues: list[Issue] = []

    for button in buttons:
        has_accessible_name = any(
            button.get(field, "").strip()
            for field in ("text", "ariaLabel", "title", "imageAlts")
        )
        if not has_accessible_name:
            label = _human_label(button, "button")
            issues.append(
                Issue(
                    severity="medium",
                    category="accessibility",
                    message=f"{label} has no accessible name.",
                    selector=button.get("stableSelector", "button"),
                    evidence=_issue_evidence(button, url, "button"),
                    element=label,
                    impact="Screen readers and automation cannot identify what this button does.",
                    suggested_fix="Add visible button text or an aria-label/title that describes the action.",
                    page_url=url,
                )
            )

    for field in inputs:
        has_label_hint = any(
            field.get(name, "").strip()
            for name in ("placeholder", "name", "id", "ariaLabel", "title")
        )
        if not has_label_hint:
            label = _human_label(field, "input")
            issues.append(
                Issue(
                    severity="medium",
                    category="accessibility",
                    message=f"{label} is missing a usable label.",
                    selector=field.get("stableSelector", "input"),
                    evidence=_issue_evidence(field, url, "input"),
                    element=label,
                    impact="Users may not know what information to enter, and assistive tech cannot announce the field properly.",
                    suggested_fix="Connect a visible label with for/id, or add an aria-label when a visible label is not possible.",
                    page_url=url,
                )
            )

    absolute_links = []
    for link in links:
        href = link.get("href", "").strip()

        has_accessible_name = any(
            link.get(field, "").strip()
            for field in ("text", "ariaLabel", "title", "imageAlts")
        )
        if not has_accessible_name:
            label = _human_label(link, "link")
            issues.append(
                Issue(
                    severity="low",
                    category="accessibility",
                    message=f"{label} has no accessible name.",
                    selector=link.get("stableSelector", "a"),
                    evidence=_issue_evidence(link, url, "link"),
                    element=label,
                    impact="Screen reader users and testers cannot understand the destination or purpose of the link.",
                    suggested_fix="Add readable link text, aria-label, title, or meaningful image alt text inside the link.",
                    page_url=url,
                )
            )

        absolute_href = urljoin(url, href)
        if _is_checkable_link(absolute_href):
            absolute_links.append(absolute_href)

    for image in images:
        has_alt_text = image.get("alt", "").strip()
        decorative = image.get("ariaLabel", "").strip().lower() == "decorative"
        if not has_alt_text and not decorative:
            label = _human_label(image, "image")
            issues.append(
                Issue(
                    severity="low",
                    category="accessibility",
                    message=f"{label} is missing alt text.",
                    selector=image.get("stableSelector", "img"),
                    evidence=_issue_evidence(image, url, "image", filename=_basename_from_url(image.get("src", ""))),
                    element=label,
                    impact="Screen readers cannot describe the image unless it is marked decorative.",
                    suggested_fix="Add meaningful alt text, or use alt=\"\" for purely decorative images.",
                    page_url=url,
                )
            )

    for error in console_errors or []:
        issues.append(
            Issue(
                severity="medium",
                category="console_error",
                message=f"Browser console error: \"{error.get('text', 'Unknown error')}\"",
                selector="window.console",
                evidence={"page_url": url, **error},
                element="Browser console",
                impact="Console errors can indicate broken UI behavior or failed resources.",
                suggested_fix="Open the browser console for this page and fix the reported JavaScript or resource error.",
                page_url=url,
            )
        )

    checked_links = []
    if check_links:
        unique_links = list(dict.fromkeys(absolute_links))[:max_links]
        for link_url in unique_links:
            result = _check_link(link_url)
            checked_links.append(result)
            if not result["ok"]:
                status = result.get("status") or "connection error"
                issues.append(
                    Issue(
                        severity="high",
                        category="broken_link",
                        message=f"Broken link returned HTTP {status}: {link_url}",
                        selector="",
                        evidence={"page_url": url, **result},
                        element=link_url,
                        impact="Users may hit a dead page or failed navigation.",
                        suggested_fix="Update the href to a working URL or remove the broken link.",
                        page_url=url,
                    )
                )

    return {
        "url": url,
        "title": title,
        "counts": {
            "buttons": len(buttons),
            "inputs": len(inputs),
            "links": len(links),
            "images": len(images),
            "issues": len(issues),
        },
        "sample_buttons": _safe_texts(buttons),
        "sample_links": _safe_texts(links),
        "checked_links": checked_links,
        "issues": [issue.to_dict() for issue in issues],
    }
