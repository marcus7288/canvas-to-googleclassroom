"""
Google Classroom API client.

Authentication:
  Requires a credentials.json OAuth 2.0 client-ID file downloaded from the
  Google Cloud Console.  On first run the user is taken through a browser-based
  consent flow; subsequent runs reuse token.json.
"""

import os
import time
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

_SCOPES = [
    "https://www.googleapis.com/auth/classroom.courses",
    "https://www.googleapis.com/auth/classroom.coursework.students",
    "https://www.googleapis.com/auth/classroom.coursework.me",
    "https://www.googleapis.com/auth/classroom.topics",
    "https://www.googleapis.com/auth/classroom.announcements",
    "https://www.googleapis.com/auth/classroom.rosters",
]

# Retry config for transient errors
_MAX_RETRIES = 5
_RETRY_CODES = {429, 500, 502, 503, 504}


def _retry(fn, *args, **kwargs):
    """Call *fn* with exponential back-off on transient HTTP errors."""
    from googleapiclient.errors import HttpError  # noqa: PLC0415

    delay = 2
    for attempt in range(_MAX_RETRIES):
        try:
            return fn(*args, **kwargs).execute()
        except HttpError as exc:
            if exc.resp.status in _RETRY_CODES and attempt < _MAX_RETRIES - 1:
                time.sleep(delay)
                delay *= 2
            else:
                raise


def _parse_due_date(due_at: Optional[str]) -> Tuple[Optional[Dict], Optional[Dict]]:
    """Convert Canvas ISO-8601 due_at string to Google Classroom dueDate / dueTime."""
    if not due_at:
        return None, None
    try:
        dt = datetime.fromisoformat(due_at.replace("Z", "+00:00"))
        due_date = {"year": dt.year, "month": dt.month, "day": dt.day}
        due_time = {"hours": dt.hour, "minutes": dt.minute, "seconds": 0, "nanos": 0}
        return due_date, due_time
    except (ValueError, AttributeError):
        return None, None


class GoogleClassroomClient:
    """Thin wrapper around the Google Classroom REST API."""

    def __init__(self, credentials_path: str = "credentials.json", token_path: str = "token.json"):
        self.credentials_path = credentials_path
        self.token_path = token_path
        self._service = None

    # ------------------------------------------------------------------
    # Auth
    # ------------------------------------------------------------------

    def authenticate(self) -> None:
        """Run OAuth2 flow (or refresh an existing token) and build the service."""
        # Defer heavy Google-auth imports until actually needed
        from google.auth.transport.requests import Request  # noqa: PLC0415
        from google.oauth2.credentials import Credentials  # noqa: PLC0415
        from google_auth_oauthlib.flow import InstalledAppFlow  # noqa: PLC0415
        from googleapiclient.discovery import build  # noqa: PLC0415

        creds: Optional[Credentials] = None

        if os.path.exists(self.token_path):
            creds = Credentials.from_authorized_user_file(self.token_path, _SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(self.credentials_path):
                    raise FileNotFoundError(
                        f"OAuth credentials file not found: {self.credentials_path}\n"
                        "Download it from Google Cloud Console → APIs & Services → Credentials."
                    )
                flow = InstalledAppFlow.from_client_secrets_file(
                    self.credentials_path, _SCOPES
                )
                creds = flow.run_local_server(port=0)

            with open(self.token_path, "w") as fh:
                fh.write(creds.to_json())

        self._service = build("classroom", "v1", credentials=creds)

    @property
    def service(self):
        if self._service is None:
            raise RuntimeError("Call authenticate() before using the client.")
        return self._service

    # ------------------------------------------------------------------
    # Courses
    # ------------------------------------------------------------------

    def create_course(self, title: str, description: str = "", section: str = "") -> Dict:
        body: Dict[str, Any] = {"name": title, "ownerId": "me", "courseState": "PROVISIONED"}
        if description:
            body["description"] = description[:800]
        if section:
            body["section"] = section
        return _retry(self.service.courses().create, body=body)

    def get_course(self, course_id: str) -> Dict:
        return _retry(self.service.courses().get, id=course_id)

    # ------------------------------------------------------------------
    # Topics
    # ------------------------------------------------------------------

    def create_topic(self, course_id: str, name: str) -> Dict:
        body = {"name": name}
        return _retry(self.service.courses().topics().create, courseId=course_id, body=body)

    # ------------------------------------------------------------------
    # CourseWork  (assignments, questions)
    # ------------------------------------------------------------------

    def create_assignment(
        self,
        course_id: str,
        title: str,
        description: str = "",
        due_at: Optional[str] = None,
        points_possible: Optional[float] = None,
        topic_id: Optional[str] = None,
        state: str = "DRAFT",
    ) -> Dict:
        body: Dict[str, Any] = {
            "title": title,
            "workType": "ASSIGNMENT",
            "state": state,
        }
        if description:
            body["description"] = description[:5000]
        if topic_id:
            body["topicId"] = topic_id
        if points_possible is not None:
            body["maxPoints"] = int(points_possible)

        due_date, due_time = _parse_due_date(due_at)
        if due_date:
            body["dueDate"] = due_date
            body["dueTime"] = due_time

        return _retry(
            self.service.courses().courseWork().create,
            courseId=course_id,
            body=body,
        )

    def create_short_answer_question(
        self,
        course_id: str,
        title: str,
        description: str = "",
        topic_id: Optional[str] = None,
        state: str = "DRAFT",
    ) -> Dict:
        body: Dict[str, Any] = {
            "title": title,
            "workType": "SHORT_ANSWER_QUESTION",
            "state": state,
        }
        if description:
            body["description"] = description[:5000]
        if topic_id:
            body["topicId"] = topic_id

        return _retry(
            self.service.courses().courseWork().create,
            courseId=course_id,
            body=body,
        )

    # ------------------------------------------------------------------
    # CourseWorkMaterials  (readings, pages, links)
    # ------------------------------------------------------------------

    def create_material(
        self,
        course_id: str,
        title: str,
        description: str = "",
        topic_id: Optional[str] = None,
        link_url: Optional[str] = None,
        state: str = "DRAFT",
    ) -> Dict:
        body: Dict[str, Any] = {
            "title": title,
            "state": state,
        }
        if description:
            body["description"] = description[:5000]
        if topic_id:
            body["topicId"] = topic_id
        if link_url:
            body["materials"] = [{"link": {"url": link_url, "title": title}}]

        return _retry(
            self.service.courses().courseWorkMaterials().create,
            courseId=course_id,
            body=body,
        )

    # ------------------------------------------------------------------
    # Announcements
    # ------------------------------------------------------------------

    def create_announcement(
        self,
        course_id: str,
        text: str,
        state: str = "DRAFT",
    ) -> Dict:
        body: Dict[str, Any] = {"text": text[:4096], "state": state}
        return _retry(
            self.service.courses().announcements().create,
            courseId=course_id,
            body=body,
        )
