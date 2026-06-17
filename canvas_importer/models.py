"""Data models for Canvas course content extracted from an .imscc file."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class CourseInfo:
    title: str
    description: str = ""
    section: str = ""


# ---------------------------------------------------------------------------
# Rubrics
# ---------------------------------------------------------------------------

@dataclass
class RubricRating:
    description: str    # short label / title
    points: float
    detail: str = ""    # longer description text


@dataclass
class RubricCriterion:
    description: str
    long_description: str = ""
    points: float = 0.0
    ratings: List[RubricRating] = field(default_factory=list)


@dataclass
class Rubric:
    identifier: str
    title: str
    points_possible: float = 0.0
    criteria: List[RubricCriterion] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Quiz questions
# ---------------------------------------------------------------------------

@dataclass
class QuizChoice:
    identifier: str
    text: str
    is_correct: bool = False


@dataclass
class QuizQuestion:
    identifier: str
    question_type: str          # multiple_choice, true_false, essay, short_answer,
                                # multiple_answers, matching, fill_in_blank
    text: str
    points: float = 1.0
    choices: List[QuizChoice] = field(default_factory=list)
    correct_text: str = ""      # for short_answer / fill_in_blank


# ---------------------------------------------------------------------------
# Module requirements
# ---------------------------------------------------------------------------

@dataclass
class ModuleRequirement:
    item_identifier: str
    item_title: str
    req_type: str               # must_view, must_submit, must_contribute,
                                # must_score_above, must_mark_done
    min_score: Optional[float] = None


# ---------------------------------------------------------------------------
# Content items
# ---------------------------------------------------------------------------

@dataclass
class Module:
    identifier: str
    title: str
    position: int = 0
    sequential: bool = False
    requirements: List[ModuleRequirement] = field(default_factory=list)
    prerequisite_module_identifiers: List[str] = field(default_factory=list)


@dataclass
class Assignment:
    identifier: str
    title: str
    description: str = ""
    due_at: Optional[str] = None
    points_possible: Optional[float] = None
    module_identifier: Optional[str] = None
    position: int = 0
    rubric_identifier: Optional[str] = None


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
    questions: List[QuizQuestion] = field(default_factory=list)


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


# ---------------------------------------------------------------------------
# Course
# ---------------------------------------------------------------------------

@dataclass
class CanvasCourse:
    info: CourseInfo
    modules: List[Module] = field(default_factory=list)
    assignments: List[Assignment] = field(default_factory=list)
    discussions: List[Discussion] = field(default_factory=list)
    quizzes: List[Quiz] = field(default_factory=list)
    pages: List[Page] = field(default_factory=list)
    external_urls: List[ExternalUrl] = field(default_factory=list)
    rubrics: Dict[str, Rubric] = field(default_factory=dict)
    # zip paths of web_resources/* files to be extracted by the exporter
    attachment_paths: List[str] = field(default_factory=list)
