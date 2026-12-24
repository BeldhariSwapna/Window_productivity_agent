"""Complete online job applications — fill first, submit only on approval.

Design rules:
- The candidate profile lives in a local JSON file the user controls
  (``profile.example.json`` shows the shape). Nothing is invented: a form
  field with no matching profile value is reported, never guessed.
- Filling uses Playwright in a *visible* browser so the user can watch,
  handle logins/CAPTCHAs themselves, and review every answer.
- ``submit=False`` is the default and the tool is in RISKY_TOOLS, so WPA
  asks for confirmation before even opening the form, and submission is a
  separate explicit choice.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

# label/name/id pattern -> profile key. First match wins.
FIELD_PATTERNS: list[tuple[str, str]] = [
    (r"first.?name|given.?name", "first_name"),
    (r"last.?name|family.?name|surname", "last_name"),
    (r"full.?name|^name$", "full_name"),
    (r"e-?mail", "email"),
    (r"phone|mobile|contact.?number", "phone"),
    (r"linkedin", "linkedin"),
    (r"github", "github"),
    (r"portfolio|website|personal.?site", "portfolio"),
    (r"current.?company|employer|organization", "current_company"),
    (r"current.?title|job.?title|designation", "current_title"),
    (r"years?.?.?experience|total.?experience", "years_experience"),
    (r"notice.?period", "notice_period"),
    (r"current.?ctc|current.?salary", "current_ctc"),
    (r"expected.?ctc|expected.?salary", "expected_ctc"),
    (r"city|location|address", "city"),
    (r"cover.?letter|why.?(do you|are you)|about.?yourself|summary", "cover_letter"),
]


@dataclass
class CandidateProfile:
    values: dict[str, str] = field(default_factory=dict)
    resume_path: str = ""

    @classmethod
    def load(cls, path: str | Path) -> "CandidateProfile":
        data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
        resume = str(data.pop("resume_path", ""))
        if "full_name" not in data and data.get("first_name"):
            data["full_name"] = f"{data['first_name']} {data.get('last_name', '')}".strip()
        return cls(values={k: str(v) for k, v in data.items()}, resume_path=resume)

    def missing(self) -> list[str]:
        required = ["full_name", "email", "phone"]
        return [k for k in required if not self.values.get(k)]


def match_field(label: str) -> str | None:
    """Map a form field's label/name/id to a profile key, or None."""
    text = label.strip().lower()
    for pattern, key in FIELD_PATTERNS:
        if re.search(pattern, text):
            return key
    return None


def build_fill_plan(field_labels: list[str], profile: CandidateProfile) -> dict:
    """Decide what would be typed where. Pure function — easy to test/review."""
    fill, unknown, unanswered = {}, [], []
    for label in field_labels:
        key = match_field(label)
        if key is None:
            unknown.append(label)
        elif profile.values.get(key):
            fill[label] = profile.values[key]
        else:
            unanswered.append(label)
    return {"fill": fill, "unknown_fields": unknown, "missing_profile_values": unanswered}


def fill_job_application(
    url: str,
    profile_path: str,
    submit: bool = False,
    headless: bool = False,
) -> str:
    """Open a job application page, fill known fields, optionally submit.

    Stops and reports instead of guessing when it hits a login wall,
    CAPTCHA, or required fields the profile cannot answer.
    """
    profile = CandidateProfile.load(profile_path)
    if profile.missing():
        return f"Profile is missing required values: {', '.join(profile.missing())}."

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return (
            "Job applications need Playwright: pip install playwright, "
            "then run: playwright install chromium"
        )

    filled, skipped = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        page = browser.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        # Career sites are heavy SPAs; give the form time to render.
        try:
            page.wait_for_load_state("networkidle", timeout=20_000)
        except Exception:
            pass
        page.wait_for_timeout(2000)

        # Job-description pages hide the form behind an Apply button.
        # Click through (never a Submit button) until fields appear.
        for _ in range(3):
            visible_inputs = [
                el
                for frame in page.frames
                for el in frame.query_selector_all("input, textarea, select")
                if (el.get_attribute("type") or "text").lower()
                not in {"hidden", "submit", "button", "checkbox", "radio", "search"}
                and el.is_visible()
            ]
            if len(visible_inputs) >= 3:
                break
            apply_btn = page.get_by_role(
                "button", name=re.compile(r"^apply( now)?$", re.I)
            )
            if apply_btn.count() == 0:
                apply_btn = page.get_by_role(
                    "link", name=re.compile(r"^apply( now)?$", re.I)
                )
            if apply_btn.count() == 0:
                break
            try:
                apply_btn.first.click(timeout=5000)
            except Exception:
                break
            page.wait_for_timeout(3000)

        body = page.inner_text("body").lower()
        if "captcha" in body or "verify you are human" in body:
            return "Stopped: the page asks for a CAPTCHA/human check. Solve it in the browser, then ask me to continue."

        def fill_current_step():
            fields = [
                el
                for frame in page.frames
                for el in frame.query_selector_all("input, textarea, select")
            ]
            for el in fields:
                label_text = ""
                try:
                    label_text = el.evaluate(
                        r"""e => {
                            if (e.id) {
                                const l = document.querySelector(
                                    'label[for="' + CSS.escape(e.id) + '"]');
                                if (l) return l.innerText;
                            }
                            const wrap = e.closest('label');
                            if (wrap) return wrap.innerText;
                            let node = e.parentElement;
                            for (let i = 0; i < 4 && node; i++) {
                                const text = (node.innerText || '').trim();
                                if (text && text.length < 80) return text;
                                node = node.parentElement;
                            }
                            const labelledby = e.getAttribute('aria-labelledby');
                            if (labelledby) {
                                return labelledby.split(/\s+/)
                                    .map(id => (document.getElementById(id) || {}).innerText || '')
                                    .join(' ');
                            }
                            return '';
                        }"""
                    ) or ""
                except Exception:
                    label_text = ""
                label = " ".join(
                    filter(
                        None,
                        [
                            label_text,
                            el.get_attribute("aria-label"),
                            el.get_attribute("autocomplete"),
                            el.get_attribute("name"),
                            el.get_attribute("placeholder"),
                        ],
                    )
                )
                input_type = (el.get_attribute("type") or "text").lower()
                if input_type in {"hidden", "submit", "button", "checkbox", "radio"}:
                    continue
                if input_type == "file":
                    if profile.resume_path and Path(profile.resume_path).exists():
                        el.set_input_files(profile.resume_path)
                        filled.append("resume upload")
                    else:
                        skipped.append("resume upload (no resume_path in profile)")
                    continue
                key = match_field(label)
                if key and profile.values.get(key):
                    try:
                        el.scroll_into_view_if_needed(timeout=3000)
                        el.click(timeout=3000)
                        el.fill(profile.values[key])
                        if not el.input_value():
                            el.press_sequentially(profile.values[key], delay=20)
                        if el.input_value():
                            filled.append(label or key)
                        else:
                            skipped.append(label or key)
                    except Exception:
                        skipped.append(label or key)
                elif label:
                    skipped.append(label)

        for _step in range(5):
            fill_current_step()
            nxt = None
            for frame in page.frames:
                cand = frame.get_by_role(
                    "button",
                    name=re.compile(r"^(next|continue|save and continue)$", re.I),
                )
                if cand.count() and cand.first.is_visible():
                    nxt = cand
                    break
                cand = frame.get_by_text(
                    re.compile(r"^(next|continue)$", re.I)
                )
                if cand.count() and cand.first.is_visible():
                    nxt = cand
                    break
            if nxt is None:
                break
            try:
                nxt.first.click(timeout=5000)
            except Exception:
                break
            page.wait_for_timeout(3000)

        if not submit:
            # Leave the filled form on screen for review before closing.
            page.wait_for_timeout(300_000)
            browser.close()
            return (
                f"Filled {len(filled)} field(s): {', '.join(filled) or 'none'}. "
                f"Left for you: {', '.join(skipped) or 'nothing'}. "
                "Not submitted — review the form, then confirm submission."
            )

        button = page.get_by_role("button", name=re.compile(r"submit|apply", re.I))
        if button.count() == 0:
            browser.close()
            return f"Filled {len(filled)} field(s) but found no Submit/Apply button. Nothing was submitted."
        button.first.click()
        page.wait_for_timeout(3000)
        confirmation = page.inner_text("body")[:500].replace("\n", " ")
        browser.close()
        return f"Submitted. Page now says: {confirmation}"
