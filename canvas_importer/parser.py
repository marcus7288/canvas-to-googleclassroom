"""
Parse an IMS Common Cartridge (.imscc) file exported from Canvas.

The .imscc format is a ZIP archive containing:
  - imsmanifest.xml                        — course structure and resource index
  - course_settings/module_meta.xml        — Canvas module/item hierarchy + requirements
  - course_settings/course_settings.xml    — course metadata
  - course_settings/rubrics.xml            — rubric definitions
  - assignments/<id>/assignment_settings.xml
  - discussion_topics/<id>.xml
  - quiz_export_data/<id>/<id>.xml         — QTI 1.2 quiz questions
  - wiki_content/<file>.html               — page HTML
  - web_resources/*                        — embedded file attachments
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
    ModuleRequirement,
    Page,
    Quiz,
    QuizChoice,
    QuizQuestion,
    Rubric,
    RubricCriterion,
    RubricRating,
)

try:
    from bs4 import BeautifulSoup
    _BS4_AVAILABLE = True
except ImportError:
    _BS4_AVAILABLE = False


# ---------------------------------------------------------------------------
# XML helpers
# ---------------------------------------------------------------------------

def _strip_ns(xml_bytes: bytes) -> bytes:
    """Strip all XML namespace declarations and prefixes for uniform parsing."""
    text = xml_bytes.decode("utf-8", errors="replace")
    text = re.sub(r'\s+xmlns(?::\w+)?="[^"]*"', "", text)
    text = re.sub(r"\s+xmlns(?::\w+)?='[^']*'", "", text)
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


def _attr(element: Optional[ET.Element], attr: str, default: str = "") -> str:
    if element is None:
        return default
    return (element.get(attr) or default).strip()


def _html_to_text(html: str) -> str:
    if not html:
        return ""
    if _BS4_AVAILABLE:
        return BeautifulSoup(html, "lxml").get_text(separator="\n", strip=True)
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
        self._resource_map: Dict[str, ET.Element] = {}

    def parse(self) -> CanvasCourse:
        with zipfile.ZipFile(self.imscc_path, "r") as zf:
            self._zf = zf
            course_info = self._parse_course_info()
            modules, item_map = self._parse_modules()
            rubrics = self._parse_rubrics()
            assignments = self._parse_assignments(item_map, rubrics)
            discussions = self._parse_discussions(item_map)
            quizzes = self._parse_quizzes(item_map)
            pages = self._parse_pages(item_map)
            external_urls = self._parse_external_urls(item_map)
            attachment_paths = self._find_attachments()
            self._zf = None

        return CanvasCourse(
            info=course_info,
            modules=modules,
            assignments=assignments,
            discussions=discussions,
            quizzes=quizzes,
            pages=pages,
            external_urls=external_urls,
            rubrics=rubrics,
            attachment_paths=attachment_paths,
        )

    # ------------------------------------------------------------------
    # Course info
    # ------------------------------------------------------------------

    def _parse_course_info(self) -> CourseInfo:
        cs = _parse_xml(self._zf, "course_settings/course_settings.xml")
        if cs is not None:
            title = _text(cs, "title") or _text(cs, "name")
            if title:
                return CourseInfo(title=title, description=_text(cs, "public_description"))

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
                            s = title_el.find("string")
                            title = (s.text or "").strip() if s is not None else ""
                            if title:
                                desc_el = general.find("description")
                                desc = ""
                                if desc_el is not None:
                                    sd = desc_el.find("string")
                                    desc = (sd.text or "").strip() if sd is not None else ""
                                return CourseInfo(title=title, description=desc)

        return CourseInfo(title="Imported Canvas Course")

    # ------------------------------------------------------------------
    # Modules + requirements
    # ------------------------------------------------------------------

    def _parse_modules(self) -> Tuple[List[Module], Dict[str, Tuple[str, int]]]:
        modules: List[Module] = []
        item_map: Dict[str, Tuple[str, int]] = {}

        mm = _parse_xml(self._zf, "course_settings/module_meta.xml")
        if mm is not None:
            modules, item_map = self._modules_from_meta(mm)
            if modules:
                return modules, item_map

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
            mod_id = _attr(mod_el, "identifier")
            title = _text(mod_el, "title") or _attr(mod_el, "name") or "(Untitled Module)"
            pos = int(_text(mod_el, "position") or 0)
            sequential_raw = _text(mod_el, "require_sequential_progress").lower()
            sequential = sequential_raw == "true"

            # Prerequisite modules
            prereqs: List[str] = []
            prereq_el = mod_el.find("prerequisite_module_identifiers")
            if prereq_el is not None:
                for pid_el in prereq_el:
                    pid = (pid_el.text or "").strip()
                    if pid:
                        prereqs.append(pid)

            module = Module(
                identifier=mod_id,
                title=title,
                position=pos,
                sequential=sequential,
                prerequisite_module_identifiers=prereqs,
            )
            modules.append(module)

            items_el = mod_el.find("items")
            if items_el is None:
                continue
            for item_el in items_el.findall("item"):
                ref = _text(item_el, "identifierref") or _attr(item_el, "identifierref")
                if not ref:
                    continue
                item_pos = int(_text(item_el, "position") or 0)
                item_map[ref] = (mod_id, item_pos)

                # Completion requirement for this item
                req_el = item_el.find("completion_requirement")
                if req_el is not None:
                    req_type = _attr(req_el, "type") or _text(req_el, "type")
                    min_score_raw = _text(req_el, "min_score")
                    min_score = float(min_score_raw) if min_score_raw else None
                    item_title = _text(item_el, "title") or ref
                    module.requirements.append(
                        ModuleRequirement(
                            item_identifier=ref,
                            item_title=item_title,
                            req_type=req_type,
                            min_score=min_score,
                        )
                    )

        modules.sort(key=lambda m: m.position)
        return modules, item_map

    def _build_resource_map(self, manifest: ET.Element) -> None:
        resources = manifest.find("resources")
        if resources is None:
            return
        for res in resources.findall("resource"):
            rid = _attr(res, "identifier")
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
        root_item = org.find("item")
        if root_item is None:
            return modules, item_map

        for mod_pos, mod_item in enumerate(root_item.findall("item")):
            mod_id = _attr(mod_item, "identifier") or f"mod_{mod_pos}"
            title_el = mod_item.find("title")
            title = (title_el.text or "").strip() if title_el is not None else "(Untitled)"
            modules.append(Module(identifier=mod_id, title=title, position=mod_pos))

            for item_pos, child in enumerate(mod_item.findall("item")):
                ref = _attr(child, "identifierref")
                if ref:
                    item_map[ref] = (mod_id, item_pos)

        return modules, item_map

    # ------------------------------------------------------------------
    # Rubrics
    # ------------------------------------------------------------------

    def _parse_rubrics(self) -> Dict[str, Rubric]:
        rubrics: Dict[str, Rubric] = {}
        root = _parse_xml(self._zf, "course_settings/rubrics.xml")
        if root is None:
            return rubrics

        for rub_el in root.findall(".//rubric"):
            rid = _attr(rub_el, "identifier")
            if not rid:
                rid = _text(rub_el, "identifier")
            title = _attr(rub_el, "title") or _text(rub_el, "title") or "Rubric"
            pts_raw = _text(rub_el, "points_possible")
            points_possible = float(pts_raw) if pts_raw else 0.0

            criteria: List[RubricCriterion] = []
            crit_container = rub_el.find("criteria") or rub_el
            for crit_el in crit_container.findall("criterion"):
                crit_desc = (
                    _attr(crit_el, "title")
                    or _text(crit_el, "description")
                    or _text(crit_el, "title")
                    or "Criterion"
                )
                long_desc = _text(crit_el, "long_description")
                crit_pts_raw = _text(crit_el, "points")
                crit_pts = float(crit_pts_raw) if crit_pts_raw else 0.0

                ratings: List[RubricRating] = []
                ratings_container = crit_el.find("criterion_ratings") or crit_el
                for rat_el in ratings_container.findall("rating"):
                    rat_title = _attr(rat_el, "title") or _text(rat_el, "title") or ""
                    rat_detail = _text(rat_el, "description") or ""
                    rat_pts_raw = _attr(rat_el, "points") or _text(rat_el, "points")
                    rat_pts = float(rat_pts_raw) if rat_pts_raw else 0.0
                    ratings.append(RubricRating(
                        description=rat_title,
                        points=rat_pts,
                        detail=rat_detail,
                    ))

                criteria.append(RubricCriterion(
                    description=crit_desc,
                    long_description=long_desc,
                    points=crit_pts,
                    ratings=ratings,
                ))

            rubrics[rid] = Rubric(
                identifier=rid,
                title=title,
                points_possible=points_possible,
                criteria=criteria,
            )

        return rubrics

    # ------------------------------------------------------------------
    # Assignments
    # ------------------------------------------------------------------

    def _parse_assignments(
        self, item_map: Dict[str, Tuple[str, int]], rubrics: Dict[str, Rubric]
    ) -> List[Assignment]:
        assignments: List[Assignment] = []
        for name in self._zf.namelist():
            if not name.endswith("assignment_settings.xml"):
                continue
            root = _parse_xml(self._zf, name)
            if root is None:
                continue

            parts = name.split("/")
            identifier = parts[-2] if len(parts) >= 2 else name

            title = _text(root, "title") or "(Untitled Assignment)"
            due_at = _text(root, "due_at") or None
            pts_raw = _text(root, "points_possible")
            points_possible = float(pts_raw) if pts_raw else None

            description = _text(root, "body")
            if not description:
                html_path = name.replace("assignment_settings.xml", f"{identifier}.html")
                description = _read_text(self._zf, html_path)

            # Rubric linkage
            rubric_id = (
                _text(root, "rubric_id")
                or _text(root, "rubric_identifierref")
                or _text(root, "rubric_identifier")
            )

            mod_id, pos = item_map.get(identifier, (None, 0))
            assignments.append(Assignment(
                identifier=identifier,
                title=title,
                description=description,
                due_at=due_at,
                points_possible=points_possible,
                module_identifier=mod_id,
                position=pos,
                rubric_identifier=rubric_id or None,
            ))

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

            mod_id, pos = item_map.get(identifier, (None, 0))
            discussions.append(Discussion(
                identifier=identifier,
                title=title,
                description=description,
                module_identifier=mod_id,
                position=pos,
            ))

        return discussions

    # ------------------------------------------------------------------
    # Quizzes + QTI questions
    # ------------------------------------------------------------------

    def _parse_quizzes(
        self, item_map: Dict[str, Tuple[str, int]]
    ) -> List[Quiz]:
        quizzes: List[Quiz] = []
        seen: set = set()

        for name in self._zf.namelist():
            if "quiz_export_data/" not in name and "non_cc_assessments/" not in name:
                continue
            if not name.endswith(".xml"):
                continue

            parts = name.split("/")
            if len(parts) < 2:
                continue
            identifier = parts[1]
            if identifier in seen:
                continue

            root = _parse_xml(self._zf, name)
            if root is None:
                continue

            # Look for <assessment> element (QTI wrapper)
            assessment = root.find(".//assessment") or root
            title = (
                _attr(assessment, "title")
                or _text(root, "title")
                or "(Untitled Quiz)"
            )
            description = _text(root, "description") or ""
            due_at = _text(root, "due_at") or None
            pts_raw = _text(root, "points_possible")
            points_possible = float(pts_raw) if pts_raw else None

            questions = self._parse_qti_questions(root)

            seen.add(identifier)
            mod_id, pos = item_map.get(identifier, (None, 0))
            quizzes.append(Quiz(
                identifier=identifier,
                title=title,
                description=description,
                due_at=due_at,
                points_possible=points_possible,
                module_identifier=mod_id,
                position=pos,
                questions=questions,
            ))

        return quizzes

    def _parse_qti_questions(self, root: ET.Element) -> List[QuizQuestion]:
        questions: List[QuizQuestion] = []

        for item_el in root.findall(".//item"):
            q = self._parse_qti_item(item_el)
            if q is not None:
                questions.append(q)

        return questions

    def _parse_qti_item(self, item_el: ET.Element) -> Optional[QuizQuestion]:
        identifier = _attr(item_el, "ident") or _attr(item_el, "identifier")

        # Question type and points from qtimetadata fieldlabels
        q_type = ""
        points = 1.0
        for field_el in item_el.findall(".//qtimetadatafield"):
            label = _text(field_el, "fieldlabel").lower()
            value = _text(field_el, "fieldentry")
            if label == "question_type":
                q_type = value.lower()
            elif label == "points_possible":
                try:
                    points = float(value)
                except ValueError:
                    pass

        if not q_type:
            return None

        # Question text
        text = ""
        material = item_el.find(".//presentation/material/mattext")
        if material is not None:
            text = (material.text or "").strip()

        # Answer choices from response_label elements
        choices: List[QuizChoice] = []
        for label_el in item_el.findall(".//response_label"):
            choice_id = _attr(label_el, "ident")
            mattext = label_el.find(".//mattext")
            choice_text = (mattext.text or "").strip() if mattext is not None else choice_id
            choices.append(QuizChoice(identifier=choice_id, text=choice_text))

        # Correct answers: look for respcondition with setvar SCORE=100
        correct_ids: set = set()
        correct_text = ""
        for cond_el in item_el.findall(".//respcondition"):
            setvar = cond_el.find("setvar")
            if setvar is None:
                continue
            try:
                score = float((setvar.text or "0").strip())
            except ValueError:
                score = 0
            if score <= 0:
                continue
            # This condition awards points — extract correct answer identifiers
            for veq in cond_el.findall(".//varequal"):
                val = (veq.text or "").strip()
                if val:
                    correct_ids.add(val)
            # For short_answer / fill_in_blank
            if q_type in ("short_answer", "fill_in_multiple_blanks", "fill_in_blank"):
                for veq in cond_el.findall(".//varequal"):
                    val = (veq.text or "").strip()
                    if val and val not in correct_ids:
                        correct_text = val
                        break
                if not correct_text and correct_ids:
                    correct_text = ", ".join(sorted(correct_ids))

        # Mark correct choices
        for choice in choices:
            if choice.identifier in correct_ids:
                choice.is_correct = True

        return QuizQuestion(
            identifier=identifier,
            question_type=q_type,
            text=text,
            points=points,
            choices=choices,
            correct_text=correct_text,
        )

    # ------------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------------

    def _parse_pages(
        self, item_map: Dict[str, Tuple[str, int]]
    ) -> List[Page]:
        pages: List[Page] = []
        for name in self._zf.namelist():
            if "wiki_content/" not in name or not name.endswith(".html"):
                continue

            parts = name.split("/")
            identifier = parts[-1].replace(".html", "")
            html = _read_text(self._zf, name)
            if not html:
                continue

            title = identifier.replace("_", " ").title()
            if _BS4_AVAILABLE:
                soup = BeautifulSoup(html, "lxml")
                tag = soup.find("title")
                if tag and tag.text.strip():
                    title = tag.text.strip()
            else:
                m = re.search(r"<title[^>]*>([^<]+)</title>", html, re.IGNORECASE)
                if m:
                    title = m.group(1).strip()

            mod_id, pos = item_map.get(identifier, (None, 0))
            pages.append(Page(
                identifier=identifier,
                title=title,
                content=html,
                module_identifier=mod_id,
                position=pos,
            ))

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
            urls.append(ExternalUrl(
                identifier=identifier,
                title=title,
                url=url,
                module_identifier=mod_id,
                position=pos,
            ))

        return urls

    # ------------------------------------------------------------------
    # File attachments
    # ------------------------------------------------------------------

    def _find_attachments(self) -> List[str]:
        """Return zip paths of all files under web_resources/."""
        return [
            name for name in self._zf.namelist()
            if name.startswith("web_resources/") and not name.endswith("/")
        ]
