"""
Convert a parsed CanvasCourse into a self-contained folder of HTML files.

Output structure
----------------
<CourseTitle>/
├── index.html
├── assets/style.css
├── files/                       extracted web_resources attachments
├── 01_Module_Name/
│   ├── index.html               module item list + completion requirements
│   ├── 01_Assignment_Title.html (with rubric table if present)
│   ├── 02_Discussion_Title.html
│   ├── 03_Quiz_Title.html       (with all questions + answers)
│   └── 04_Page_Title.html
└── 99_Uncategorized/
"""

import os
import re
import unicodedata
import zipfile
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from .models import (
    Assignment, CanvasCourse, Discussion, ExternalUrl,
    Module, ModuleRequirement, Page, Quiz, QuizQuestion, Rubric,
)

try:
    from bs4 import BeautifulSoup
    _BS4 = True
except ImportError:
    _BS4 = False

# ---------------------------------------------------------------------------
# Stylesheet
# ---------------------------------------------------------------------------

_CSS = """\
:root {
  --c-assign: #2d9e5f;
  --c-discuss: #2d7fd4;
  --c-quiz: #d46d2d;
  --c-page: #7b3dc4;
  --c-link: #0d9488;
  --c-bg: #f7f8fa;
  --c-surface: #ffffff;
  --c-border: #dde1e7;
  --c-text: #1a1d23;
  --c-muted: #6b7280;
  --c-accent: #1a56db;
}

*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  font-size: 16px; line-height: 1.6; color: var(--c-text); background: var(--c-bg);
}

/* ── Header ── */
.site-header { background: var(--c-surface); border-bottom: 1px solid var(--c-border); padding: 12px 0; }
.site-header .wrap { max-width: 900px; margin: 0 auto; padding: 0 20px; }

/* ── Breadcrumb ── */
.breadcrumb { font-size: .82rem; color: var(--c-muted); display: flex; flex-wrap: wrap; align-items: center; gap: 4px; }
.breadcrumb a { color: var(--c-accent); text-decoration: none; }
.breadcrumb a:hover { text-decoration: underline; }
.breadcrumb .sep { color: var(--c-border); }

/* ── Layout ── */
.wrap { max-width: 900px; margin: 0 auto; padding: 0 20px; }
main.wrap { padding-top: 28px; padding-bottom: 48px; }

/* ── Page title ── */
h1.page-title { font-size: 1.65rem; font-weight: 700; margin: 10px 0 16px; }

/* ── Badges ── */
.badge {
  display: inline-block; padding: 2px 9px; border-radius: 4px;
  font-size: .7rem; font-weight: 700; letter-spacing: .04em;
  text-transform: uppercase; color: #fff; vertical-align: middle;
}
.badge-assignment { background: var(--c-assign); }
.badge-discussion { background: var(--c-discuss); }
.badge-quiz       { background: var(--c-quiz); }
.badge-page       { background: var(--c-page); }
.badge-link       { background: var(--c-link); }

/* ── Meta grid ── */
.meta-grid { display: grid; grid-template-columns: 130px 1fr; gap: 6px 12px; margin: 14px 0; font-size: .9rem; }
.meta-label { color: var(--c-muted); font-weight: 600; }

/* ── Callout ── */
.callout { border-left: 4px solid var(--c-quiz); background: #fff7ed; padding: 12px 16px;
           border-radius: 0 6px 6px 0; margin: 16px 0; font-size: .9rem; }
.callout strong { display: block; margin-bottom: 4px; }
.callout-info { border-left-color: var(--c-discuss); background: #eff6ff; }

/* ── Content body ── */
.content-body { margin-top: 20px; padding-top: 16px; border-top: 1px solid var(--c-border); line-height: 1.75; }
.content-body h1,.content-body h2,.content-body h3,
.content-body h4,.content-body h5,.content-body h6 { margin: 1.2em 0 .4em; font-weight: 600; }
.content-body p  { margin-bottom: .8em; }
.content-body ul,.content-body ol { padding-left: 1.5em; margin-bottom: .8em; }
.content-body a  { color: var(--c-accent); }
.content-body img { max-width: 100%; height: auto; border-radius: 4px; }
.content-body pre { background: #f3f4f6; padding: 12px; border-radius: 6px; overflow-x: auto; font-size: .875rem; }
.content-body code { font-family: monospace; background: #f3f4f6; padding: 1px 4px; border-radius: 3px; font-size: .875em; }
.content-body table { border-collapse: collapse; width: 100%; margin-bottom: .8em; }
.content-body th, .content-body td { border: 1px solid var(--c-border); padding: 6px 10px; }
.content-body th { background: #f3f4f6; font-weight: 600; }

/* ── Section heading ── */
h2.section-heading { font-size: 1rem; font-weight: 700; color: var(--c-muted);
                     text-transform: uppercase; letter-spacing: .07em; margin: 28px 0 10px; }

/* ── Rubric ── */
.rubric-table { width: 100%; border-collapse: collapse; font-size: .875rem; margin-top: 8px; }
.rubric-table th { background: #f3f4f6; font-weight: 600; padding: 8px 10px;
                   border: 1px solid var(--c-border); text-align: left; }
.rubric-table td { padding: 8px 10px; border: 1px solid var(--c-border); vertical-align: top; }
.rubric-table .crit-name { font-weight: 600; min-width: 130px; background: #fafafa; }
.rubric-table .rating-pts { font-weight: 700; color: var(--c-assign); white-space: nowrap; }
.rubric-table .rating-desc { color: var(--c-muted); font-size: .8rem; }

/* ── Quiz questions ── */
.question-list { list-style: none; margin-top: 8px; }
.question { background: var(--c-surface); border: 1px solid var(--c-border);
            border-radius: 8px; padding: 16px 18px; margin-bottom: 14px; }
.q-header { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }
.q-num { font-weight: 700; color: var(--c-muted); font-size: .85rem; }
.q-type { font-size: .72rem; font-weight: 700; text-transform: uppercase;
          letter-spacing: .05em; color: var(--c-quiz); }
.q-pts { margin-left: auto; font-size: .8rem; color: var(--c-muted); }
.q-text { font-size: .95rem; line-height: 1.6; margin-bottom: 12px; }
.q-text p { margin-bottom: .4em; }
.q-choices { list-style: none; display: flex; flex-direction: column; gap: 6px; }
.q-choice { display: flex; align-items: flex-start; gap: 8px; font-size: .9rem; padding: 6px 10px;
            border-radius: 6px; border: 1px solid var(--c-border); background: #fafafa; }
.q-choice.correct { border-color: var(--c-assign); background: #f0fdf4; font-weight: 600; }
.q-choice .choice-mark { min-width: 16px; font-size: .9rem; }
.q-answer { margin-top: 10px; padding: 8px 12px; background: #f0fdf4;
            border: 1px solid var(--c-assign); border-radius: 6px; font-size: .875rem; }
.q-answer strong { color: var(--c-assign); }
.q-essay-note { margin-top: 8px; padding: 8px 12px; background: #f8fafc;
                border: 1px solid var(--c-border); border-radius: 6px;
                font-size: .8rem; color: var(--c-muted); font-style: italic; }

/* ── Module requirements ── */
.req-box { background: var(--c-surface); border: 1px solid var(--c-border);
           border-radius: 8px; padding: 14px 18px; margin-bottom: 20px; }
.req-box h3 { font-size: .9rem; font-weight: 700; text-transform: uppercase;
              letter-spacing: .06em; color: var(--c-muted); margin-bottom: 10px; }
.req-list { list-style: none; display: flex; flex-direction: column; gap: 6px; }
.req-item { display: flex; align-items: center; gap: 8px; font-size: .875rem; }
.req-icon { font-size: .9rem; }
.req-badge { font-size: .7rem; font-weight: 700; text-transform: uppercase;
             padding: 1px 7px; border-radius: 10px; color: #fff; white-space: nowrap; }
.req-must_view       { background: #6b7280; }
.req-must_submit     { background: var(--c-assign); }
.req-must_contribute { background: var(--c-discuss); }
.req-must_score_above{ background: var(--c-quiz); }
.req-must_mark_done  { background: var(--c-page); }
.req-sequential { font-size: .8rem; color: var(--c-muted); margin-top: 8px;
                  padding-top: 8px; border-top: 1px solid var(--c-border); }
.req-prereqs { font-size: .8rem; color: var(--c-muted); margin-top: 4px; }

/* ── External URL ── */
.link-block { display: block; margin-top: 20px; padding: 18px 20px;
              border: 2px solid var(--c-link); border-radius: 8px; text-decoration: none;
              color: var(--c-text); transition: background .15s; }
.link-block:hover { background: #f0fdfa; }
.link-label { font-size: .8rem; color: var(--c-link); font-weight: 600;
              text-transform: uppercase; letter-spacing: .05em; }
.link-url { font-family: monospace; font-size: .9rem; color: var(--c-accent);
            word-break: break-all; margin-top: 4px; }
.link-title { font-size: 1.1rem; font-weight: 600; margin-top: 6px; }

/* ── Prev / Next ── */
.prev-next { display: flex; justify-content: space-between; margin-top: 32px;
             padding-top: 16px; border-top: 1px solid var(--c-border); gap: 12px; }
.prev-next a { display: inline-block; padding: 6px 16px; border: 1px solid var(--c-border);
               border-radius: 6px; font-size: .875rem; color: var(--c-accent);
               text-decoration: none; background: var(--c-surface); }
.prev-next a:hover { background: #eff6ff; }
.prev-next .disabled { padding: 6px 16px; font-size: .875rem; color: var(--c-muted); }

/* ── Module item list ── */
.item-list { list-style: none; margin-top: 16px; }
.item-list li { display: flex; align-items: center; gap: 10px; padding: 11px 0;
                border-bottom: 1px solid var(--c-border); font-size: .95rem; }
.item-list li:first-child { border-top: 1px solid var(--c-border); }
.item-list a { color: var(--c-text); text-decoration: none; flex: 1; }
.item-list a:hover { color: var(--c-accent); text-decoration: underline; }

/* ── Module card grid ── */
.module-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px,1fr));
               gap: 16px; margin-top: 20px; }
.module-card { background: var(--c-surface); border: 1px solid var(--c-border);
               border-radius: 8px; padding: 16px 18px; text-decoration: none;
               color: var(--c-text); display: block; transition: box-shadow .15s; }
.module-card:hover { box-shadow: 0 4px 14px rgba(0,0,0,.08); }
.module-card h2 { font-size: 1rem; font-weight: 600; margin-bottom: 6px; }
.module-card .card-meta { font-size: .8rem; color: var(--c-muted); }

/* ── Course description ── */
.course-description { background: var(--c-surface); border: 1px solid var(--c-border);
                      border-radius: 8px; padding: 16px 20px; margin-bottom: 24px;
                      font-size: .95rem; line-height: 1.7; }

/* ── Responsive ── */
@media (max-width: 600px) {
  h1.page-title { font-size: 1.3rem; }
  .meta-grid { grid-template-columns: 1fr; }
  .module-grid { grid-template-columns: 1fr; }
  .prev-next { flex-direction: column; }
  .prev-next a, .prev-next .disabled { text-align: center; }
  .rubric-table { font-size: .78rem; }
}
"""

# ---------------------------------------------------------------------------
# Filename helpers
# ---------------------------------------------------------------------------

def _safe_filename(text: str, max_len: int = 60) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_str = nfkd.encode("ascii", "ignore").decode("ascii")
    clean = re.sub(r"[^\w\s-]", "", ascii_str)
    clean = re.sub(r"[\s_]+", "_", clean.strip()).strip("_-")
    return clean[:max_len] or "untitled"


def _module_dir(position: int, title: str) -> str:
    return f"{position:02d}_{_safe_filename(title)}"


def _item_file(position: int, title: str) -> str:
    return f"{position:02d}_{_safe_filename(title)}.html"


# ---------------------------------------------------------------------------
# HTML helpers
# ---------------------------------------------------------------------------

def _esc(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;")
                .replace(">", "&gt;").replace('"', "&quot;"))


def _html_page(title: str, breadcrumbs: List[Tuple[str, str]],
               body: str, stylesheet: str = "assets/style.css") -> str:
    crumb_parts = []
    for i, (label, href) in enumerate(breadcrumbs):
        if i > 0:
            crumb_parts.append('<span class="sep">›</span>')
        if href and i < len(breadcrumbs) - 1:
            crumb_parts.append(f'<a href="{href}">{_esc(label)}</a>')
        else:
            crumb_parts.append(f'<span>{_esc(label)}</span>')

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{_esc(title)}</title>
<link rel="stylesheet" href="{stylesheet}">
</head>
<body>
<header class="site-header">
  <div class="wrap">
    <nav class="breadcrumb">{" ".join(crumb_parts)}</nav>
  </div>
</header>
<main class="wrap">
{body}
</main>
</body>
</html>"""


def _badge(kind: str) -> str:
    labels = {"assignment": "Assignment", "discussion": "Discussion",
              "quiz": "Quiz", "page": "Page", "link": "Link"}
    return f'<span class="badge badge-{kind}">{labels.get(kind, kind)}</span>'


def _prev_next(prev_href: Optional[str], next_href: Optional[str]) -> str:
    prev = (f'<a href="{prev_href}">← Previous</a>' if prev_href
            else '<span class="disabled">← Previous</span>')
    nxt = (f'<a href="{next_href}">Next →</a>' if next_href
           else '<span class="disabled">Next →</span>')
    return f'<nav class="prev-next">{prev}{nxt}</nav>'


def _format_date(iso: Optional[str]) -> str:
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        try:
            return dt.strftime("%-B %-d, %Y at %-I:%M %p")
        except ValueError:
            return dt.strftime("%B %d, %Y at %I:%M %p")
    except (ValueError, AttributeError):
        return iso


def _sanitize_html(raw: str, depth: int = 1) -> str:
    """Extract body content from a Canvas HTML document and fix file links."""
    if not raw:
        return ""
    # Rewrite Canvas file base token to local files/ folder
    prefix = "../" * depth
    html = raw.replace("$IMS-CC-FILEBASE$/web_resources/", f"{prefix}files/")
    html = html.replace("$IMS-CC-FILEBASE$/", f"{prefix}files/")
    html = html.replace("$IMS-CC-FILEBASE$", f"{prefix}files")

    if _BS4:
        soup = BeautifulSoup(html, "lxml")
        body = soup.find("body")
        if body:
            return body.decode_contents()
        return soup.get_text(separator="\n")

    html = re.sub(r"(?is)<html[^>]*>.*?<body[^>]*>", "", html)
    html = re.sub(r"(?is)</body>.*</html>", "", html)
    html = re.sub(r"(?is)<head>.*?</head>", "", html)
    return html.strip()


# ---------------------------------------------------------------------------
# Rubric renderer
# ---------------------------------------------------------------------------

def _render_rubric(rubric: Rubric) -> str:
    if not rubric.criteria:
        return ""

    # Collect all unique rating descriptions across criteria for column headers
    # Use each criterion's own ratings as columns
    rows = ""
    for crit in rubric.criteria:
        cells = ""
        for rating in crit.ratings:
            pts = int(rating.points) if rating.points == int(rating.points) else rating.points
            detail_html = f'<div class="rating-desc">{_esc(rating.detail)}</div>' if rating.detail else ""
            cells += (f'<td><strong>{_esc(rating.description)}</strong> '
                      f'<span class="rating-pts">({pts} pts)</span>'
                      f'{detail_html}</td>')
        long = f'<div class="rating-desc" style="margin-top:4px">{_esc(crit.long_description)}</div>' if crit.long_description else ""
        crit_pts = int(crit.points) if crit.points == int(crit.points) else crit.points
        rows += (f'<tr><td class="crit-name">{_esc(crit.description)}'
                 f'<div class="rating-pts">{crit_pts} pts</div>{long}</td>{cells}</tr>')

    pts = int(rubric.points_possible) if rubric.points_possible == int(rubric.points_possible) else rubric.points_possible
    return f"""
<h2 class="section-heading">Rubric — {_esc(rubric.title)} ({pts} pts)</h2>
<div style="overflow-x:auto">
<table class="rubric-table">
<tbody>{rows}</tbody>
</table>
</div>"""


# ---------------------------------------------------------------------------
# Quiz question renderer
# ---------------------------------------------------------------------------

_Q_TYPE_LABELS = {
    "multiple_choice": "Multiple Choice",
    "multiple_choice_question": "Multiple Choice",
    "true_false": "True / False",
    "true_false_question": "True / False",
    "essay": "Essay",
    "essay_question": "Essay",
    "short_answer": "Short Answer",
    "short_answer_question": "Short Answer",
    "fill_in_multiple_blanks": "Fill in the Blank",
    "fill_in_multiple_blanks_question": "Fill in the Blank",
    "multiple_answers": "Multiple Select",
    "multiple_answers_question": "Multiple Select",
    "matching": "Matching",
    "matching_question": "Matching",
}


def _render_quiz_questions(questions: List[QuizQuestion]) -> str:
    if not questions:
        return ""

    items_html = ""
    for i, q in enumerate(questions, start=1):
        q_label = _Q_TYPE_LABELS.get(q.question_type, q.question_type.replace("_", " ").title())
        pts_label = f"{int(q.points) if q.points == int(q.points) else q.points} pt{'s' if q.points != 1 else ''}"
        q_text = _sanitize_html(q.text) if q.text else "(no question text)"

        # Answer section
        answer_html = ""
        if q.choices:
            choices_html = ""
            for choice in q.choices:
                mark = "✓" if choice.is_correct else "○"
                cls = "q-choice correct" if choice.is_correct else "q-choice"
                choice_text = _sanitize_html(choice.text) if choice.text else choice.identifier
                choices_html += f'<li class="{cls}"><span class="choice-mark">{mark}</span>{choice_text}</li>'
            answer_html = f'<ul class="q-choices">{choices_html}</ul>'
        elif q.correct_text:
            answer_html = f'<div class="q-answer"><strong>Answer:</strong> {_esc(q.correct_text)}</div>'
        elif q.question_type in ("essay", "essay_question"):
            answer_html = '<div class="q-essay-note">Manually graded — no auto-answer</div>'

        items_html += f"""<li class="question">
  <div class="q-header">
    <span class="q-num">Q{i}</span>
    <span class="q-type">{_esc(q_label)}</span>
    <span class="q-pts">{pts_label}</span>
  </div>
  <div class="q-text">{q_text}</div>
  {answer_html}
</li>"""

    return f"""
<h2 class="section-heading">Questions ({len(questions)})</h2>
<ol class="question-list">{items_html}</ol>"""


# ---------------------------------------------------------------------------
# Module requirements renderer
# ---------------------------------------------------------------------------

_REQ_LABELS = {
    "must_view":        ("👁", "Must View"),
    "must_submit":      ("✏️", "Must Submit"),
    "must_contribute":  ("💬", "Must Contribute"),
    "must_score_above": ("🎯", "Min Score"),
    "must_mark_done":   ("✅", "Mark Done"),
}


def _render_module_requirements(module: Module) -> str:
    if not module.requirements and not module.prerequisite_module_identifiers:
        return ""

    items_html = ""
    for req in module.requirements:
        icon, label = _REQ_LABELS.get(req.req_type, ("•", req.req_type.replace("_", " ").title()))
        score_part = f" ({int(req.min_score) if req.min_score == int(req.min_score) else req.min_score}%)" if req.min_score else ""
        items_html += (f'<li class="req-item"><span class="req-icon">{icon}</span>'
                       f'{_esc(req.item_title)}'
                       f'<span class="req-badge req-{req.req_type}">{label}{score_part}</span></li>')

    seq_html = ""
    if module.sequential:
        seq_html = '<p class="req-sequential">⚠️ Items must be completed in order</p>'

    prereq_html = ""
    if module.prerequisite_module_identifiers:
        prereq_html = f'<p class="req-prereqs">🔒 Requires completion of a previous module</p>'

    return f"""<div class="req-box">
  <h3>Completion Requirements</h3>
  <ul class="req-list">{items_html}</ul>
  {seq_html}{prereq_html}
</div>"""


# ---------------------------------------------------------------------------
# Per-content-type page renderers
# ---------------------------------------------------------------------------

def _meta_grid(rows: str) -> str:
    return f'<div class="meta-grid">{rows}</div>' if rows else ""


def _pts_str(pts: Optional[float]) -> str:
    if pts is None:
        return ""
    return str(int(pts)) if pts == int(pts) else str(pts)


def _render_assignment(item: Assignment, course_title: str, module_title: str,
                        prev_href: Optional[str], next_href: Optional[str],
                        rubric: Optional[Rubric] = None) -> str:
    meta = ""
    if item.due_at:
        meta += f'<div class="meta-label">Due</div><div>{_esc(_format_date(item.due_at))}</div>'
    if item.points_possible is not None:
        meta += f'<div class="meta-label">Points</div><div>{_pts_str(item.points_possible)}</div>'

    desc_html = f'<div class="content-body">{_sanitize_html(item.description)}</div>' if item.description else ""
    rubric_html = _render_rubric(rubric) if rubric else ""

    body = f"""
{_badge("assignment")}
<h1 class="page-title">{_esc(item.title)}</h1>
{_meta_grid(meta)}
{desc_html}
{rubric_html}
{_prev_next(prev_href, next_href)}
"""
    return _html_page(
        item.title,
        [(course_title, "../index.html"), (module_title, "index.html"), (item.title, "")],
        body, stylesheet="../assets/style.css",
    )


def _render_discussion(item: Discussion, course_title: str, module_title: str,
                        prev_href: Optional[str], next_href: Optional[str]) -> str:
    desc_html = f'<div class="content-body">{_sanitize_html(item.description)}</div>' if item.description else ""
    body = f"""
{_badge("discussion")}
<h1 class="page-title">{_esc(item.title)}</h1>
{desc_html}
{_prev_next(prev_href, next_href)}
"""
    return _html_page(
        item.title,
        [(course_title, "../index.html"), (module_title, "index.html"), (item.title, "")],
        body, stylesheet="../assets/style.css",
    )


def _render_quiz(item: Quiz, course_title: str, module_title: str,
                  prev_href: Optional[str], next_href: Optional[str]) -> str:
    meta = ""
    if item.due_at:
        meta += f'<div class="meta-label">Due</div><div>{_esc(_format_date(item.due_at))}</div>'
    if item.points_possible is not None:
        meta += f'<div class="meta-label">Points</div><div>{_pts_str(item.points_possible)}</div>'
    if item.questions:
        meta += f'<div class="meta-label">Questions</div><div>{len(item.questions)}</div>'

    desc_html = f'<div class="content-body">{_sanitize_html(item.description)}</div>' if item.description else ""
    questions_html = _render_quiz_questions(item.questions)

    forms_note = ""
    if not item.questions:
        forms_note = """<div class="callout">
  <strong>Google Classroom note</strong>
  Re-create quiz questions in <a href="https://forms.google.com" target="_blank">Google Forms</a>
  and attach the form to the assignment.
</div>"""

    body = f"""
{_badge("quiz")}
<h1 class="page-title">{_esc(item.title)}</h1>
{_meta_grid(meta)}
{forms_note}
{desc_html}
{questions_html}
{_prev_next(prev_href, next_href)}
"""
    return _html_page(
        item.title,
        [(course_title, "../index.html"), (module_title, "index.html"), (item.title, "")],
        body, stylesheet="../assets/style.css",
    )


def _render_page(item: Page, course_title: str, module_title: str,
                  prev_href: Optional[str], next_href: Optional[str]) -> str:
    content_html = f'<div class="content-body">{_sanitize_html(item.content)}</div>' if item.content else ""
    body = f"""
{_badge("page")}
<h1 class="page-title">{_esc(item.title)}</h1>
{content_html}
{_prev_next(prev_href, next_href)}
"""
    return _html_page(
        item.title,
        [(course_title, "../index.html"), (module_title, "index.html"), (item.title, "")],
        body, stylesheet="../assets/style.css",
    )


def _render_external_url(item: ExternalUrl, course_title: str, module_title: str,
                          prev_href: Optional[str], next_href: Optional[str]) -> str:
    link_block = ""
    if item.url:
        link_block = f"""<a class="link-block" href="{_esc(item.url)}" target="_blank" rel="noopener">
  <div class="link-label">External Link</div>
  <div class="link-url">{_esc(item.url)}</div>
  <div class="link-title">{_esc(item.title)}</div>
</a>"""
    body = f"""
{_badge("link")}
<h1 class="page-title">{_esc(item.title)}</h1>
{link_block}
{_prev_next(prev_href, next_href)}
"""
    return _html_page(
        item.title,
        [(course_title, "../index.html"), (module_title, "index.html"), (item.title, "")],
        body, stylesheet="../assets/style.css",
    )


# ---------------------------------------------------------------------------
# Index renderers
# ---------------------------------------------------------------------------

def _render_module_index(module: Module, items: List[Tuple[str, str, str]],
                          course_title: str) -> str:
    req_html = _render_module_requirements(module)

    if items:
        rows = "".join(
            f'<li>{_badge(kind)}<a href="{fname}">{_esc(title)}</a></li>'
            for kind, title, fname in items
        )
        list_html = f'<ul class="item-list">{rows}</ul>'
    else:
        list_html = '<p style="color:var(--c-muted);margin-top:16px">No items in this module.</p>'

    body = f"""
<h1 class="page-title">{_esc(module.title)}</h1>
{req_html}
{list_html}
<div class="prev-next" style="justify-content:flex-start;margin-top:24px">
  <a href="../index.html">← Back to course</a>
</div>
"""
    return _html_page(
        module.title,
        [(course_title, "../index.html"), (module.title, "")],
        body, stylesheet="../assets/style.css",
    )


def _render_course_index(course: CanvasCourse,
                          module_entries: List[Tuple[Module, str, int]],
                          uncategorized_count: int) -> str:
    desc_html = f'<div class="course-description">{_esc(course.info.description)}</div>' if course.info.description else ""

    cards = ""
    for module, dir_name, count in module_entries:
        noun = "item" if count == 1 else "items"
        req_note = f' · {len(module.requirements)} requirements' if module.requirements else ""
        cards += f"""<a class="module-card" href="{dir_name}/index.html">
  <h2>{_esc(module.title)}</h2>
  <div class="card-meta">{count} {noun}{_esc(req_note)}</div>
</a>"""

    if uncategorized_count:
        noun = "item" if uncategorized_count == 1 else "items"
        cards += f"""<a class="module-card" href="99_Uncategorized/index.html">
  <h2>Uncategorized</h2>
  <div class="card-meta">{uncategorized_count} {noun}</div>
</a>"""

    grid = f'<div class="module-grid">{cards}</div>' if cards else \
           '<p style="color:var(--c-muted);margin-top:16px">No modules found.</p>'

    body = f"""
<h1 class="page-title">{_esc(course.info.title)}</h1>
{desc_html}
<h2 class="section-heading">Modules</h2>
{grid}
"""
    return _html_page(
        course.info.title,
        [(course.info.title, "")],
        body, stylesheet="assets/style.css",
    )


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

_TYPE_ORDER = {"assignment": 0, "discussion": 1, "quiz": 2, "page": 3, "link": 4}


class HTMLExporter:
    """
    Generate a self-contained HTML folder from a parsed CanvasCourse.

    Parameters
    ----------
    course     : Parsed course object.
    output_dir : Parent directory; the course folder is created inside it.
    imscc_path : Optional path to the original .imscc file; when supplied,
                 web_resources/* files are extracted to a local files/ folder.
    """

    def __init__(self, course: CanvasCourse, output_dir: str = ".",
                 imscc_path: Optional[str] = None) -> None:
        self.course = course
        self.output_dir = output_dir
        self.imscc_path = imscc_path

    def export(self) -> str:
        c = self.course
        course_root = os.path.join(self.output_dir, _safe_filename(c.info.title))
        os.makedirs(os.path.join(course_root, "assets"), exist_ok=True)

        with open(os.path.join(course_root, "assets", "style.css"), "w", encoding="utf-8") as fh:
            fh.write(_CSS)

        # Extract file attachments from the zip
        if self.imscc_path and c.attachment_paths:
            self._extract_files(course_root)

        # Group items by module
        buckets: Dict[Optional[str], List[Tuple[str, object]]] = {}
        for item in c.assignments:
            buckets.setdefault(item.module_identifier, []).append(("assignment", item))
        for item in c.discussions:
            buckets.setdefault(item.module_identifier, []).append(("discussion", item))
        for item in c.quizzes:
            buckets.setdefault(item.module_identifier, []).append(("quiz", item))
        for item in c.pages:
            buckets.setdefault(item.module_identifier, []).append(("page", item))
        for item in c.external_urls:
            buckets.setdefault(item.module_identifier, []).append(("link", item))

        def _sort_key(pair):
            _, item = pair
            return (getattr(item, "position", 0), _TYPE_ORDER.get(pair[0], 9))

        module_entries = []

        for mod_pos, module in enumerate(c.modules, start=1):
            items = sorted(buckets.get(module.identifier, []), key=_sort_key)
            dir_name = _module_dir(mod_pos, module.title)
            mod_dir = os.path.join(course_root, dir_name)
            os.makedirs(mod_dir, exist_ok=True)

            file_entries: List[Tuple[str, str, str]] = []
            for item_pos, (kind, item) in enumerate(items, start=1):
                file_entries.append((kind, item.title, _item_file(item_pos, item.title)))

            for idx, (kind, item) in enumerate(items):
                fname = file_entries[idx][2]
                prev_href = file_entries[idx - 1][2] if idx > 0 else None
                next_href = file_entries[idx + 1][2] if idx < len(items) - 1 else None
                html = self._render_item(kind, item, c.info.title, module.title,
                                         prev_href, next_href, c.rubrics)
                with open(os.path.join(mod_dir, fname), "w", encoding="utf-8") as fh:
                    fh.write(html)

            with open(os.path.join(mod_dir, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(_render_module_index(module, file_entries, c.info.title))

            module_entries.append((module, dir_name, len(items)))

        # Uncategorized
        uncat = sorted(buckets.get(None, []), key=_sort_key)
        if uncat:
            mod_dir = os.path.join(course_root, "99_Uncategorized")
            os.makedirs(mod_dir, exist_ok=True)
            file_entries = []
            for item_pos, (kind, item) in enumerate(uncat, start=1):
                file_entries.append((kind, item.title, _item_file(item_pos, item.title)))
            for idx, (kind, item) in enumerate(uncat):
                fname = file_entries[idx][2]
                prev_href = file_entries[idx - 1][2] if idx > 0 else None
                next_href = file_entries[idx + 1][2] if idx < len(uncat) - 1 else None
                html = self._render_item(kind, item, c.info.title, "Uncategorized",
                                         prev_href, next_href, c.rubrics)
                with open(os.path.join(mod_dir, fname), "w", encoding="utf-8") as fh:
                    fh.write(html)
            dummy = Module(identifier="", title="Uncategorized", position=99)
            with open(os.path.join(mod_dir, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(_render_module_index(dummy, file_entries, c.info.title))

        with open(os.path.join(course_root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(_render_course_index(c, module_entries, len(uncat)))

        return os.path.abspath(course_root)

    def _extract_files(self, course_root: str) -> None:
        files_dir = os.path.join(course_root, "files")
        os.makedirs(files_dir, exist_ok=True)
        with zipfile.ZipFile(self.imscc_path, "r") as zf:
            for path in self.course.attachment_paths:
                filename = os.path.basename(path)
                if not filename:
                    continue
                try:
                    data = zf.read(path)
                    with open(os.path.join(files_dir, filename), "wb") as fh:
                        fh.write(data)
                except KeyError:
                    pass

    def _render_item(self, kind: str, item, course_title: str, module_title: str,
                      prev_href: Optional[str], next_href: Optional[str],
                      rubrics: Dict[str, "Rubric"]) -> str:
        if kind == "assignment":
            rubric = rubrics.get(item.rubric_identifier or "") if item.rubric_identifier else None
            return _render_assignment(item, course_title, module_title, prev_href, next_href, rubric)
        if kind == "discussion":
            return _render_discussion(item, course_title, module_title, prev_href, next_href)
        if kind == "quiz":
            return _render_quiz(item, course_title, module_title, prev_href, next_href)
        if kind == "page":
            return _render_page(item, course_title, module_title, prev_href, next_href)
        if kind == "link":
            return _render_external_url(item, course_title, module_title, prev_href, next_href)
        raise ValueError(f"Unknown kind: {kind}")
