"""Data models for Canvas course content extracted from an .imscc file."""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class CourseInfo:
    title: str
    description: str = ""
    section: str = ""


@dataclass
class Module:
    identifier: str
    title: str
    position: int = 0


@dataclass
class Assignment:
    identifier: str
    title: str
    description: str = ""
    due_at: Optional[str] = None
    points_possible: Optional[float] = None
    module_identifier: Optional[str] = None
    position: int = 0


@dataclass
class Discussion:
    identifier: str
    title: str
    description: str = ""
    module_identifier: Optional[str] = None
    position: int = 0


@dataclass
class Quiz:
    identifier: str
    title: str
    description: str = ""
    due_at: Optional[str] = None
    points_possible: Optional[float] = None
    module_identifier: Optional[str] = None
    position: int = 0


@dataclass
class Page:
    identifier: str
    title: str
    content: str = ""
    module_identifier: Optional[str] = None
    position: int = 0


@dataclass
class ExternalUrl:
    identifier: str
    title: str
    url: str = ""
    module_identifier: Optional[str] = None
    position: int = 0


@dataclass
class CanvasCourse:
    info: CourseInfo
    modules: List[Module] = field(default_factory=list)
    assignments: List[Assignment] = field(default_factory=list)
    discussions: List[Discussion] = field(default_factory=list)
    quizzes: List[Quiz] = field(default_factory=list)
    pages: List[Page] = field(default_factory=list)
    external_urls: List[ExternalUrl] = field(default_factory=list)
