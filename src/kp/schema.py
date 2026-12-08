"""Data model for KinyaPractical: items, responses and scores.

Every record is stored as one JSON object per line (JSON Lines).
The rules here are the single source of truth for what a valid record is.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Topic(str, Enum):
    business_money = "business_money"
    agriculture = "agriculture"
    public_services = "public_services"
    daily_life = "daily_life"


# Each topic has a fixed ID prefix, e.g. biz-0001.
TOPIC_PREFIX: dict[Topic, str] = {
    Topic.business_money: "biz",
    Topic.agriculture: "agr",
    Topic.public_services: "pub",
    Topic.daily_life: "life",
}


class TaskType(str, Enum):
    calculation = "calculation"
    factual = "factual"
    explanation = "explanation"
    advice = "advice"


class AnswerType(str, Enum):
    exact_number = "exact_number"
    exact_text = "exact_text"
    choice = "choice"
    open = "open"


class Split(str, Enum):
    public = "public"
    hidden = "hidden"


class Strict(BaseModel):
    """Base model: unknown fields are an error, so typos are caught."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Gold(Strict):
    """The correct answer. Which fields are required depends on answer_type."""

    value: float | None = None          # exact_number
    unit: str | None = None             # exact_number, e.g. "RWF", "kg"
    tolerance: float = Field(default=0, ge=0)  # exact_number, allowed +/- difference
    accepted: list[str] | None = None   # exact_text: all accepted spellings
    options: list[str] | None = None    # choice: options shown in the prompt
    correct: str | None = None          # choice: the right option
    reference: str | None = None        # open, optional: a model answer for the grader (any language)


class Criterion(Strict):
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    points: int = Field(ge=1, le=5)


def _all_strings(value: Any, path: str = "") -> list[tuple[str, str]]:
    """Every string inside a nested structure, with a readable field path."""
    if isinstance(value, str):
        return [(path, value)]
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in _all_strings(v, f"{path}.{k}" if path else str(k))]
    if isinstance(value, list):
        return [p for v in value for p in _all_strings(v, path)]
    return []


ID_PATTERN = re.compile(r"^(biz|agr|pub|life)-\d{4}$")
VERSION_PATTERN = re.compile(r"^\d+\.\d+$")


class Item(Strict):
    id: str
    topic: Topic
    task_type: TaskType
    prompt_rw: str = Field(min_length=1)
    prompt_en: str = Field(min_length=1)
    answer_type: AnswerType
    gold: Gold = Field(default_factory=Gold)  # open items may leave it out
    rubric: list[Criterion] = Field(default_factory=list)
    source: str = Field(min_length=1)
    grading_notes: str | None = None    # open items: extras worth noting, and what to mark down
    valid_as_of: date
    split: Split
    version: str

    @model_validator(mode="after")
    def check_consistency(self) -> "Item":
        problems: list[str] = []

        if not ID_PATTERN.match(self.id):
            problems.append(f"id '{self.id}' must look like biz-0001, agr-0001, pub-0001 or life-0001")
        elif not self.id.startswith(TOPIC_PREFIX[self.topic] + "-"):
            problems.append(f"id '{self.id}' must start with '{TOPIC_PREFIX[self.topic]}-' for topic {self.topic.value}")

        if not VERSION_PATTERN.match(self.version):
            problems.append(f"version '{self.version}' must look like 0.1")

        if self.valid_as_of > date.today():
            problems.append("valid_as_of cannot be in the future")

        g = self.gold
        if self.answer_type is AnswerType.exact_number:
            if g.value is None:
                problems.append("exact_number items need gold.value")
        elif self.answer_type is AnswerType.exact_text:
            if not g.accepted or not all(a.strip() for a in g.accepted):
                problems.append("exact_text items need gold.accepted with at least one non-empty answer")
        elif self.answer_type is AnswerType.choice:
            if not g.options or len(g.options) < 2:
                problems.append("choice items need gold.options with at least 2 options")
            elif g.correct not in g.options:
                problems.append("choice items need gold.correct to be one of gold.options")
        # open items: gold.reference (a model answer, any language) is optional; the rubric is what is graded

        if self.answer_type is AnswerType.open:
            if not 2 <= len(self.rubric) <= 5:
                problems.append("open items need 2 to 5 rubric criteria")
            names = [c.name for c in self.rubric]
            if len(names) != len(set(names)):
                problems.append("rubric criterion names must be unique")
        elif self.rubric:
            problems.append("only open items may have a rubric; exact answers are scored automatically")

        todo_fields = sorted({name for name, text in _all_strings(self.model_dump()) if "TODO" in text})
        if todo_fields:
            problems.append(f"replace the TODO placeholder in: {', '.join(todo_fields)}")

        if problems:
            raise ValueError("; ".join(problems))
        return self

    @property
    def max_points(self) -> int:
        if self.answer_type is AnswerType.open:
            return sum(c.points for c in self.rubric)
        return 1


class ResponseStatus(str, Enum):
    ok = "ok"
    rate_limited = "rate_limited"
    failed = "failed"


class Response(Strict):
    """One model's answer to one item."""

    run_id: str = Field(min_length=1)
    item_id: str
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    model_version: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    request_hash: str = Field(min_length=1)
    output_text: str | None = None
    latency_ms: int | None = Field(default=None, ge=0)
    tokens_in: int | None = Field(default=None, ge=0)
    tokens_out: int | None = Field(default=None, ge=0)
    status: ResponseStatus
    error: str | None = None
    timestamp: datetime

    @model_validator(mode="after")
    def check_status(self) -> "Response":
        if self.status is ResponseStatus.ok and self.output_text is None:
            raise ValueError("an ok response needs output_text")
        if self.status is not ResponseStatus.ok and not self.error:
            raise ValueError("a failed or rate-limited response needs an error message")
        return self


class ScoreMethod(str, Enum):
    auto_exact = "auto_exact"
    human_rubric = "human_rubric"


class ErrorTag(str, Enum):
    wrong_number = "wrong_number"
    wrong_fact = "wrong_fact"
    language_switch = "language_switch"
    hallucination = "hallucination"
    unsafe_advice = "unsafe_advice"
    refused = "refused"
    incomplete = "incomplete"
    off_topic = "off_topic"


class Score(Strict):
    """One grade for one response."""

    item_id: str
    model: str = Field(min_length=1)
    method: ScoreMethod
    points: float = Field(ge=0)
    max_points: float = Field(gt=0)
    criteria: dict[str, float] = Field(default_factory=dict)
    error_tags: list[ErrorTag] = Field(default_factory=list)
    grader: str = Field(min_length=1)
    graded_at: datetime
    note: str | None = None

    @model_validator(mode="after")
    def check_points(self) -> "Score":
        if self.points > self.max_points:
            raise ValueError("points cannot be more than max_points")
        if self.criteria and abs(sum(self.criteria.values()) - self.points) > 1e-9:
            raise ValueError("criteria points must add up to points")
        return self
