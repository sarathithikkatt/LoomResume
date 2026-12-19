"""
Resume Generation and PDF Export Service.

Assembles tailored resumes from experience nodes, role refractions, projects,
and skills matching a target Job Description, enforces recency & company coherence,
guards against SSRF in HTML rendering, verifies 1-page fit, and exports ATS HTML/PDF.
"""

from __future__ import annotations

import html as html_lib
import io
import re
from collections import Counter
from datetime import date, datetime
from typing import Any
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.models import (
    ExperienceNode,
    JDSession,
    Project,
    Refraction,
    ResumeOutput,
    SkillsProfile,
    User,
)
from app.services.jd_service import jd_service
from app.services.refraction_service import refraction_service

logger = get_logger(__name__)

# ── SSRF-Safe URL Handling ──────────────────────────────────────────

ALLOWED_URL_SCHEMES = frozenset({"data"})

# HTML attributes and CSS constructs that trigger external resource fetches in renderers.
_RESOURCE_ATTR_PATTERN = re.compile(
    r"""<\s*(?:img|link|script|iframe|embed|source|video|audio|track)\b[^>]*?\b(?:src|href|poster)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""",
    re.IGNORECASE | re.DOTALL,
)
_OBJECT_DATA_PATTERN = re.compile(
    r"""<\s*object\b[^>]*?\bdata\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""",
    re.IGNORECASE | re.DOTALL,
)
_CSS_URL_PATTERN = re.compile(
    r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^)"'\s]+))\s*\)""",
    re.IGNORECASE,
)
_CSS_IMPORT_PATTERN = re.compile(
    r"""@import\s+(?:"([^"]*)"|'([^']*)')""",
    re.IGNORECASE,
)


class UnsafeURLError(ValueError):
    """Raised when HTML references a disallowed external or local URL scheme."""


class _SafeURLFetcher:
    """
    WeasyPrint url_fetcher that strictly blocks file://, http://, https://, and all
    non-data URLs to prevent Server-Side Request Forgery (SSRF) and local file reads.
    """

    # WeasyPrint 63+/70 inspects `_fail_on_errors` when a url_fetcher raises an exception.
    _fail_on_errors: bool = True

    def __call__(self, url: str, timeout: int = 10, ssl_context: Any = None) -> Any:
        parsed = urlparse(url.strip())
        scheme = parsed.scheme.lower()
        if scheme not in ALLOWED_URL_SCHEMES:
            raise UnsafeURLError(
                f"Blocked disallowed URL scheme '{scheme or 'relative'}' in HTML resource: {url}"
            )

        import weasyprint

        default_fetcher = getattr(weasyprint, "default_url_fetcher", None)
        if callable(default_fetcher):
            return default_fetcher(url)

        from weasyprint.urls import URLFetcher

        fetcher = URLFetcher(
            timeout=timeout,
            ssl_context=ssl_context,
            allowed_protocols=set(ALLOWED_URL_SCHEMES),
            fail_on_errors=True,
        )
        return fetcher.fetch(url)


safe_url_fetcher = _SafeURLFetcher()


def validate_html_resource_urls(html_content: str) -> None:
    """
    Validate all resource-fetching URLs in HTML/CSS before invoking WeasyPrint or fallback.

    Allows inline `data:` URIs and ignores clickable `<a href="...">` hyperlinks.
    """
    candidates: list[str] = []
    for pattern in (_RESOURCE_ATTR_PATTERN, _OBJECT_DATA_PATTERN, _CSS_URL_PATTERN):
        for groups in pattern.findall(html_content):
            url = next((g for g in groups if g), "")
            if url:
                candidates.append(url)
    for groups in _CSS_IMPORT_PATTERN.findall(html_content):
        url = next((g for g in groups if g), "")
        if url:
            candidates.append(url)

    for url in candidates:
        parsed = urlparse(url.strip())
        scheme = parsed.scheme.lower()
        if scheme not in ALLOWED_URL_SCHEMES:
            raise UnsafeURLError(
                f"Blocked disallowed URL scheme '{scheme or 'relative'}' in HTML resource: {url}"
            )


# ── Clean ATS-Optimized CSS Stylesheets & Templates ──────────────────

RESUME_CSS_MODERN = """
  @page {
    size: letter;
    margin: 0.55in 0.6in;
  }
  * {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }
  body {
    font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif;
    color: #1a1a1a;
    line-height: 1.4;
    font-size: 10pt;
    background: #ffffff;
  }
  header {
    text-align: center;
    border-bottom: 2px solid #2b2b2b;
    padding-bottom: 8px;
    margin-bottom: 12px;
  }
  h1 {
    font-size: 20pt;
    font-weight: 700;
    letter-spacing: -0.5px;
    color: #111827;
    text-transform: uppercase;
  }
  .headline {
    font-size: 11pt;
    font-weight: 600;
    color: #374151;
    margin-top: 2px;
  }
  .contact-bar {
    margin-top: 5px;
    font-size: 9pt;
    color: #4b5563;
  }
  .contact-bar span {
    margin: 0 6px;
  }
  .contact-bar a {
    color: #1d4ed8;
    text-decoration: none;
  }
  section {
    margin-bottom: 12px;
  }
  h2 {
    font-size: 11pt;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    color: #1f2937;
    border-bottom: 1px solid #d1d5db;
    padding-bottom: 2px;
    margin-bottom: 6px;
  }
  .summary-text {
    font-size: 9.5pt;
    text-align: justify;
    color: #374151;
  }
  .job-block, .project-block, .edu-block {
    margin-bottom: 8px;
  }
  .job-header, .project-header, .edu-header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin-bottom: 2px;
  }
  .edu-details {
    font-size: 9pt;
    color: #374151;
    margin-top: 2px;
  }
  .job-title-company {
    font-size: 10pt;
  }
  .company-name {
    font-weight: 700;
    color: #111827;
  }
  .role-title {
    font-style: italic;
    color: #374151;
  }
  .job-date {
    font-size: 9pt;
    color: #6b7280;
    font-weight: 500;
    text-align: right;
  }
  ul.bullets {
    margin-left: 16px;
    margin-top: 3px;
  }
  ul.bullets li {
    font-size: 9.5pt;
    margin-bottom: 3px;
    color: #1f2937;
    text-align: justify;
  }
  .skills-grid {
    font-size: 9.5pt;
  }
  .skill-row {
    margin-bottom: 3px;
  }
  .skill-category {
    font-weight: 700;
    color: #1f2937;
    display: inline-block;
    min-width: 140px;
  }
  .skill-items {
    color: #374151;
  }
"""

RESUME_CSS_CLASSIC = """
  @page {
    size: letter;
    margin: 0.5in 0.55in;
  }
  * {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }
  body {
    font-family: 'Georgia', 'Times New Roman', Times, serif;
    color: #111111;
    line-height: 1.35;
    font-size: 10pt;
    background: #ffffff;
  }
  header {
    text-align: center;
    border-bottom: 1.5px solid #111111;
    padding-bottom: 6px;
    margin-bottom: 10px;
  }
  h1 {
    font-size: 19pt;
    font-weight: 700;
    letter-spacing: 1.2px;
    color: #000000;
    text-transform: uppercase;
  }
  .headline {
    font-size: 10.5pt;
    font-style: italic;
    color: #333333;
    margin-top: 2px;
  }
  .contact-bar {
    margin-top: 4px;
    font-size: 8.5pt;
    color: #444444;
  }
  .contact-bar span {
    margin: 0 5px;
  }
  .contact-bar a {
    color: #111111;
    text-decoration: underline;
  }
  section {
    margin-bottom: 10px;
  }
  h2 {
    font-size: 10.5pt;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 1px;
    color: #000000;
    border-bottom: 1px solid #222222;
    padding-bottom: 1px;
    margin-bottom: 5px;
  }
  .summary-text {
    font-size: 9.5pt;
    text-align: justify;
    color: #222222;
  }
  .job-block, .project-block, .edu-block {
    margin-bottom: 7px;
  }
  .job-header, .project-header, .edu-header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin-bottom: 2px;
  }
  .edu-details {
    font-size: 9pt;
    color: #222222;
    margin-top: 2px;
  }
  .job-title-company {
    font-size: 10pt;
  }
  .company-name {
    font-weight: 700;
    color: #000000;
  }
  .role-title {
    font-style: italic;
    color: #333333;
  }
  .job-date {
    font-size: 9pt;
    color: #333333;
    font-style: italic;
    text-align: right;
  }
  ul.bullets {
    margin-left: 18px;
    margin-top: 2px;
  }
  ul.bullets li {
    font-size: 9.5pt;
    margin-bottom: 2.5px;
    color: #111111;
    text-align: justify;
  }
  .skills-grid {
    font-size: 9.5pt;
  }
  .skill-row {
    margin-bottom: 2px;
  }
  .skill-category {
    font-weight: 700;
    color: #000000;
    display: inline-block;
    min-width: 140px;
  }
  .skill-items {
    color: #222222;
  }
"""

RESUME_CSS_MINIMAL = """
  @page {
    size: letter;
    margin: 0.45in 0.5in;
  }
  * {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }
  body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
    color: #0f172a;
    line-height: 1.35;
    font-size: 9.5pt;
    background: #ffffff;
  }
  header {
    margin-bottom: 10px;
    border-bottom: 2px solid #0f172a;
    padding-bottom: 6px;
  }
  h1 {
    font-size: 18pt;
    font-weight: 800;
    letter-spacing: -0.5px;
    color: #0f172a;
  }
  .headline {
    font-size: 10pt;
    font-weight: 600;
    color: #475569;
    margin-top: 1px;
  }
  .contact-bar {
    margin-top: 4px;
    font-size: 8.5pt;
    color: #64748b;
    font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace;
  }
  .contact-bar span {
    margin: 0 5px;
  }
  .contact-bar a {
    color: #0284c7;
    text-decoration: none;
  }
  section {
    margin-bottom: 9px;
  }
  h2 {
    font-size: 9.5pt;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    color: #0f172a;
    border-bottom: 1px solid #cbd5e1;
    padding-bottom: 1px;
    margin-bottom: 4px;
  }
  .summary-text {
    font-size: 9pt;
    color: #334155;
    text-align: justify;
  }
  .job-block, .project-block, .edu-block {
    margin-bottom: 6px;
  }
  .job-header, .project-header, .edu-header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin-bottom: 1px;
  }
  .edu-details {
    font-size: 8.8pt;
    color: #334155;
    margin-top: 1px;
  }
  .job-title-company {
    font-size: 9.5pt;
  }
  .company-name {
    font-weight: 700;
    color: #0f172a;
  }
  .role-title {
    color: #475569;
    font-weight: 500;
  }
  .job-date {
    font-size: 8.5pt;
    color: #64748b;
    font-family: 'SFMono-Regular', Consolas, monospace;
    text-align: right;
  }
  ul.bullets {
    margin-left: 14px;
    margin-top: 2px;
  }
  ul.bullets li {
    font-size: 9pt;
    margin-bottom: 2px;
    color: #1e293b;
    text-align: justify;
  }
  .skills-grid {
    font-size: 9pt;
  }
  .skill-row {
    margin-bottom: 2px;
  }
  .skill-category {
    font-weight: 700;
    color: #0f172a;
    display: inline-block;
    min-width: 130px;
    font-family: 'SFMono-Regular', Consolas, monospace;
    font-size: 8.5pt;
  }
  .skill-items {
    color: #334155;
  }
"""

RESUME_CSS_EXECUTIVE = """
  @page {
    size: letter;
    margin: 0.5in 0.55in;
  }
  * {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }
  body {
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
    color: #1e293b;
    line-height: 1.4;
    font-size: 9.8pt;
    background: #ffffff;
  }
  header {
    border-bottom: 3px solid #1e3a8a;
    padding-bottom: 8px;
    margin-bottom: 12px;
  }
  h1 {
    font-size: 21pt;
    font-weight: 800;
    letter-spacing: -0.3px;
    color: #1e3a8a;
  }
  .headline {
    font-size: 11pt;
    font-weight: 600;
    color: #475569;
    margin-top: 2px;
  }
  .contact-bar {
    margin-top: 5px;
    font-size: 9pt;
    color: #64748b;
  }
  .contact-bar span {
    margin: 0 6px;
  }
  .contact-bar a {
    color: #1e3a8a;
    text-decoration: none;
    font-weight: 500;
  }
  section {
    margin-bottom: 11px;
  }
  h2 {
    font-size: 10.5pt;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    color: #1e3a8a;
    border-left: 3px solid #1e3a8a;
    padding-left: 6px;
    border-bottom: 1px solid #e2e8f0;
    padding-bottom: 2px;
    margin-bottom: 6px;
  }
  .summary-text {
    font-size: 9.5pt;
    color: #334155;
    text-align: justify;
  }
  .job-block, .project-block, .edu-block {
    margin-bottom: 8px;
  }
  .job-header, .project-header, .edu-header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin-bottom: 2px;
  }
  .edu-details {
    font-size: 9pt;
    color: #334155;
    margin-top: 2px;
  }
  .job-title-company {
    font-size: 10pt;
  }
  .company-name {
    font-weight: 700;
    color: #0f172a;
  }
  .role-title {
    color: #2563eb;
    font-weight: 600;
  }
  .job-date {
    font-size: 8.8pt;
    color: #64748b;
    font-weight: 500;
    text-align: right;
  }
  ul.bullets {
    margin-left: 16px;
    margin-top: 3px;
  }
  ul.bullets li {
    font-size: 9.4pt;
    margin-bottom: 2.5px;
    color: #1e293b;
    text-align: justify;
  }
  .skills-grid {
    font-size: 9.4pt;
  }
  .skill-row {
    margin-bottom: 3px;
  }
  .skill-category {
    font-weight: 700;
    color: #1e3a8a;
    display: inline-block;
    min-width: 140px;
  }
  .skill-items {
    color: #334155;
  }
"""

TIGHT_FIT_CSS = """
  @page {
    size: letter;
    margin: 0.35in 0.45in;
  }
  body {
    font-size: 8.6pt;
    line-height: 1.25;
  }
  header {
    padding-bottom: 5px;
    margin-bottom: 7px;
  }
  h1 {
    font-size: 17pt;
  }
  section {
    margin-bottom: 6px;
  }
  h2 {
    margin-bottom: 3px;
  }
  .job-block, .project-block, .edu-block {
    margin-bottom: 4px;
  }
  ul.bullets li {
    font-size: 8.5pt;
    margin-bottom: 1.5px;
  }
"""

RESUME_CSS_TEMPLATES: dict[str, str] = {
    "modern": RESUME_CSS_MODERN,
    "classic": RESUME_CSS_CLASSIC,
    "minimal": RESUME_CSS_MINIMAL,
    "executive": RESUME_CSS_EXECUTIVE,
}

_MONTH_MAP: dict[str, int] = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}


def _safe_href(raw_url: str, allow_mailto: bool = False) -> str | None:
    """Validate and escape a hyperlink URL, allowing only http(s) (and optional mailto)."""
    cleaned = raw_url.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    allowed = {"http", "https"} | ({"mailto"} if allow_mailto else set())
    if scheme not in allowed:
        return None
    return html_lib.escape(cleaned, quote=True)


def _normalize_education_entries(user: User) -> list[dict[str, Any]]:
    """Extract normalized education entries from User.education or personal_info fallback."""
    raw = getattr(user, "education", None)
    if not isinstance(raw, (dict, list)):
        pi = getattr(user, "personal_info", None)
        raw = pi.get("education") if isinstance(pi, dict) else None
    if isinstance(raw, dict):
        entries = [raw]
    elif isinstance(raw, list):
        entries = [item for item in raw if isinstance(item, dict)]
    else:
        return []

    normalized: list[dict[str, Any]] = []
    for entry in entries:
        degree = str(entry.get("degree") or "").strip()
        institution = str(entry.get("institution") or entry.get("school") or "").strip()
        duration = str(
            entry.get("duration") or entry.get("year") or entry.get("graduation") or ""
        ).strip()
        stats = str(entry.get("stats") or entry.get("gpa") or "").strip()
        raw_awards = entry.get("awards") or []
        awards = (
            [str(a).strip() for a in raw_awards if str(a).strip()]
            if isinstance(raw_awards, list)
            else []
        )
        if degree or institution or stats or awards:
            normalized.append(
                {
                    "degree": degree,
                    "institution": institution,
                    "duration": duration,
                    "stats": stats,
                    "awards": awards,
                }
            )
    return normalized


def _build_html_document(css: str, body_html: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<style>
{css}
</style>
</head>
<body>
{body_html}
</body>
</html>"""


# Alias for backward compatibility
RESUME_HTML_TEMPLATE = _build_html_document(RESUME_CSS_MODERN, "{body}")


def _parse_date_tuple(raw_date: Any) -> tuple[int, int, int] | None:
    if isinstance(raw_date, datetime):
        return (raw_date.year, raw_date.month, raw_date.day)
    if isinstance(raw_date, date):
        return (raw_date.year, raw_date.month, raw_date.day)
    if isinstance(raw_date, str) and raw_date.strip():
        try:
            parsed = date.fromisoformat(raw_date.strip()[:10])
            return (parsed.year, parsed.month, parsed.day)
        except ValueError:
            return None
    return None


def role_recency_key(node: dict[str, Any]) -> tuple[int, int, int, int]:
    """Compute a sortable recency tuple (tier, year, month, day) for an experience node."""
    duration = str(node.get("duration") or "").strip()
    if re.search(r"\b(?:present|current|now)\b", duration, re.IGNORECASE):
        return (2, 9999, 12, 31)

    end_tuple = _parse_date_tuple(node.get("end_date"))
    if end_tuple is not None:
        return (1, end_tuple[0], end_tuple[1], end_tuple[2])

    # Parse month-year patterns in duration; take the last occurrence (end date)
    month_years = re.findall(
        r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
        r"sep(?:t|tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+((?:19|20)\d{2})\b",
        duration,
        re.IGNORECASE,
    )
    if month_years:
        month_name, year_str = month_years[-1]
        return (1, int(year_str), _MONTH_MAP[month_name.lower()], 1)

    years = re.findall(r"\b((?:19|20)\d{2})\b", duration)
    if years:
        return (1, int(years[-1]), 12, 1)

    start_tuple = _parse_date_tuple(node.get("start_date"))
    if start_tuple is not None:
        return (1, start_tuple[0], start_tuple[1], start_tuple[2])

    created_tuple = _parse_date_tuple(node.get("created_at"))
    if created_tuple is not None:
        return (0, created_tuple[0], created_tuple[1], created_tuple[2])

    return (0, 0, 0, 0)


class ResumeService:
    """Orchestrates tailored resume generation, coherence selection, 1-page fitting, and PDF rendering."""

    def select_coherent_nodes(
        self,
        ranked_nodes: list[dict[str, Any]],
        target_limit: int = 6,
        min_recent_bullets: int = 2,
    ) -> list[dict[str, Any]]:
        """
        Two-pass constrained bullet selector preventing recency omission and 1-bullet orphans.

        - Single-company candidates degrade gracefully to pure top-K by similarity.
        - Multi-company candidates enforce:
          1. Recency Floor: >= `min_recent_bullets` highest-scoring bullets from the most recent role.
          2. Top-K Fill: remaining slots filled by highest vector similarity.
          3. Orphan Prevention: any older company with exactly 1 bullet either promotes its
             second-best bullet (swapping out the lowest-scoring bullet from an over-represented
             company) or drops the orphan and backfills from represented companies.
        """
        if not ranked_nodes or target_limit <= 0:
            return []

        sorted_nodes = sorted(
            ranked_nodes,
            key=lambda n: float(n.get("similarity", 0.0)),
            reverse=True,
        )

        distinct_companies = {str(n.get("company", "")) for n in sorted_nodes}
        if len(distinct_companies) <= 1:
            return sorted_nodes[:target_limit]

        # Identify the most recent role (highest recency key, tie-breaking by highest similarity)
        role_keys: dict[tuple[str, str], tuple[tuple[int, int, int, int], float]] = {}
        for node in sorted_nodes:
            rkey = (str(node.get("company", "")), str(node.get("role", "")))
            rec = role_recency_key(node)
            sim = float(node.get("similarity", 0.0))
            if rkey not in role_keys:
                role_keys[rkey] = (rec, sim)
            else:
                prev_rec, prev_sim = role_keys[rkey]
                if rec > prev_rec or (rec == prev_rec and sim > prev_sim):
                    role_keys[rkey] = (rec, sim)

        most_recent_role = max(role_keys, key=lambda rk: role_keys[rk])
        most_recent_company = most_recent_role[0]

        selected: list[dict[str, Any]] = []
        selected_ids: set[str] = set()

        def _node_key(n: dict[str, Any]) -> str:
            return str(n.get("node_id") or n.get("id") or id(n))

        # Pass 1: Recency Floor from the most recent role
        recent_role_nodes = [
            n
            for n in sorted_nodes
            if (str(n.get("company", "")), str(n.get("role", ""))) == most_recent_role
        ]
        for node in recent_role_nodes[: min(min_recent_bullets, target_limit)]:
            selected.append(node)
            selected_ids.add(_node_key(node))

        # If the single role has < min_recent_bullets, top up from same company if available
        if len(selected) < min(min_recent_bullets, target_limit):
            for node in sorted_nodes:
                nk = _node_key(node)
                if (
                    nk not in selected_ids
                    and str(node.get("company", "")) == most_recent_company
                ):
                    selected.append(node)
                    selected_ids.add(nk)
                    if len(selected) >= min(min_recent_bullets, target_limit):
                        break

        # Pass 2: Fill remaining slots up to target_limit by highest similarity
        for node in sorted_nodes:
            if len(selected) >= target_limit:
                break
            nk = _node_key(node)
            if nk not in selected_ids:
                selected.append(node)
                selected_ids.add(nk)

        # Pass 3: Orphan Prevention on company groupings for older companies
        max_iterations = len(sorted_nodes) + 2
        for _ in range(max_iterations):
            counts = Counter(str(n.get("company", "")) for n in selected)
            orphan_companies = [
                co
                for co, cnt in counts.items()
                if cnt == 1 and co != most_recent_company
            ]
            if not orphan_companies:
                break

            # Target the lowest-scoring orphan company first
            orphan_nodes = [
                n for n in selected if str(n.get("company", "")) in orphan_companies
            ]
            target_orphan = min(
                orphan_nodes, key=lambda n: float(n.get("similarity", 0.0))
            )
            orphan_co = str(target_orphan.get("company", ""))

            # Option A: Promote second-best bullet for orphan_co by swapping out lowest-scoring
            # bullet from an over-represented company
            promo = next(
                (
                    n
                    for n in sorted_nodes
                    if _node_key(n) not in selected_ids
                    and str(n.get("company", "")) == orphan_co
                ),
                None,
            )

            over_rep_victims = [
                n
                for n in selected
                if (
                    (
                        str(n.get("company", "")) == most_recent_company
                        and counts[most_recent_company] > min_recent_bullets
                    )
                    or (
                        str(n.get("company", "")) != most_recent_company
                        and counts[str(n.get("company", ""))] > 2
                    )
                )
            ]

            if promo is not None and over_rep_victims:
                victim = min(
                    over_rep_victims, key=lambda n: float(n.get("similarity", 0.0))
                )
                selected.remove(victim)
                selected_ids.remove(_node_key(victim))
                selected.append(promo)
                selected_ids.add(_node_key(promo))
                continue

            # Option B: Drop the orphan bullet and backfill without creating new orphans
            selected.remove(target_orphan)
            selected_ids.remove(_node_key(target_orphan))

            remaining_counts = Counter(str(n.get("company", "")) for n in selected)
            other_orphans = {
                co
                for co, cnt in remaining_counts.items()
                if cnt == 1 and co != most_recent_company
            }

            # Prefer pairing another existing orphan, else any company already represented
            backfill = next(
                (
                    n
                    for n in sorted_nodes
                    if _node_key(n) not in selected_ids
                    and str(n.get("company", "")) in other_orphans
                ),
                None,
            )
            if backfill is None:
                represented = set(remaining_counts.keys())
                backfill = next(
                    (
                        n
                        for n in sorted_nodes
                        if _node_key(n) not in selected_ids
                        and str(n.get("company", "")) in represented
                    ),
                    None,
                )

            if backfill is not None:
                selected.append(backfill)
                selected_ids.add(_node_key(backfill))

        return selected

    def _group_experience_blocks(
        self,
        nodes: list[dict[str, Any]],
        refractions_map: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        """Group selected nodes by company::role ordered most-recent first."""
        refractions_map = refractions_map or {}
        grouped: dict[str, dict[str, Any]] = {}
        for node in nodes:
            n_id = str(node.get("node_id") or node.get("id") or "")
            bullet_text = refractions_map.get(n_id, str(node.get("raw_text", "")))
            company = str(node.get("company", ""))
            role = str(node.get("role", ""))
            key = f"{company}::{role}"
            recency = role_recency_key(node)
            sim = float(node.get("similarity", 0.0))

            if key not in grouped:
                grouped[key] = {
                    "company": company,
                    "role": role,
                    "duration": str(node.get("duration") or ""),
                    "bullets": [],
                    "_recency": recency,
                    "_max_sim": sim,
                }
            else:
                if recency > grouped[key]["_recency"]:
                    grouped[key]["_recency"] = recency
                if sim > grouped[key]["_max_sim"]:
                    grouped[key]["_max_sim"] = sim
            grouped[key]["bullets"].append(bullet_text)

        ordered = sorted(
            grouped.values(),
            key=lambda g: (g["_recency"], g["_max_sim"]),
            reverse=True,
        )
        for item in ordered:
            item.pop("_recency", None)
            item.pop("_max_sim", None)
        return ordered

    def _render_weasyprint_document(self, html_content: str) -> Any:
        """Render an HTML document via WeasyPrint with SSRF-safe url_fetcher."""
        validate_html_resource_urls(html_content)
        from weasyprint import HTML

        try:
            return HTML(string=html_content, url_fetcher=safe_url_fetcher).render()
        except BaseException as exc:
            if isinstance(exc.__cause__, UnsafeURLError):
                raise exc.__cause__ from None
            raise

    def inspect_page_count(self, html_content: str) -> int | None:
        """
        Inspect the rendered page count using WeasyPrint without writing bytes.

        Returns None when native WeasyPrint libraries are unavailable (pydyf fallback mode).
        """
        try:
            doc = self._render_weasyprint_document(html_content)
            return len(doc.pages)
        except UnsafeURLError:
            raise
        except (ImportError, OSError, RuntimeError) as e:
            logger.warning(
                f"WeasyPrint unavailable for page count inspection ({e}); returning None."
            )
            return None

    async def generate_resume_for_jd(
        self,
        jd_session_id: str,
        user_id: str,
        db: Session,
        lens: str | None = None,
        template: str = "modern",
        top_experience_nodes: int = 6,
        top_projects: int = 3,
        auto_fit: bool = False,
    ) -> dict[str, Any]:
        """
        Assemble and persist a tailored resume for a specific Job Description.

        Applies constrained coherence selection (recency floor + orphan elimination),
        inspects rendered page count, and optionally trims iteratively when `auto_fit=True`
        until the resume fits onto 1 page.
        """
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise ValueError(f"User not found: {user_id}")

        jd_session = db.query(JDSession).filter(JDSession.id == jd_session_id).first()
        if not jd_session:
            raise ValueError(f"JD Session not found: {jd_session_id}")

        selected_lens = lens or refraction_service._auto_select_lens(
            list(jd_session.keywords or [])
        )
        logger.info(
            f"Generating resume for user={user_id}, session={jd_session_id}, "
            f"lens={selected_lens}, template={template}, auto_fit={auto_fit}"
        )

        # Fetch candidate pool larger than top_experience_nodes so coherence selector
        # can enforce the recency floor and pair/replace orphan bullets.
        candidate_pool = jd_service.find_relevant_nodes(
            jd_session_id=jd_session_id,
            user_id=user_id,
            db=db,
            top_k=max(top_experience_nodes * 5, 50),
        )

        # Enrich candidate pool with full ExperienceNode fields (start_date, end_date, duration, created_at)
        all_user_nodes = (
            db.query(ExperienceNode).filter(ExperienceNode.user_id == user_id).all()
        )
        node_records_by_id = {str(n.id): n for n in all_user_nodes}

        enriched_candidates: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for item in candidate_pool:
            nid = str(item["node_id"])
            rec = node_records_by_id.get(nid)
            enriched = dict(item)
            if rec is not None:
                enriched["duration"] = rec.duration or item.get("duration") or ""
                enriched["start_date"] = rec.start_date
                enriched["end_date"] = rec.end_date
                enriched["created_at"] = rec.created_at
                enriched["raw_text"] = str(rec.raw_text)
                enriched["company"] = str(rec.company)
                enriched["role"] = str(rec.role)
            enriched_candidates.append(enriched)
            seen_ids.add(nid)

        # Include any remaining user nodes with zero similarity if pool was empty/small
        for nid, rec in node_records_by_id.items():
            if nid not in seen_ids:
                enriched_candidates.append(
                    {
                        "node_id": nid,
                        "company": str(rec.company),
                        "role": str(rec.role),
                        "duration": rec.duration or "",
                        "start_date": rec.start_date,
                        "end_date": rec.end_date,
                        "created_at": rec.created_at,
                        "raw_text": str(rec.raw_text),
                        "tags": rec.tags or [],
                        "similarity": 0.0,
                    }
                )

        selected_nodes = self.select_coherent_nodes(
            enriched_candidates,
            target_limit=top_experience_nodes,
        )

        node_ids = [str(n["node_id"]) for n in selected_nodes]

        refractions_map: dict[str, str] = {}
        if node_ids:
            refs = (
                db.query(Refraction)
                .filter(
                    Refraction.user_id == user_id,
                    Refraction.lens == selected_lens,
                    Refraction.source_id.in_(node_ids),
                )
                .all()
            )
            refractions_map = {str(r.source_id): str(r.reframed_text) for r in refs}

        projects_list = list(
            db.query(Project)
            .filter(Project.user_id == user_id)
            .limit(top_projects)
            .all()
        )
        skills_records = (
            db.query(SkillsProfile).filter(SkillsProfile.user_id == user_id).all()
        )

        # Render and check 1-page fit
        tight_mode = False
        grouped_exp = self._group_experience_blocks(selected_nodes, refractions_map)
        html_content = self.render_html(
            user=user,
            grouped_experience=grouped_exp,
            projects=projects_list,
            skills=skills_records,
            selected_lens=selected_lens,
            template=template,
            tight_mode=tight_mode,
        )
        page_count = self.inspect_page_count(html_content)

        if auto_fit and page_count is not None and page_count > 1:
            tight_mode = True
            html_content = self.render_html(
                user=user,
                grouped_experience=grouped_exp,
                projects=projects_list,
                skills=skills_records,
                selected_lens=selected_lens,
                template=template,
                tight_mode=True,
            )
            page_count = self.inspect_page_count(html_content)

            while page_count is not None and page_count > 1:
                if projects_list:
                    projects_list.pop()
                elif len(selected_nodes) > 1:
                    # Drop the lowest-scoring bullet
                    lowest = min(
                        selected_nodes, key=lambda n: float(n.get("similarity", 0.0))
                    )
                    selected_nodes.remove(lowest)
                    grouped_exp = self._group_experience_blocks(
                        selected_nodes, refractions_map
                    )
                else:
                    break

                html_content = self.render_html(
                    user=user,
                    grouped_experience=grouped_exp,
                    projects=projects_list,
                    skills=skills_records,
                    selected_lens=selected_lens,
                    template=template,
                    tight_mode=tight_mode,
                )
                page_count = self.inspect_page_count(html_content)

        used_node_uuids = [
            node_records_by_id[str(n["node_id"])].id
            for n in selected_nodes
            if str(n["node_id"]) in node_records_by_id
        ]
        used_project_uuids = [p.id for p in projects_list]
        is_overflowing = bool(page_count is not None and page_count > 1)

        resume_record = ResumeOutput(
            user_id=user.id,
            jd_session_id=jd_session.id,
            lens=selected_lens,
            template=template,
            experience_node_ids=used_node_uuids,
            project_ids=used_project_uuids,
            final_content=html_content,
        )
        db.add(resume_record)
        db.commit()

        logger.info(
            f"Resume generated: id={resume_record.id}, page_count={page_count}, overflowing={is_overflowing}"
        )

        return {
            "resume_id": str(resume_record.id),
            "user_id": str(user.id),
            "jd_session_id": jd_session_id,
            "lens": selected_lens,
            "template": template,
            "nodes_count": len(used_node_uuids),
            "projects_count": len(used_project_uuids),
            "final_content": html_content,
            "page_count": page_count,
            "is_overflowing": is_overflowing,
            "created_at": (
                resume_record.created_at.isoformat()
                if resume_record.created_at
                else None
            ),
        }

    def render_html(
        self,
        user: User,
        grouped_experience: list[dict[str, Any]],
        projects: list[Project],
        skills: list[SkillsProfile],
        selected_lens: str | None = None,  # noqa: ARG002
        template: str = "modern",
        tight_mode: bool = False,
    ) -> str:
        """Render the complete resume HTML document using the specified template."""
        personal_info: dict[str, Any] = dict(user.personal_info or {})
        name = html_lib.escape(str(personal_info.get("name", "Software Engineer")))
        label = str(personal_info.get("label", "") or "")
        email = str(user.email or "")
        phone = str(personal_info.get("phone", "") or "")
        location = str(personal_info.get("location", "") or "")
        linkedin = str(personal_info.get("linkedin", "") or "")
        github = str(personal_info.get("github", "") or "")
        portfolio = str(
            personal_info.get("portfolio", "") or personal_info.get("website", "") or ""
        )

        label_html = (
            f'<div class="headline">{html_lib.escape(label)}</div>' if label else ""
        )

        items: list[str] = []
        if email:
            safe_email = html_lib.escape(email, quote=True)
            items.append(f'<a href="mailto:{safe_email}">{safe_email}</a>')
        if phone:
            items.append(html_lib.escape(phone))
        if location:
            items.append(html_lib.escape(location))
        if linkedin:
            safe_li = _safe_href(linkedin)
            if safe_li:
                items.append(f'<a href="{safe_li}">LinkedIn</a>')
        if github:
            safe_gh = _safe_href(github)
            if safe_gh:
                items.append(f'<a href="{safe_gh}">GitHub</a>')
        if portfolio:
            safe_pf = _safe_href(portfolio)
            if safe_pf:
                items.append(f'<a href="{safe_pf}">Portfolio</a>')
        contact_items = " &bull; ".join(items)

        summary_section = ""
        summary_text = str(user.summary or personal_info.get("summary", "") or "")
        if summary_text:
            summary_section = f"""
            <section id="summary">
              <h2>Professional Summary</h2>
              <p class="summary-text">{html_lib.escape(summary_text)}</p>
            </section>
            """

        exp_blocks: list[str] = []
        for exp in grouped_experience:
            bullets_li = "".join(
                f"<li>{html_lib.escape(str(b))}</li>" for b in exp.get("bullets", [])
            )
            block = f"""
            <div class="job-block">
              <div class="job-header">
                <div class="job-title-company">
                  <span class="company-name">{html_lib.escape(str(exp['company']))}</span> &mdash;
                  <span class="role-title">{html_lib.escape(str(exp['role']))}</span>
                </div>
                <div class="job-date">{html_lib.escape(str(exp.get('duration', '') or ''))}</div>
              </div>
              <ul class="bullets">
                {bullets_li}
              </ul>
            </div>
            """
            exp_blocks.append(block)
        experience_html = (
            "\n".join(exp_blocks)
            if exp_blocks
            else "<p>No experience entries provided.</p>"
        )

        projects_section = ""
        if projects:
            proj_blocks: list[str] = []
            for p in projects:
                tags_str = (
                    f" | <em>{html_lib.escape(', '.join(str(t) for t in p.tags))}</em>"
                    if p.tags
                    else ""
                )
                proj_blocks.append(f"""
                <div class="project-block">
                  <div class="project-header">
                    <span class="company-name">{html_lib.escape(str(p.name))}</span>{tags_str}
                  </div>
                  <ul class="bullets">
                    <li>{html_lib.escape(str(p.description or ''))}</li>
                  </ul>
                </div>
                """)
            projects_section = f"""
            <section id="projects">
              <h2>Key Projects</h2>
              {"".join(proj_blocks)}
            </section>
            """

        skills_section = ""
        if skills:
            categories: dict[str, list[str]] = {}
            for s in skills:
                cat = str(s.category or "Technical Skills")
                categories.setdefault(cat, []).append(str(s.skill_name))

            skill_rows: list[str] = []
            for cat, names in categories.items():
                skill_rows.append(f"""
                <div class="skill-row">
                  <span class="skill-category">{html_lib.escape(cat)}:</span>
                  <span class="skill-items">{html_lib.escape(', '.join(names))}</span>
                </div>
                """)
            skills_section = f"""
            <section id="skills">
              <h2>Technical Skills</h2>
              <div class="skills-grid">
                {"".join(skill_rows)}
              </div>
            </section>
            """

        education_section = ""
        edu_entries = _normalize_education_entries(user)
        if edu_entries:
            edu_blocks: list[str] = []
            for edu in edu_entries:
                degree_html = (
                    f'<span class="company-name">{html_lib.escape(edu["degree"])}</span>'
                    if edu["degree"]
                    else ""
                )
                inst_html = (
                    f'<span class="role-title">{html_lib.escape(edu["institution"])}</span>'
                    if edu["institution"]
                    else ""
                )
                sep = " &mdash; " if degree_html and inst_html else ""
                dur_html = (
                    f'<div class="job-date">{html_lib.escape(edu["duration"])}</div>'
                    if edu["duration"]
                    else ""
                )
                stats_html = (
                    f'<div class="edu-details">{html_lib.escape(edu["stats"])}</div>'
                    if edu["stats"]
                    else ""
                )
                awards_html = ""
                if edu["awards"]:
                    award_lis = "".join(
                        f"<li>{html_lib.escape(a)}</li>" for a in edu["awards"]
                    )
                    awards_html = f'<ul class="bullets">{award_lis}</ul>'
                edu_blocks.append(f"""
                <div class="edu-block">
                  <div class="edu-header">
                    <div class="job-title-company">{degree_html}{sep}{inst_html}</div>
                    {dur_html}
                  </div>
                  {stats_html}
                  {awards_html}
                </div>
                """)
            education_section = f"""
            <section id="education">
              <h2>Education</h2>
              {"".join(edu_blocks)}
            </section>
            """

        exp_title = (
            "Executive Experience"
            if template.lower() == "executive"
            else (
                "Experience"
                if template.lower() in ("classic", "minimal")
                else "Professional Experience"
            )
        )

        body_html = f"""
<header>
  <h1>{name}</h1>
  {label_html}
  <div class="contact-bar">
    {contact_items}
  </div>
</header>

{summary_section}

<section id="experience">
  <h2>{exp_title}</h2>
  {experience_html}
</section>

{projects_section}

{skills_section}

{education_section}
"""
        css = RESUME_CSS_TEMPLATES.get(template.lower(), RESUME_CSS_TEMPLATES["modern"])
        if tight_mode:
            css = f"{css}\n{TIGHT_FIT_CSS}"
        return _build_html_document(css, body_html)

    def re_render_resume_template_with_meta(
        self,
        resume_id: str,
        template: str,
        db: Session,
        auto_fit: bool = False,
    ) -> dict[str, Any]:
        """Re-render an existing resume with a newly selected template and page-count metadata."""
        resume = db.query(ResumeOutput).filter(ResumeOutput.id == resume_id).first()
        if not resume:
            raise ValueError(f"Resume not found: {resume_id}")

        user = db.query(User).filter(User.id == resume.user_id).first()
        if not user:
            raise ValueError(f"User not found: {resume.user_id}")

        nodes: list[ExperienceNode] = []
        if resume.experience_node_ids:
            fetched_nodes = (
                db.query(ExperienceNode)
                .filter(ExperienceNode.id.in_(resume.experience_node_ids))
                .all()
            )
            order_map = {
                str(nid): idx for idx, nid in enumerate(resume.experience_node_ids)
            }
            nodes = sorted(
                fetched_nodes,
                key=lambda n: order_map.get(str(n.id), len(order_map)),
            )

        node_dicts = [
            {
                "node_id": str(n.id),
                "company": str(n.company),
                "role": str(n.role),
                "duration": n.duration or "",
                "start_date": n.start_date,
                "end_date": n.end_date,
                "created_at": n.created_at,
                "raw_text": str(n.raw_text),
                "similarity": 1.0,
            }
            for n in nodes
        ]

        refractions_map: dict[str, str] = {}
        active_lens = getattr(resume, "lens", None)
        if active_lens and resume.experience_node_ids:
            refs = (
                db.query(Refraction)
                .filter(
                    Refraction.user_id == user.id,
                    Refraction.lens == active_lens,
                    Refraction.source_id.in_(resume.experience_node_ids),
                )
                .all()
            )
            refractions_map = {str(r.source_id): str(r.reframed_text) for r in refs}

        projects: list[Project] = []
        if resume.project_ids:
            projects = (
                db.query(Project).filter(Project.id.in_(resume.project_ids)).all()
            )

        skills = db.query(SkillsProfile).filter(SkillsProfile.user_id == user.id).all()

        grouped_exp = self._group_experience_blocks(node_dicts, refractions_map)
        new_html = self.render_html(
            user=user,
            grouped_experience=grouped_exp,
            projects=projects,
            skills=skills,
            selected_lens=active_lens,
            template=template,
            tight_mode=False,
        )
        page_count = self.inspect_page_count(new_html)

        if auto_fit and page_count is not None and page_count > 1:
            new_html = self.render_html(
                user=user,
                grouped_experience=grouped_exp,
                projects=projects,
                skills=skills,
                selected_lens=active_lens,
                template=template,
                tight_mode=True,
            )
            page_count = self.inspect_page_count(new_html)

            while page_count is not None and page_count > 1:
                if projects:
                    projects.pop()
                elif len(node_dicts) > 1:
                    node_dicts.pop()
                    grouped_exp = self._group_experience_blocks(
                        node_dicts, refractions_map
                    )
                else:
                    break
                new_html = self.render_html(
                    user=user,
                    grouped_experience=grouped_exp,
                    projects=projects,
                    skills=skills,
                    selected_lens=active_lens,
                    template=template,
                    tight_mode=True,
                )
                page_count = self.inspect_page_count(new_html)

        resume.template = template
        resume.final_content = new_html
        db.commit()

        jd_session_id = getattr(resume, "jd_session_id", None)
        return {
            "resume_id": str(resume.id),
            "user_id": str(resume.user_id),
            "jd_session_id": str(jd_session_id) if jd_session_id else None,
            "lens": active_lens,
            "template": template,
            "final_content": new_html,
            "page_count": page_count,
            "is_overflowing": bool(page_count is not None and page_count > 1),
            "created_at": resume.created_at.isoformat() if resume.created_at else None,
        }

    def re_render_resume_template(
        self,
        resume_id: str,
        template: str,
        db: Session,
    ) -> str:
        """Re-render an existing resume with a newly selected style template."""
        res = self.re_render_resume_template_with_meta(
            resume_id=resume_id,
            template=template,
            db=db,
        )
        return str(res["final_content"])

    def render_pdf(self, html_content: str) -> bytes:
        """Render HTML string to PDF bytes using WeasyPrint (SSRF-protected) with pydyf fallback."""
        validate_html_resource_urls(html_content)
        try:
            doc = self._render_weasyprint_document(html_content)
            return bytes(doc.write_pdf())
        except UnsafeURLError:
            raise
        except (ImportError, OSError, RuntimeError) as e:
            logger.warning(
                f"WeasyPrint unavailable ({e}), using pure-Python PDF fallback."
            )
            return self._render_pdf_fallback(html_content)

    def _render_pdf_fallback(self, html_content: str) -> bytes:
        """Pure-Python PDF generator fallback using pydyf when GTK3/Pango is unavailable."""
        import pydyf

        text_content = re.sub(r"<[^>]+>", " ", html_content)
        lines = [line.strip() for line in text_content.splitlines() if line.strip()]

        doc = pydyf.PDF()
        stream_commands = [b"BT /F1 10 Tf 50 750 Td"]
        for line in lines[:50]:
            safe_line = re.sub(r"[\\()]", "", line)[:90]
            stream_commands.append(
                f"({safe_line}) Tj 0 -14 Td".encode("latin-1", errors="replace")
            )

        stream_commands.append(b"ET")
        stream = pydyf.Stream(stream_commands)
        doc.add_page(stream)

        out = io.BytesIO()
        doc.write(out)
        return out.getvalue()


# Module-level singleton
resume_service = ResumeService()
