"""Orchestrate the Canvas → Google Classroom import."""

import time
from typing import Dict, Optional

from .classroom import GoogleClassroomClient
from .models import CanvasCourse
from .parser import IMSCCParser

# Small pause between API calls to respect rate limits (500 req / 100 s per user)
_API_DELAY = 0.25


class CanvasToClassroomImporter:
    """
    Parse an .imscc file and push its content into Google Classroom.

    Parameters
    ----------
    imscc_path : str
        Path to the .imscc export file from Canvas.
    credentials_path : str
        Path to the OAuth2 ``credentials.json`` file from Google Cloud Console.
    token_path : str
        Where to cache the OAuth2 access/refresh token (created on first run).
    course_id : str or None
        Import into an existing Google Classroom course by ID.
        If *None* a new course is created.
    publish : bool
        When *True* all created items are immediately published (PUBLISHED).
        Default is *False* (creates items as DRAFT so you can review first).
    dry_run : bool
        When *True* the file is parsed and a summary is printed without making
        any API calls.
    verbose : bool
        Print details for every created item.
    """

    def __init__(
        self,
        imscc_path: str,
        credentials_path: str = "credentials.json",
        token_path: str = "token.json",
        course_id: Optional[str] = None,
        publish: bool = False,
        dry_run: bool = False,
        verbose: bool = False,
    ):
        self.imscc_path = imscc_path
        self.credentials_path = credentials_path
        self.token_path = token_path
        self.course_id = course_id
        self.state = "PUBLISHED" if publish else "DRAFT"
        self.dry_run = dry_run
        self.verbose = verbose

        self._client = GoogleClassroomClient(credentials_path, token_path)
        self._stats: Dict[str, int] = {
            "modules": 0,
            "assignments": 0,
            "discussions": 0,
            "quizzes": 0,
            "pages": 0,
            "external_urls": 0,
        }

    # ------------------------------------------------------------------
    # Public entry-point
    # ------------------------------------------------------------------

    def run(self) -> str:
        """
        Execute the full import.

        Returns the Google Classroom course ID.
        """
        self._log("Parsing .imscc file …")
        course = IMSCCParser(self.imscc_path).parse()
        self._print_summary(course)

        if self.dry_run:
            self._log("\n[DRY RUN] No changes made to Google Classroom.")
            return ""

        self._log("\nAuthenticating with Google …")
        self._client.authenticate()

        # Resolve or create the course
        if self.course_id:
            gc_course = self._client.get_course(self.course_id)
            self._log(f"Using existing course: {gc_course['name']} ({self.course_id})")
        else:
            gc_course = self._client.create_course(
                title=course.info.title,
                description=course.info.description,
                section=course.info.section,
            )
            self.course_id = gc_course["id"]
            self._log(f"Created course: {gc_course['name']} (id={self.course_id})")

        # Build topic map: canvas_module_id → google_topic_id
        topic_map: Dict[str, str] = {}
        for module in course.modules:
            time.sleep(_API_DELAY)
            topic = self._client.create_topic(self.course_id, module.title)
            topic_map[module.identifier] = topic["topicId"]
            self._stats["modules"] += 1
            self._verbose(f"  Topic: {module.title}")

        # Assignments
        for item in sorted(course.assignments, key=lambda a: a.position):
            time.sleep(_API_DELAY)
            topic_id = topic_map.get(item.module_identifier or "")
            self._client.create_assignment(
                course_id=self.course_id,
                title=item.title,
                description=item.description,
                due_at=item.due_at,
                points_possible=item.points_possible,
                topic_id=topic_id,
                state=self.state,
            )
            self._stats["assignments"] += 1
            self._verbose(f"  Assignment: {item.title}")

        # Discussions
        for item in sorted(course.discussions, key=lambda d: d.position):
            time.sleep(_API_DELAY)
            topic_id = topic_map.get(item.module_identifier or "")
            self._client.create_short_answer_question(
                course_id=self.course_id,
                title=item.title,
                description=item.description,
                topic_id=topic_id,
                state=self.state,
            )
            self._stats["discussions"] += 1
            self._verbose(f"  Discussion: {item.title}")

        # Quizzes  (imported as assignments; full quiz engine not available via API)
        for item in sorted(course.quizzes, key=lambda q: q.position):
            time.sleep(_API_DELAY)
            topic_id = topic_map.get(item.module_identifier or "")
            note = "\n\n[Imported from Canvas quiz — questions must be re-created in Google Forms]"
            self._client.create_assignment(
                course_id=self.course_id,
                title=item.title,
                description=(item.description or "") + note,
                due_at=item.due_at,
                points_possible=item.points_possible,
                topic_id=topic_id,
                state=self.state,
            )
            self._stats["quizzes"] += 1
            self._verbose(f"  Quiz: {item.title}")

        # Pages
        for item in sorted(course.pages, key=lambda p: p.position):
            time.sleep(_API_DELAY)
            topic_id = topic_map.get(item.module_identifier or "")
            self._client.create_material(
                course_id=self.course_id,
                title=item.title,
                description=item.content,
                topic_id=topic_id,
                state=self.state,
            )
            self._stats["pages"] += 1
            self._verbose(f"  Page: {item.title}")

        # External URLs
        for item in sorted(course.external_urls, key=lambda u: u.position):
            time.sleep(_API_DELAY)
            topic_id = topic_map.get(item.module_identifier or "")
            self._client.create_material(
                course_id=self.course_id,
                title=item.title,
                topic_id=topic_id,
                link_url=item.url,
                state=self.state,
            )
            self._stats["external_urls"] += 1
            self._verbose(f"  URL: {item.title} → {item.url}")

        self._log("\nImport complete!")
        self._log(
            f"  Topics      : {self._stats['modules']}\n"
            f"  Assignments : {self._stats['assignments']}\n"
            f"  Discussions : {self._stats['discussions']}\n"
            f"  Quizzes     : {self._stats['quizzes']}\n"
            f"  Pages       : {self._stats['pages']}\n"
            f"  Links       : {self._stats['external_urls']}"
        )
        self._log(f"\nClassroom URL: https://classroom.google.com/c/{self.course_id}")
        return self.course_id

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _print_summary(self, course: CanvasCourse) -> None:
        self._log(f"\nCourse : {course.info.title}")
        self._log(f"  Modules     : {len(course.modules)}")
        self._log(f"  Assignments : {len(course.assignments)}")
        self._log(f"  Discussions : {len(course.discussions)}")
        self._log(f"  Quizzes     : {len(course.quizzes)}")
        self._log(f"  Pages       : {len(course.pages)}")
        self._log(f"  Links       : {len(course.external_urls)}")

    def _log(self, msg: str) -> None:
        print(msg)

    def _verbose(self, msg: str) -> None:
        if self.verbose:
            print(msg)
