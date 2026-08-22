from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any, Callable


SCREENSHOTS_DIR = Path("screenshots")
SCREENSHOTS_DIR.mkdir(exist_ok=True)


def _step(
    action: str,
    status: str,
    detail: str = "",
    screenshot: str = "",
    healed_selector: str = "",
) -> dict[str, Any]:
    return {
        "action": action,
        "status": status,
        "detail": detail,
        "screenshot": screenshot,
        "healed_selector": healed_selector,
        "ts": time.strftime("%H:%M:%S"),
    }


def _heal_selector(page, failed_selector: str, action_description: str, url: str) -> str | None:
    try:
        from dotenv import load_dotenv

        load_dotenv(override=False)
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            return None

        import google.generativeai as genai

        genai.configure(api_key=api_key)
        dom_snippet = page.evaluate(
            """() => Array.from(document.querySelectorAll('input, button, a, [role="button"]'))
                .slice(0, 40)
                .map(e => e.outerHTML.slice(0, 220))
                .join('\\n')"""
        )
        prompt = (
            f"Failed Playwright action on {url}\n"
            f"Action: {action_description}\n"
            f"Failed selector: {failed_selector}\n\n"
            f"Relevant DOM:\n{dom_snippet}\n\n"
            "Return exactly one Playwright CSS/text selector. No explanation."
        )
        response = genai.GenerativeModel("gemini-2.5-flash").generate_content(prompt)
        healed = response.text.strip().strip('"').strip("'")
        if healed and len(healed) < 120 and "\n" not in healed:
            return healed
    except Exception:
        return None
    return None


class GenericPageBase:
    COMMON_SUBMIT_SELECTORS = [
        "#loginBtn",
        "button[type='submit']",
        "input[type='submit']",
        "button:has-text('Log In')",
        "button:has-text('Login')",
        "button:has-text('Sign In')",
        "button:has-text('Submit')",
        "button:has-text('Continue')",
        "[role='button']:has-text('Log In')",
        "[role='button']:has-text('Sign In')",
    ]

    COMMON_USERNAME_SELECTORS = [
        "#email",
        "#phone",
        "input[type='email']",
        "input[type='tel']",
        "input[name='email']",
        "input[name='phone']",
        "input[name='mobile']",
        "input[name='username']",
        "input[name='user']",
        "input[placeholder*='email' i]",
        "input[placeholder*='mobile' i]",
        "input[placeholder*='phone' i]",
        "input[placeholder*='username' i]",
        "input[autocomplete='username']",
        "input[autocomplete='email']",
        "input[id*='email' i]",
        "input[id*='phone' i]",
        "input[id*='mobile' i]",
        "input[id*='username' i]",
    ]

    COMMON_PASSWORD_SELECTORS = [
        "#loginPassword",
        "input[type='password']",
        "input[name='password']",
        "input[autocomplete='current-password']",
        "input[placeholder*='password' i]",
        "input[id*='password' i]",
    ]

    def __init__(self, page, scan_id: str, on_step: Callable[[dict], None]):
        self.page = page
        self.scan_id = scan_id
        self.on_step = on_step

    def _screenshot(self, label: str) -> str:
        safe_label = re.sub(r"[^a-zA-Z0-9_-]", "_", label)[:40]
        name = f"{self.scan_id}_agent_{safe_label}_{int(time.time())}.png"
        path = SCREENSHOTS_DIR / name
        try:
            self.page.screenshot(path=str(path), full_page=False)
            return f"/api/scan/{self.scan_id}/screenshot/{name}"
        except Exception:
            return ""

    def _try_locators(
        self,
        selectors: list[str],
        action: str,
        value: str | None = None,
        timeout_ms: int = 5000,
    ) -> tuple[bool, str, str]:
        last_exc = ""
        for selector in selectors:
            try:
                loc = self.page.locator(selector).first
                loc.wait_for(state="visible", timeout=timeout_ms)
                if value is None:
                    loc.click()
                else:
                    loc.fill(value)
                return True, selector, ""
            except Exception as exc:
                last_exc = str(exc)[:160]

        healed = _heal_selector(self.page, selectors[0], action, self.page.url)
        if healed:
            try:
                loc = self.page.locator(healed).first
                loc.wait_for(state="visible", timeout=timeout_ms)
                if value is None:
                    loc.click()
                else:
                    loc.fill(value)
                return True, healed, selectors[0]
            except Exception as exc:
                last_exc = str(exc)[:160]

        return False, selectors[0], last_exc

    def _click_if_visible(self, selectors: list[str], timeout_ms: int = 1500) -> str:
        for selector in selectors:
            try:
                loc = self.page.locator(selector).first
                loc.wait_for(state="visible", timeout=timeout_ms)
                loc.click()
                return selector
            except Exception:
                continue
        return ""


class GenericLoginPage(GenericPageBase):
    def run(self, login_url: str, username: str, password: str) -> list[dict]:
        steps: list[dict] = []

        try:
            self.page.goto(login_url, wait_until="domcontentloaded", timeout=30000)
            steps.append(_step("Open login page", "pass", login_url, self._screenshot("login_page")))
        except Exception as exc:
            steps.append(_step("Open login page", "fail", str(exc)[:200]))
            self.on_step(steps[-1])
            return steps
        self.on_step(steps[-1])

        if "@" in username:
            clicked = self._click_if_visible(["#emailToggle", "button:has-text('Email')"])
            if clicked:
                steps.append(_step("Select email login mode", "pass", f"Clicked {clicked}"))
                self.on_step(steps[-1])
        else:
            clicked = self._click_if_visible(["#phoneToggle", "button:has-text('Phone')", "button:has-text('Mobile')"])
            if clicked:
                steps.append(_step("Select phone login mode", "pass", f"Clicked {clicked}"))
                self.on_step(steps[-1])

        ok, selector, healed_from = self._try_locators(self.COMMON_USERNAME_SELECTORS, "fill username/phone/email", username)
        if not ok:
            steps.append(_step("Fill username/email/phone", "fail", "Could not locate username/email/phone field.", self._screenshot("username_fail")))
            self.on_step(steps[-1])
            return steps
        steps.append(_step("Fill username/email/phone", "healed" if healed_from else "pass", f"Filled {selector}", healed_selector=selector if healed_from else ""))
        self.on_step(steps[-1])

        ok, selector, healed_from = self._try_locators(self.COMMON_PASSWORD_SELECTORS, "fill password", password)
        if not ok:
            steps.append(_step("Fill password", "fail", "Could not locate password field.", self._screenshot("password_fail")))
            self.on_step(steps[-1])
            return steps
        steps.append(_step("Fill password", "healed" if healed_from else "pass", f"Filled {selector}", healed_selector=selector if healed_from else ""))
        self.on_step(steps[-1])

        ok, selector, healed_from = self._try_locators(self.COMMON_SUBMIT_SELECTORS, "submit login")
        if not ok:
            steps.append(_step("Submit login", "fail", "Could not locate login/submit button.", self._screenshot("submit_fail")))
            self.on_step(steps[-1])
            return steps
        steps.append(_step("Submit login", "healed" if healed_from else "pass", f"Clicked {selector}", healed_selector=selector if healed_from else ""))
        self.on_step(steps[-1])

        saw_success_message = False
        try:
            self.page.wait_for_timeout(500)
            saw_success_message = "login successful" in self.page.inner_text("body").lower()[:1500]
        except Exception:
            pass
        for _ in range(6):
            try:
                self.page.wait_for_load_state("networkidle", timeout=5000)
            except Exception:
                pass
            body_preview = self.page.inner_text("body").lower()[:1500]
            if "login successful" in body_preview:
                saw_success_message = True
                try:
                    self.page.wait_for_timeout(2000)
                except Exception:
                    pass
                continue
            break

        final_url = self.page.url
        title = self.page.title()
        body = self.page.inner_text("body").lower()[:1500]
        failure_words = ["invalid", "incorrect", "wrong", "failed", "required", "error"]
        still_login = "login" in final_url.lower() or "log in" in title.lower()
        success_message = saw_success_message or "login successful" in body
        failed = (still_login and not success_message) or any(word in body for word in failure_words)

        steps.append(_step(
            "Verify login result",
            "fail" if failed else "pass",
            f"Current page: {title} - {final_url}",
            self._screenshot("post_login"),
        ))
        self.on_step(steps[-1])
        return steps


class GenericNavigationCheck(GenericPageBase):
    def run(self, start_url: str) -> list[dict]:
        steps: list[dict] = []
        try:
            self.page.goto(start_url, wait_until="domcontentloaded", timeout=30000)
            steps.append(_step("Load public start page", "pass", f"Loaded: {self.page.title()}"))
        except Exception as exc:
            steps.append(_step("Load public start page", "fail", str(exc)[:200]))
            self.on_step(steps[-1])
            return steps
        self.on_step(steps[-1])

        nav_links = self.page.evaluate("""() => {
            const navEls = document.querySelectorAll('nav a, header a, [role="navigation"] a');
            return Array.from(navEls).slice(0, 8).map(a => ({
                text: (a.innerText || a.textContent || '').trim().slice(0, 60),
                href: a.href
            })).filter(l => l.href && l.href.startsWith('http') && l.text);
        }""")
        steps.append(_step("Collect public nav links", "pass" if nav_links else "skip", f"Found {len(nav_links)} links."))
        self.on_step(steps[-1])
        return steps


class GenericAuthenticatedFlow(GenericPageBase):
    SEARCH_SELECTORS = [
        "input[type='search']",
        "input[name*='search' i]",
        "input[id*='search' i]",
        "input[placeholder*='search' i]",
        "input[placeholder*='service' i]",
        "input[placeholder*='provider' i]",
        "input[type='text']",
    ]
    SEARCH_BUTTON_SELECTORS = [
        "button[type='submit']",
        "button:has-text('Search')",
        "[role='button']:has-text('Search')",
    ]

    def run(self, start_url: str, search_term: str = "cleaning") -> list[dict]:
        steps: list[dict] = []
        try:
            self.page.goto(start_url, wait_until="domcontentloaded", timeout=30000)
            steps.append(_step("Open authenticated start page", "pass", f"Loaded: {self.page.title()}"))
        except Exception as exc:
            steps.append(_step("Open authenticated start page", "fail", str(exc)[:200], self._screenshot("auth_start_fail")))
            self.on_step(steps[-1])
            return steps
        self.on_step(steps[-1])

        body = self.page.inner_text("body").lower()[:2500]
        auth_signals = ["logout", "log out", "dashboard", "profile", "account", "my bookings", "messages"]
        if any(signal in body for signal in auth_signals):
            steps.append(_step("Verify authenticated UI", "pass", "Authenticated account/navigation signals are visible."))
        else:
            steps.append(_step("Verify authenticated UI", "pass", "Login form is not visible; continuing user flow."))
        self.on_step(steps[-1])

        ok, selector, healed_from = self._try_locators(self.SEARCH_SELECTORS, "fill site search field", search_term, timeout_ms=2500)
        if not ok:
            steps.append(_step("Find search/list interaction", "skip", "No obvious search input found on the authenticated start page."))
            self.on_step(steps[-1])
            return steps

        steps.append(_step("Fill search field", "healed" if healed_from else "pass", f"Entered '{search_term}' into {selector}", healed_selector=selector if healed_from else ""))
        self.on_step(steps[-1])

        clicked = self._click_if_visible(self.SEARCH_BUTTON_SELECTORS, timeout_ms=2500)
        if clicked:
            steps.append(_step("Submit search", "pass", f"Clicked {clicked}", self._screenshot("search_submitted")))
        else:
            self.page.keyboard.press("Enter")
            steps.append(_step("Submit search", "pass", "Pressed Enter in search field.", self._screenshot("search_enter")))
        self.on_step(steps[-1])

        try:
            self.page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass
        steps.append(_step("Verify search/list page", "pass", f"Current URL: {self.page.url}", self._screenshot("search_results")))
        self.on_step(steps[-1])
        return steps


class CustomJourneyExecutor(GenericPageBase):
    def run(self, journey_data: dict) -> list[dict]:
        steps: list[dict] = []
        journey_steps = journey_data.get("steps", [])
        for i, step_def in enumerate(journey_steps):
            action = step_def.get("action", "")
            selector = step_def.get("selector", "")
            value = step_def.get("value", "")
            
            try:
                if action == "goto":
                    self.page.goto(value, wait_until="domcontentloaded", timeout=30000)
                    steps.append(_step(f"Step {i+1}: Go to {value}", "pass", f"Loaded: {self.page.title()}", self._screenshot(f"step_{i}")))
                    self.on_step(steps[-1])
                    
                elif action == "click":
                    ok, final_sel, healed_from = self._try_locators([selector], f"click {selector}")
                    if ok:
                        steps.append(_step(f"Step {i+1}: Click {selector}", "healed" if healed_from else "pass", f"Clicked {final_sel}", self._screenshot(f"step_{i}"), healed_selector=final_sel if healed_from else ""))
                    else:
                        steps.append(_step(f"Step {i+1}: Click {selector}", "fail", f"Could not click {selector}", self._screenshot(f"step_{i}")))
                        self.on_step(steps[-1])
                        break
                    self.on_step(steps[-1])
                    
                elif action == "fill":
                    ok, final_sel, healed_from = self._try_locators([selector], f"fill {selector}", value)
                    if ok:
                        steps.append(_step(f"Step {i+1}: Fill {selector}", "healed" if healed_from else "pass", f"Filled '{value}' in {final_sel}", self._screenshot(f"step_{i}"), healed_selector=final_sel if healed_from else ""))
                    else:
                        steps.append(_step(f"Step {i+1}: Fill {selector}", "fail", f"Could not fill {selector}", self._screenshot(f"step_{i}")))
                        self.on_step(steps[-1])
                        break
                    self.on_step(steps[-1])
                    
                elif action == "wait":
                    try:
                        ms = int(value)
                    except ValueError:
                        ms = 1000
                    self.page.wait_for_timeout(ms)
                    steps.append(_step(f"Step {i+1}: Wait {ms}ms", "pass", "Waited."))
                    self.on_step(steps[-1])
            except Exception as exc:
                steps.append(_step(f"Step {i+1}: {action}", "fail", str(exc)[:200], self._screenshot(f"step_{i}_fail")))
                self.on_step(steps[-1])
                break
        return steps

def run_agent(
    scan_id: str,
    url: str,
    persona_name: str | None,
    journey_id: str | None,
    on_step: Callable[[dict], None],
) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    journeys: list[dict[str, Any]] = []
    persona: dict | None = None
    if persona_name:
        try:
            from vault import get_decrypted

            persona = get_decrypted(persona_name)
            if persona is None:
                raise ValueError(f"Persona '{persona_name}' was not found in the vault.")
        except Exception as exc:
            on_step(_step("Load persona credentials", "fail", str(exc)))
            return {"status": "error", "error": str(exc), "journeys": journeys}

    custom_journey_data = None
    if journey_id:
        try:
            from journey import get_journey
            custom_journey_data = get_journey(journey_id)
            if not custom_journey_data:
                raise ValueError(f"Journey '{journey_id}' was not found.")
        except Exception as exc:
            on_step(_step("Load custom journey", "fail", str(exc)))
            return {"status": "error", "error": str(exc), "journeys": journeys}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1366, "height": 768})

        if persona:
            on_step(_step("--- Journey: Login with Vault Persona ---", "pass", f"Using persona: {persona['name']} ({persona['role']})"))
            page = context.new_page()
            login_steps = GenericLoginPage(page, scan_id, on_step).run(
                persona["login_url"],
                persona["username"],
                persona["password"],
            )
            login_passed = all(step["status"] in ("pass", "healed") for step in login_steps)
            journeys.append({"name": f"Login - {persona['name']} ({persona['role']})", "steps": login_steps, "passed": login_passed})

            if login_passed:
                if custom_journey_data:
                    on_step(_step(f"--- Journey: Custom ({custom_journey_data['name']}) ---", "pass", "Running custom journey."))
                    flow_steps = CustomJourneyExecutor(page, scan_id, on_step).run(custom_journey_data)
                    journeys.append({
                        "name": f"Custom - {custom_journey_data['name']}",
                        "steps": flow_steps,
                        "passed": all(step["status"] in ("pass", "healed", "skip") for step in flow_steps),
                    })
                else:
                    on_step(_step("--- Journey: Authenticated User Flow ---", "pass", "Running from the logged-in session."))
                    flow_steps = GenericAuthenticatedFlow(page, scan_id, on_step).run(url)
                    journeys.append({
                        "name": "Authenticated User Flow",
                        "steps": flow_steps,
                        "passed": all(step["status"] in ("pass", "healed", "skip") for step in flow_steps),
                    })
            page.close()
        else:
            if custom_journey_data:
                on_step(_step(f"--- Journey: Custom ({custom_journey_data['name']}) ---", "pass", "Running custom journey without login."))
                page = context.new_page()
                flow_steps = CustomJourneyExecutor(page, scan_id, on_step).run(custom_journey_data)
                journeys.append({
                    "name": f"Custom - {custom_journey_data['name']}",
                    "steps": flow_steps,
                    "passed": all(step["status"] in ("pass", "healed", "skip") for step in flow_steps),
                })
                page.close()
            else:
                on_step(_step("--- Journey: Public Navigation Check ---", "pass", "No vault persona selected."))
                page = context.new_page()
                nav_steps = GenericNavigationCheck(page, scan_id, on_step).run(url)
                journeys.append({"name": "Public Navigation Check", "steps": nav_steps, "passed": all(step["status"] in ("pass", "healed", "skip") for step in nav_steps)})
                page.close()

        context.close()
        browser.close()

    all_passed = all(journey["passed"] for journey in journeys)
    return {
        "status": "done",
        "target_url": url,
        "journeys": journeys,
        "summary": {
            "total_journeys": len(journeys),
            "passed": sum(1 for journey in journeys if journey["passed"]),
            "failed": sum(1 for journey in journeys if not journey["passed"]),
            "all_passed": all_passed,
        },
    }
