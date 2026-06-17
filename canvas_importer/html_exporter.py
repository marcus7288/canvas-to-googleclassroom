"""
Convert a parsed CanvasCourse into a self-contained folder of HTML files.

Output structure
----------------
<CourseTitle>/
├── index.html                   course overview, module list
├── assets/
│   └── style.css
├── 01_Module_Name/
│   ├── index.html               module item list
│   ├── 01_Assignment_Title.html
│   ├── 02_Discussion_Title.html
│   └── 03_Page_Title.html
├── 02_Another_Module/
│   └── ...
└── 99_Uncategorized/            items with no module (omitted if empty)
    └── ...
"""

import os
import re
import unicodedata
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from .models import Assignment, CanvasCourse, Discussion, ExternalUrl, Module, Page, Quiz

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
  font-size: 16px;
  line-height: 1.6;
  color: var(--c-text);
  background: var(--c-bg);
}

/* ── Header ── */
.site-header {
  background: var(--c-surface);
  border-bottom: 1px solid var(--c-border);
  padding: 12px 0;
}
.site-header .wrap { max-width: 860px; margin: 0 auto; padding: 0 20px; }

/* ── Breadcrumb ── */
.breadcrumb { font-size: 0.82rem; color: var(--c-muted); display: flex;
              flex-wrap: wrap; align-items: center; gap: 4px; }
.breadcrumb a { color: var(--c-accent); text-decoration: none; }
.breadcrumb a:hover { text-decoration: underline; }
.breadcrumb .sep { color: var(--c-border); }

/* ── Page wrapper ── */
.wrap { max-width: 860px; margin: 0 auto; padding: 0 20px; }
main.wrap { padding-top: 28px; padding-bottom: 48px; }

/* ── Page title ── */
h1.page-title { font-size: 1.65rem; font-weight: 700; margin: 10px 0 16px; }

/* ── Badges ── */
.badge {
  display: inline-block;
  padding: 2px 9px;
  border-radius: 4px;
  font-size: 0.7rem;
  font-weight: 700;
  letter-spacing: .04em;
  text-transform: uppercase;
  color: #fff;
  vertical-align: middle;
}
.badge-assignment { background: var(--c-assign); }
.badge-discussion { background: var(--c-discuss); }
.badge-quiz       { background: var(--c-quiz); }
.badge-page       { background: var(--c-page); }
.badge-link       { background: var(--c-link); }

/* ── Meta grid ── */
.meta-grid { display: grid; grid-template-columns: 130px 1fr;
             gap: 6px 12px; margin: 14px 0; font-size: 0.9rem; }
.meta-label { color: var(--c-muted); font-weight: 600; }

/* ── Callout ── */
.callout {
  border-left: 4px solid var(--c-quiz);
  background: #fff7ed;
  padding: 12px 16px;
  border-radius: 0 6px 6px 0;
  margin: 16px 0;
  font-size: 0.9rem;
}
.callout strong { display: block; margin-bottom: 4px; }

/* ── Content body (Canvas HTML) ── */
.content-body {
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid var(--c-border);
  line-height: 1.75;
}
.content-body h1,.content-body h2,.content-body h3,
.content-body h4,.content-body h5,.content-body h6 {
  margin: 1.2em 0 .4em; font-weight: 600;
}
.content-body p  { margin-bottom: .8em; }
.content-body ul,.content-body ol { padding-left: 1.5em; margin-bottom: .8em; }
.content-body a  { color: var(--c-accent); }
.content-body img { max-width: 100%; height: auto; border-radius: 4px; }
.content-body pre { background: #f3f4f6; padding: 12px; border-radius: 6px;
                    overflow-x: auto; font-size: .875rem; }
.content-body code { font-family: "Fira Code", "Courier New", monospace;
                     background: #f3f4f6; padding: 1px 4px; border-radius: 3px;
                     font-size: .875em; }
.content-body table { border-collapse: collapse; width: 100%; margin-bottom: .8em; }
.content-body th, .content-body td { border: 1px solid var(--c-border);
                                      padding: 6px 10px; }
.content-body th { background: #f3f4f6; font-weight: 600; }

/* ── External URL block ── */
.link-block {
  display: block;
  margin-top: 20px;
  padding: 18px 20px;
  border: 2px solid var(--c-link);
  border-radius: 8px;
  text-decoration: none;
  color: var(--c-text);
  transition: background .15s;
}
.link-block:hover { background: #f0fdfa; }
.link-block .link-label { font-size: .8rem; color: var(--c-link); font-weight: 600;
                           text-transform: uppercase; letter-spacing: .05em; }
.link-block .link-url { font-family: monospace; font-size: .9rem;
                         color: var(--c-accent); word-break: break-all; margin-top: 4px; }
.link-block .link-title { font-size: 1.1rem; font-weight: 600; margin-top: 6px; }

/* ── Prev / Next nav ── */
.prev-next {
  display: flex;
  justify-content: space-between;
  margin-top: 32px;
  padding-top: 16px;
  border-top: 1px solid var(--c-border);
  gap: 12px;
}
.prev-next a {
  display: inline-block;
  padding: 6px 16px;
  border: 1px solid var(--c-border);
  border-radius: 6px;
  font-size: .875rem;
  color: var(--c-accent);
  text-decoration: none;
  background: var(--c-surface);
}
.prev-next a:hover { background: #eff6ff; }
.prev-next .disabled { padding: 6px 16px; font-size: .875rem;
                        color: var(--c-muted); cursor: default; }

/* ── Module item list (on module index) ── */
.item-list { list-style: none; margin-top: 16px; }
.item-list li {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 0;
  border-bottom: 1px solid var(--c-border);
  font-size: .95rem;
}
.item-list li:first-child { border-top: 1px solid var(--c-border); }
.item-list a { color: var(--c-text); text-decoration: none; flex: 1; }
.item-list a:hover { color: var(--c-accent); text-decoration: underline; }

/* ── Module card grid (on course index) ── */
.module-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 16px;
  margin-top: 20px;
}
.module-card {
  background: var(--c-surface);
  border: 1px solid var(--c-border);
  border-radius: 8px;
  padding: 16px 18px;
  text-decoration: none;
  color: var(--c-text);
  display: block;
  transition: box-shadow .15s;
}
.module-card:hover { box-shadow: 0 4px 14px rgba(0,0,0,.08); }
.module-card h2 { font-size: 1rem; font-weight: 600; margin-bottom: 6px; }
.module-card .card-meta { font-size: .8rem; color: var(--c-muted); }

/* ── Course description ── */
.course-description {
  background: var(--c-surface);
  border: 1px solid var(--c-border);
  border-radius: 8px;
  padding: 16px 20px;
  margin-bottom: 24px;
  font-size: .95rem;
  line-height: 1.7;
}

/* ── Section heading ── */
h2.section-heading { font-size: 1.05rem; font-weight: 700; color: var(--c-muted);
                     text-transform: uppercase; letter-spacing: .07em;
                     margin: 28px 0 4px; }

/* ── Responsive ── */
@media (max-width: 600px) {
  h1.page-title { font-size: 1.3rem; }
  .meta-grid { grid-template-columns: 1fr; }
  .module-grid { grid-template-columns: 1fr; }
  .prev-next { flex-direction: column; }
  .prev-next a, .prev-next .disabled { text-align: center; }
}
"""

# ---------------------------------------------------------------------------
# Filename helpers
# ---------------------------------------------------------------------------

def _safe_filename(text: str, max_len: int = 60) -> str:
    """Return a filesystem-safe name derived from *text*."""
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_str = nfkd.encode("ascii", "ignore").decode("ascii")
    clean = re.sub(r"[^\w\s-]", "", ascii_str)
    clean = re.sub(r"[\s_]+", "_", clean.strip())
    clean = clean.strip("_-")
    return (clean[:max_len] or "untitled")


def _module_dir(position: int, title: str) -> str:
    return f"{position:02d}_{_safe_filename(title)}"


def _item_file(position: int, title: str) -> str:
    return f"{position:02d}_{_safe_filename(title)}.html"


# ---------------------------------------------------------------------------
# HTML helpers
# ---------------------------------------------------------------------------

def _esc(text: str) -> str:
    return (text
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))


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
    crumb_html = " ".join(crumb_parts)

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
    <nav class="breadcrumb">{crumb_html}</nav>
  </div>
</header>
<main class="wrap">
{body}
</main>
</body>
</html>"""


def _badge(kind: str) -> str:
    labels = {
        "assignment": "Assignment",
        "discussion": "Discussion",
        "quiz":       "Quiz",
        "page":       "Page",
        "link":       "Link",
    }
    return f'<span class="badge badge-{kind}">{labels.get(kind, kind)}</span>'


def _prev_next(prev_href: Optional[str], next_href: Optional[str]) -> str:
    prev_part = (f'<a href="{prev_href}">← Previous</a>' if prev_href
                 else '<span class="disabled">← Previous</span>')
    next_part = (f'<a href="{next_href}">Next →</a>' if next_href
                 else '<span class="disabled">Next →</span>')
    return f'<nav class="prev-next">{prev_part}{next_part}</nav>'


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


def _sanitize_html(raw: str) -> str:
    """Extract displayable HTML from a Canvas page HTML document."""
    if not raw:
        return ""
    # Replace Canvas placeholder token
    html = raw.replace("$IMS-CC-FILEBASE$", "")

    if _BS4:
        soup = BeautifulSoup(html, "lxml")
        body = soup.find("body")
        if body:
            return body.decode_contents()
        return soup.get_text(separator="\n")

    # Regex fallback: strip outer document wrapper
    html = re.sub(r"(?is)<html[^>]*>.*?<body[^>]*>", "", html)
    html = re.sub(r"(?is)</body>.*</html>", "", html)
    html = re.sub(r"(?is)<head>.*?</head>", "", html)
    return html.strip()


# ---------------------------------------------------------------------------
# Per-content-type page renderers
# ---------------------------------------------------------------------------

def _render_assignment(item: Assignment, course_title: str, module_title: str,
                        prev_href: Optional[str], next_href: Optional[str]) -> str:
    meta_rows = ""
    if item.due_at:
        meta_rows += f'<div class="meta-label">Due</div><div>{_esc(_format_date(item.due_at))}</div>'
    if item.points_possible is not None:
        pts = int(item.points_possible) if item.points_possible == int(item.points_possible) else item.points_possible
        meta_rows += f'<div class="meta-label">Points</div><div>{pts}</div>'

    description_html = ""
    if item.description:
        content = _sanitize_html(item.description)
        description_html = f'<div class="content-body">{content}</div>'

    body = f"""
{_badge("assignment")}
<h1 class="page-title">{_esc(item.title)}</h1>
{"<div class='meta-grid'>" + meta_rows + "</div>" if meta_rows else ""}
{description_html}
{_prev_next(prev_href, next_href)}
"""
    return _html_page(
        item.title,
        [(course_title, "../index.html"), (module_title, "index.html"), (item.title, "")],
        body,
        stylesheet="../assets/style.css",
    )


def _render_discussion(item: Discussion, course_title: str, module_title: str,
                        prev_href: Optional[str], next_href: Optional[str]) -> str:
    description_html = ""
    if item.description:
        content = _sanitize_html(item.description)
        description_html = f'<div class="content-body">{content}</div>'

    body = f"""
{_badge("discussion")}
<h1 class="page-title">{_esc(item.title)}</h1>
{description_html}
{_prev_next(prev_href, next_href)}
"""
    return _html_page(
        item.title,
        [(course_title, "../index.html"), (module_title, "index.html"), (item.title, "")],
        body,
        stylesheet="../assets/style.css",
    )


def _render_quiz(item: Quiz, course_title: str, module_title: str,
                  prev_href: Optional[str], next_href: Optional[str]) -> str:
    meta_rows = ""
    if item.due_at:
        meta_rows += f'<div class="meta-label">Due</div><div>{_esc(_format_date(item.due_at))}</div>'
    if item.points_possible is not None:
        pts = int(item.points_possible) if item.points_possible == int(item.points_possible) else item.points_possible
        meta_rows += f'<div class="meta-label">Points</div><div>{pts}</div>'

    description_html = ""
    if item.description:
        content = _sanitize_html(item.description)
        description_html = f'<div class="content-body">{content}</div>'

    body = f"""
{_badge("quiz")}
<h1 class="page-title">{_esc(item.title)}</h1>
{"<div class='meta-grid'>" + meta_rows + "</div>" if meta_rows else ""}
<div class="callout">
  <strong>Google Classroom note</strong>
  Quiz questions cannot be imported automatically. Re-create them in
  <a href="https://forms.google.com" target="_blank">Google Forms</a>
  and attach the form to the assignment.
</div>
{description_html}
{_prev_next(prev_href, next_href)}
"""
    return _html_page(
        item.title,
        [(course_title, "../index.html"), (module_title, "index.html"), (item.title, "")],
        body,
        stylesheet="../assets/style.css",
    )


def _render_page(item: Page, course_title: str, module_title: str,
                  prev_href: Optional[str], next_href: Optional[str]) -> str:
    content_html = ""
    if item.content:
        content_html = f'<div class="content-body">{_sanitize_html(item.content)}</div>'

    body = f"""
{_badge("page")}
<h1 class="page-title">{_esc(item.title)}</h1>
{content_html}
{_prev_next(prev_href, next_href)}
"""
    return _html_page(
        item.title,
        [(course_title, "../index.html"), (module_title, "index.html"), (item.title, "")],
        body,
        stylesheet="../assets/style.css",
    )


def _render_external_url(item: ExternalUrl, course_title: str, module_title: str,
                          prev_href: Optional[str], next_href: Optional[str]) -> str:
    link_block = ""
    if item.url:
        link_block = f"""
<a class="link-block" href="{_esc(item.url)}" target="_blank" rel="noopener">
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
        body,
        stylesheet="../assets/style.css",
    )


# ---------------------------------------------------------------------------
# Index renderers
# ---------------------------------------------------------------------------

def _render_module_index(module: Module, items: List[Tuple[str, str, str]],
                          course_title: str) -> str:
    """items: list of (badge_kind, title, filename)"""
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
{list_html}
<div class="prev-next" style="justify-content:flex-start">
  <a href="../index.html">← Back to course</a>
</div>
"""
    return _html_page(
        module.title,
        [(course_title, "../index.html"), (module.title, "")],
        body,
        stylesheet="../assets/style.css",
    )


def _render_course_index(course: CanvasCourse,
                          module_entries: List[Tuple[Module, str, int]],
                          uncategorized_count: int) -> str:
    """module_entries: (module, dir_name, item_count)"""
    desc_html = ""
    if course.info.description:
        desc_html = f'<div class="course-description">{_esc(course.info.description)}</div>'

    cards = ""
    for module, dir_name, count in module_entries:
        noun = "item" if count == 1 else "items"
        cards += f"""<a class="module-card" href="{dir_name}/index.html">
  <h2>{_esc(module.title)}</h2>
  <div class="card-meta">{count} {noun}</div>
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
        body,
        stylesheet="assets/style.css",
    )


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

# Ordering for items that share the same position value
_TYPE_ORDER = {"assignment": 0, "discussion": 1, "quiz": 2, "page": 3, "link": 4}


class HTMLExporter:
    """
    Generate a self-contained HTML folder from a parsed :class:`CanvasCourse`.

    Parameters
    ----------
    course     : Parsed course object (description fields should be raw HTML).
    output_dir : Parent directory; the course folder is created inside it.
    """

    def __init__(self, course: CanvasCourse, output_dir: str = ".") -> None:
        self.course = course
        self.output_dir = output_dir

    def export(self) -> str:
        """Write the package. Returns the path to the course root folder."""
        c = self.course
        course_root = os.path.join(self.output_dir, _safe_filename(c.info.title))
        assets_dir = os.path.join(course_root, "assets")
        os.makedirs(assets_dir, exist_ok=True)

        # stylesheet
        with open(os.path.join(assets_dir, "style.css"), "w", encoding="utf-8") as fh:
            fh.write(_CSS)

        # group all items by module_identifier → list of (kind, item)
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
            kind, item = pair
            return (getattr(item, "position", 0), _TYPE_ORDER.get(kind, 9))

        module_entries = []

        for mod_pos, module in enumerate(c.modules, start=1):
            items = sorted(buckets.get(module.identifier, []), key=_sort_key)
            dir_name = _module_dir(mod_pos, module.title)
            mod_dir = os.path.join(course_root, dir_name)
            os.makedirs(mod_dir, exist_ok=True)

            # Build ordered (kind, title, filename) list with prev/next awareness
            file_entries: List[Tuple[str, str, str]] = []  # (kind, title, fname)
            for item_pos, (kind, item) in enumerate(items, start=1):
                fname = _item_file(item_pos, item.title)
                file_entries.append((kind, item.title, fname))

            # Write individual item pages
            for idx, (kind, item) in enumerate(items):
                fname = file_entries[idx][2]
                prev_href = file_entries[idx - 1][2] if idx > 0 else None
                next_href = file_entries[idx + 1][2] if idx < len(items) - 1 else None

                html = self._render_item(kind, item, c.info.title, module.title,
                                         prev_href, next_href)
                with open(os.path.join(mod_dir, fname), "w", encoding="utf-8") as fh:
                    fh.write(html)

            # Write module index
            with open(os.path.join(mod_dir, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(_render_module_index(module, file_entries, c.info.title))

            module_entries.append((module, dir_name, len(items)))

        # Uncategorized items (module_identifier is None)
        uncat = sorted(buckets.get(None, []), key=_sort_key)
        if uncat:
            mod_dir = os.path.join(course_root, "99_Uncategorized")
            os.makedirs(mod_dir, exist_ok=True)
            file_entries = []
            for item_pos, (kind, item) in enumerate(uncat, start=1):
                fname = _item_file(item_pos, item.title)
                file_entries.append((kind, item.title, fname))

            for idx, (kind, item) in enumerate(uncat):
                fname = file_entries[idx][2]
                prev_href = file_entries[idx - 1][2] if idx > 0 else None
                next_href = file_entries[idx + 1][2] if idx < len(uncat) - 1 else None

                # Create a dummy Module for breadcrumb
                dummy_mod = Module(identifier="", title="Uncategorized", position=99)
                html = self._render_item(kind, item, c.info.title, "Uncategorized",
                                         prev_href, next_href)
                with open(os.path.join(mod_dir, fname), "w", encoding="utf-8") as fh:
                    fh.write(html)

            dummy_module = Module(identifier="", title="Uncategorized", position=99)
            with open(os.path.join(mod_dir, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(_render_module_index(dummy_module, file_entries, c.info.title))

        # Course index
        with open(os.path.join(course_root, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(_render_course_index(c, module_entries, len(uncat)))

        return os.path.abspath(course_root)

    # ------------------------------------------------------------------

    def _render_item(self, kind: str, item, course_title: str, module_title: str,
                      prev_href: Optional[str], next_href: Optional[str]) -> str:
        if kind == "assignment":
            return _render_assignment(item, course_title, module_title, prev_href, next_href)
        if kind == "discussion":
            return _render_discussion(item, course_title, module_title, prev_href, next_href)
        if kind == "quiz":
            return _render_quiz(item, course_title, module_title, prev_href, next_href)
        if kind == "page":
            return _render_page(item, course_title, module_title, prev_href, next_href)
        if kind == "link":
            return _render_external_url(item, course_title, module_title, prev_href, next_href)
        raise ValueError(f"Unknown content kind: {kind}")
