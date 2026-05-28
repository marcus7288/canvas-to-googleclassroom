"""
Parse an IMS Common Cartridge (.imscc) file exported from Canvas.

The .imscc format is a ZIP archive containing:
  - imsmanifest.xml  — course structure and resource index
  - course_settings/module_meta.xml  — Canvas module/item hierarchy
  - course_settings/course_settings.xml  — course metadata
  - assignments/<id>/assignment_settings.xml  — per-assignment details
  - discussion_topics/<id>.xml  — per-discussion details
  - quiz_export_data/<id>/  — quiz data (summary only imported)
  - wiki_content/<file>.html  — page HTML content
"""

import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Tuple

from .models import (
    Assignment,
    CanvasCourse,
    CourseInfo,
    Discussion,
    ExternalUrl,
    Module,
    Page,
    Quiz,
)

try:
    from bs4 import BeautifulSoup
    _BS4_AVAILABLE = True
except ImportError:
    _BS4_AVAILABLE = False


# ---------------------------------------------------------------------------
# Namespace helpers
# ---------------------------------------------------------------------------

_CC_NS = [
    "http://www.imsglobal.org/xsd/imsccv1p1/imscp_v1p1",
    "http://www.imsglobal.org/xsd/imsccv1p2/imscp_v1p2",
    "http://www.imsglobal.org/xsd/imsccv1p3/imscp_v1p3",
    "http://www.imsglobal.org/xsd/imscp_v1p1",
]

_LOM_NS = [
    "http://ltsc.ieee.org/xsd/imsccv1p1/LOM/manifest",
    "http://ltsc.ieee.org/xsd/imsccv1p2/LOM/manifest",
    "http://ltsc.ieee.org/xsd/imsccv1p3/LOM/manifest",
    "http://www.imsglobal.org/xsd/imsmd_v1p2",
]


def _strip_ns(xml_bytes: bytes) -> bytes:
    """Strip all XML namespace declarations and prefixes for uniform parsing."""
    text = xml_bytes.decode("utf-8", errors="replace")
    # Remove xmlns declarations
    text = re.sub(r'\s+xmlns(?::\w+)?="[^"]*"', "", text)
    text = re.sub(r"\s+xmlns(?::\w+)?='[^']*'", "", text)
    # Remove namespace prefixes from tags  e.g. <lom:title> → <title>
    text = re.sub(r"<(/?)\w+:(\w[\w.-]*)", r"<\1\2", text)
    return text.encode("utf-8")


def _parse_xml(zip_file: zipfile.ZipFile, path: str) -> Optional[ET.Element]:
    try:
        raw = zip_file.read(path)
        return ET.fromstring(_strip_ns(raw))
    except (KeyError, ET.ParseError, UnicodeDecodeError):
        return None


def _text(element: Optional[ET.Element], tag: str, default: str = "") -> str:
    if element is None:
        return default
    child = element.find(tag)
    return (child.text or "").strip() if child is not None else default


def _html_to_text(html: str) -> str:
    if not html:
        return ""
    if _BS4_AVAILABLE:
        soup = BeautifulSoup(html, "lxml")
        return soup.get_text(separator="\n", strip=True)
    # Minimal fallback: strip HTML tags
    return re.sub(r"<[^>]+>", " ", html).strip()


def _read_text(zip_file: zipfile.ZipFile, path: str) -> str:
    try:
        return zip_file.read(path).decode("utf-8", errors="replace")
    except KeyError:
        return ""


# ---------------------------------------------------------------------------
# Main parser
# ---------------------------------------------------------------------------


class IMSCCParser:
    """Parse a Canvas .imscc export and return a :class:`CanvasCourse`."""

    def __init__(self, imscc_path: str):
        self.imscc_path = imscc_path
        self._zf: Optional[zipfile.ZipFile] = None
        # identifier → resource element
        self._resource_map: Dict[str, ET.Element] = {}

    def parse(self) -> CanvasCourse:
        with zipfile.ZipFile(self.imscc_path, "r") as zf:
            self._zf = zf
            course_info = self._parse_course_info()
            modules, item_map = self._parse_modules()
            assignments = self._parse_assignments(item_map)
            discussions = self._parse_discussions(item_map)
            quizzes = self._parse_quizzes(item_map)
            pages = self._parse_pages(item_map)
            external_urls = self._parse_external_urls(item_map)
            self._zf = None

        return CanvasCourse(
            info=course_info,
            modules=modules,
            assignments=assignments,
            discussions=discussions,
            quizzes=quizzes,
            pages=pages,
            external_urls=external_urls,
        )

    # ------------------------------------------------------------------
    # Course info
    # ------------------------------------------------------------------

    def _parse_course_info(self) -> CourseInfo:
        # Prefer course_settings/course_settings.xml if available
        cs = _parse_xml(self._zf, "course_settings/course_settings.xml")
        if cs is not None:
            title = _text(cs, "title") or _text(cs, "name")
            if title:
                return CourseInfo(
                    title=title,
                    description=_text(cs, "public_description"),
                )

        # Fall back to imsmanifest.xml LOM metadata
        manifest = _parse_xml(self._zf, "imsmanifest.xml")
        if manifest is not None:
            meta = manifest.find("metadata")
            if meta is not None:
                lom = meta.find("lom")
                if lom is not None:
                    general = lom.find("general")
                    if general is not None:
                        title_el = general.find("title")
                        if title_el is not None:
                            string_el = title_el.find("string")
                            title = (string_el.text or "").strip() if string_el is not None else ""
                            if title:
                                desc_el = general.find("description")
                                desc = ""
                                if desc_el is not None:
                                    s = desc_el.find("string")
                                    desc = (s.text or "").strip() if s is not None else ""
                                return CourseInfo(title=title, description=desc)

        return CourseInfo(title="Imported Canvas Course")

    # ------------------------------------------------------------------
    # Module / item hierarchy
    # ------------------------------------------------------------------

    def _parse_modules(self) -> Tuple[List[Module], Dict[str, Tuple[str, int]]]:
        """
        Returns:
            modules  — ordered list of Module objects
            item_map — {resource_identifier: (module_identifier, position)}
        """
        modules: List[Module] = []
        item_map: Dict[str, Tuple[str, int]] = {}

        # Try Canvas-specific module_meta.xml first
        mm = _parse_xml(self._zf, "course_settings/module_meta.xml")
        if mm is not None:
            modules, item_map = self._modules_from_meta(mm)
            if modules:
                return modules, item_map

        # Fall back to imsmanifest.xml organization hierarchy
        manifest = _parse_xml(self._zf, "imsmanifest.xml")
        if manifest is not None:
            self._build_resource_map(manifest)
            modules, item_map = self._modules_from_manifest(manifest)

        return modules, item_map

    def _modules_from_meta(
        self, mm: ET.Element
    ) -> Tuple[List[Module], Dict[str, Tuple[str, int]]]:
        modules: List[Module] = []
        item_map: Dict[str, Tuple[str, int]] = {}

        for mod_el in mm.findall("module"):
            mod_id = mod_el.get("identifier", "")
            title = _text(mod_el, "title") or "(Untitled Module)"
            pos = int(_text(mod_el, "position") or 0)
            modules.append(Module(identifier=mod_id, title=title, position=pos))

            items_el = mod_el.find("items")
            if items_el is None:
                continue
            for item_el in items_el.findall("item"):
                ref = _text(item_el, "identifierref")
                if not ref:
                    ref = item_el.get("identifierref", "")
                if ref:
                    item_pos = int(_text(item_el, "position") or 0)
                    item_map[ref] = (mod_id, item_pos)

        modules.sort(key=lambda m: m.position)
        return modules, item_map

    def _build_resource_map(self, manifest: ET.Element) -> None:
        resources = manifest.find("resources")
        if resources is None:
            return
        for res in resources.findall("resource"):
            rid = res.get("identifier", "")
            if rid:
                self._resource_map[rid] = res

    def _modules_from_manifest(
        self, manifest: ET.Element
    ) -> Tuple[List[Module], Dict[str, Tuple[str, int]]]:
        modules: List[Module] = []
        item_map: Dict[str, Tuple[str, int]] = {}

        orgs = manifest.find("organizations")
        if orgs is None:
            return modules, item_map
        org = orgs.find("organization")
        if org is None:
            return modules, item_map

        root_item = org.find("item")  # The "LearningModules" wrapper item
        if root_item is None:
            return modules, item_map

        mod_pos = 0
        for mod_item in root_item.findall("item"):
            mod_id = mod_item.get("identifier", f"mod_{mod_pos}")
            title_el = mod_item.find("title")
            title = (title_el.text or "").strip() if title_el is not None else "(Untitled)"
            modules.append(Module(identifier=mod_id, title=title, position=mod_pos))

            item_pos = 0
            for child in mod_item.findall("item"):
                ref = child.get("identifierref", "")
                if ref:
                    item_map[ref] = (mod_id, item_pos)
                item_pos += 1
            mod_pos += 1

        return modules, item_map

    # ------------------------------------------------------------------
    # Assignments
    # ------------------------------------------------------------------

    def _parse_assignments(
        self, item_map: Dict[str, Tuple[str, int]]
    ) -> List[Assignment]:
        assignments: List[Assignment] = []
        names = self._zf.namelist()

        # Find all assignment_settings.xml files
        for name in names:
            if not name.endswith("assignment_settings.xml"):
                continue
            root = _parse_xml(self._zf, name)
            if root is None:
                continue

            # Derive identifier from path: assignments/<id>/assignment_settings.xml
            parts = name.split("/")
            identifier = parts[-2] if len(parts) >= 2 else name

            title = _text(root, "title") or "(Untitled Assignment)"
            due_at = _text(root, "due_at") or None
            pts_raw = _text(root, "points_possible")
            points_possible = float(pts_raw) if pts_raw else None

            # Description may be in <body> or a companion .html file
            description = _text(root, "body")
            if not description:
                html_path = name.replace("assignment_settings.xml", f"{identifier}.html")
                description = _read_text(self._zf, html_path)
            description = _html_to_text(description)

            mod_id, pos = item_map.get(identifier, (None, 0))
            assignments.append(
                Assignment(
                    identifier=identifier,
                    title=title,
                    description=description,
                    due_at=due_at,
                    points_possible=points_possible,
                    module_identifier=mod_id,
                    position=pos,
                )
            )

        return assignments

    # ------------------------------------------------------------------
    # Discussions
    # ------------------------------------------------------------------

    def _parse_discussions(
        self, item_map: Dict[str, Tuple[str, int]]
    ) -> List[Discussion]:
        discussions: List[Discussion] = []

        for name in self._zf.namelist():
            if "discussion_topics/" not in name or not name.endswith(".xml"):
                continue
            root = _parse_xml(self._zf, name)
            if root is None:
                continue

            parts = name.split("/")
            identifier = parts[-1].replace(".xml", "") if parts else name

            title = _text(root, "title") or "(Untitled Discussion)"
            description = _text(root, "text") or _text(root, "message") or ""
            description = _html_to_text(description)

            mod_id, pos = item_map.get(identifier, (None, 0))
            discussions.append(
                Discussion(
                    identifier=identifier,
                    title=title,
                    description=description,
                    module_identifier=mod_id,
                    position=pos,
                )
            )

        return discussions

    # ------------------------------------------------------------------
    # Quizzes
    # ------------------------------------------------------------------

    def _parse_quizzes(
        self, item_map: Dict[str, Tuple[str, int]]
    ) -> List[Quiz]:
        quizzes: List[Quiz] = []

        for name in self._zf.namelist():
            if "quiz_export_data/" not in name and "non_cc_assessments/" not in name:
                continue
            if not name.endswith(".xml"):
                continue
            root = _parse_xml(self._zf, name)
            if root is None:
                continue

            parts = name.split("/")
            identifier = parts[1] if len(parts) >= 2 else name

            title = _text(root, "title") or "(Untitled Quiz)"
            description = _text(root, "description") or ""
            description = _html_to_text(description)
            due_at = _text(root, "due_at") or None
            pts_raw = _text(root, "points_possible")
            points_possible = float(pts_raw) if pts_raw else None

            mod_id, pos = item_map.get(identifier, (None, 0))
            quizzes.append(
                Quiz(
                    identifier=identifier,
                    title=title,
                    description=description,
                    due_at=due_at,
                    points_possible=points_possible,
                    module_identifier=mod_id,
                    position=pos,
                )
            )

        return quizzes

    # ------------------------------------------------------------------
    # Pages (wiki content)
    # ------------------------------------------------------------------

    def _parse_pages(
        self, item_map: Dict[str, Tuple[str, int]]
    ) -> List[Page]:
        pages: List[Page] = []

        for name in self._zf.namelist():
            if "wiki_content/" not in name:
                continue
            if not name.endswith(".html"):
                continue

            parts = name.split("/")
            identifier = parts[-1].replace(".html", "")

            html = _read_text(self._zf, name)
            if not html:
                continue

            # Try to extract <title> from HTML
            title = identifier.replace("_", " ").title()
            if _BS4_AVAILABLE:
                soup = BeautifulSoup(html, "lxml")
                title_tag = soup.find("title")
                if title_tag and title_tag.text.strip():
                    title = title_tag.text.strip()
            else:
                m = re.search(r"<title[^>]*>([^<]+)</title>", html, re.IGNORECASE)
                if m:
                    title = m.group(1).strip()

            content = _html_to_text(html)
            mod_id, pos = item_map.get(identifier, (None, 0))
            pages.append(
                Page(
                    identifier=identifier,
                    title=title,
                    content=content,
                    module_identifier=mod_id,
                    position=pos,
                )
            )

        return pages

    # ------------------------------------------------------------------
    # External URLs
    # ------------------------------------------------------------------

    def _parse_external_urls(
        self, item_map: Dict[str, Tuple[str, int]]
    ) -> List[ExternalUrl]:
        urls: List[ExternalUrl] = []

        for name in self._zf.namelist():
            if not name.endswith("external_url.xml"):
                continue
            root = _parse_xml(self._zf, name)
            if root is None:
                continue

            parts = name.split("/")
            identifier = parts[-2] if len(parts) >= 2 else name

            title = _text(root, "title") or identifier
            url = _text(root, "url") or ""

            mod_id, pos = item_map.get(identifier, (None, 0))
            urls.append(
                ExternalUrl(
                    identifier=identifier,
                    title=title,
                    url=url,
                    module_identifier=mod_id,
                    position=pos,
                )
            )

        return urls
