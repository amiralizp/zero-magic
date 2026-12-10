"""PRD and breakdown contracts.

``CardDraft`` and ``Breakdown`` are the structured-output contract for the
model. Validators are part of the contract: invalid model output is rejected
and retried rather than stored.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from .actors import Actor
from .cards import CardRead

MAX_DRAFT_CARDS = 10
MAX_DRAFT_CRITERIA = 5
MAX_CRITERION_LENGTH = 300
_INVISIBLE_CHARS = frozenset("\u200b\u200c\u200d\u2060\ufeff\u3164\u115f\u1160\u180e")


def _visible_text(value: str) -> str:
    return "".join(ch for ch in value if ch not in _INVISIBLE_CHARS)


def _clean(value: str, *, min_visible: int | None = None) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("must not be blank")
    visible = _visible_text(cleaned).strip()
    if not visible:
        raise ValueError("must not be blank")
    if min_visible is not None and len(_visible_text(cleaned)) < min_visible:
        raise ValueError(f"must contain at least {min_visible} visible characters")
    return cleaned


class PRDCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=120)
    body: str = Field(min_length=20, max_length=20_000)

    @field_validator("title", "body")
    @classmethod
    def _strip(cls, value: str, info: object) -> str:
        field_name = getattr(info, "field_name", None)
        min_visible = 20 if field_name == "body" else 3 if field_name == "title" else None
        return _clean(value, min_visible=min_visible)


class PRDRead(BaseModel):
    id: str
    title: str
    body: str
    created_by: Actor
    created_at: datetime


class PRDList(BaseModel):
    items: list[PRDRead]
    total: int


class CardDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=80)
    goal: str = Field(min_length=10, max_length=400)
    acceptance_criteria: list[str] = Field(
        min_length=1, max_length=MAX_DRAFT_CRITERIA
    )
    depends_on: list[str] = Field(default_factory=list, max_length=MAX_DRAFT_CARDS)

    @field_validator("title", "goal")
    @classmethod
    def _text(cls, value: str, info: object) -> str:
        field_name = getattr(info, "field_name", None)
        min_visible = 10 if field_name == "goal" else 3 if field_name == "title" else None
        return _clean(value, min_visible=min_visible)

    @field_validator("acceptance_criteria")
    @classmethod
    def _criteria(cls, value: list[str]) -> list[str]:
        cleaned = [_clean(item) for item in value]
        if any(len(item) > MAX_CRITERION_LENGTH for item in cleaned):
            raise ValueError(
                f"acceptance criteria items must be at most {MAX_CRITERION_LENGTH} characters"
            )
        if len({item.casefold() for item in cleaned}) != len(cleaned):
            raise ValueError("acceptance criteria must be unique")
        return cleaned

    @field_validator("depends_on")
    @classmethod
    def _deps(cls, value: list[str]) -> list[str]:
        cleaned = [_clean(dep) for dep in value]
        if len({dep.casefold() for dep in cleaned}) != len(cleaned):
            raise ValueError("depends_on must be unique")
        return cleaned


class Breakdown(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cards: list[CardDraft] = Field(
        min_length=1, max_length=MAX_DRAFT_CARDS
    )

    @model_validator(mode="after")
    def _graph_is_sound(self) -> "Breakdown":
        titles = [card.title for card in self.cards]
        folded = [title.casefold() for title in titles]
        if len(set(folded)) != len(folded):
            raise ValueError("card titles must be unique")

        known = set(folded)
        for card in self.cards:
            for dep in card.depends_on:
                if dep.casefold() == card.title.casefold():
                    raise ValueError(f"card {card.title!r} cannot depend on itself")
                if dep.casefold() not in known:
                    raise ValueError(
                        f"card {card.title!r} depends on unknown card {dep!r}"
                    )

        graph = {
            card.title.casefold(): [dep.casefold() for dep in card.depends_on]
            for card in self.cards
        }
        visiting: set[str] = set()
        done: set[str] = set()

        def visit(node: str) -> None:
            if node in done:
                return
            if node in visiting:
                raise ValueError("depends_on contains a cycle")
            visiting.add(node)
            for dep in graph[node]:
                visit(dep)
            visiting.remove(node)
            done.add(node)

        for node in graph:
            visit(node)
        return self


class BreakdownRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # None means "use DEFAULT_PROMPT_VERSION from the environment".
    prompt_version: Literal["v1", "v2"] | None = None
    model: str | None = Field(default=None, max_length=120)


class Usage(BaseModel):
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    estimated_cost_usd: float = Field(ge=0)


class BreakdownRead(BaseModel):
    prd_id: str
    cards: list[CardRead]
    model_used: str
    fallback_used: bool
    prompt_version: str
    attempts: int
    usage: Usage
    duration_ms: int
    warnings: list[str] = Field(default_factory=list)


def _clean_optional_text(value: str | None, *, max_length: int) -> str | None:
    if value is None:
        return None
    cleaned = _clean(value)
    if len(cleaned) > max_length:
        raise ValueError(f"must be at most {max_length} characters")
    return cleaned


class PRDDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idea: str = Field(min_length=10, max_length=4000)
    context: str | None = Field(default=None, max_length=2000)
    target_audience: str | None = Field(default=None, max_length=200)
    model: str | None = Field(default=None, max_length=120)
    save: bool = False

    @field_validator("idea")
    @classmethod
    def _idea(cls, value: str) -> str:
        return _clean(value, min_visible=10)

    @field_validator("context")
    @classmethod
    def _context(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, max_length=2000)

    @field_validator("target_audience")
    @classmethod
    def _target_audience(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, max_length=200)


class PRDDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=120)
    problem_statement: str = Field(min_length=10, max_length=2000)
    goals: list[str] = Field(min_length=1, max_length=10)
    requirements: list[str] = Field(min_length=1, max_length=20)
    out_of_scope: list[str] = Field(default_factory=list, max_length=15)
    risks_and_constraints: list[str] = Field(default_factory=list, max_length=15)
    open_questions: list[str] = Field(default_factory=list, max_length=15)
    body: str = Field(min_length=20, max_length=20_000)

    @field_validator("title", "problem_statement", "body")
    @classmethod
    def _text(cls, value: str, info: object) -> str:
        field_name = getattr(info, "field_name", None)
        min_visible = 20 if field_name == "body" else 10 if field_name == "problem_statement" else 3
        cleaned = _clean(value, min_visible=min_visible)
        if field_name == "title" and len(cleaned) > 120:
            raise ValueError("must be at most 120 characters")
        return cleaned

    @field_validator("goals", "requirements", "out_of_scope", "risks_and_constraints", "open_questions")
    @classmethod
    def _items(cls, value: list[str]) -> list[str]:
        cleaned = [_clean(item) for item in value]
        if len({item.casefold() for item in cleaned}) != len(cleaned):
            raise ValueError("items must be unique")
        return cleaned


class PRDDraftResponse(BaseModel):
    title: str
    problem_statement: str
    goals: list[str]
    requirements: list[str]
    out_of_scope: list[str]
    risks_and_constraints: list[str]
    open_questions: list[str]
    body: str
    prompt_version: str
    model: str
    usage: Usage
    injection_flagged: bool = False
    saved_prd_id: str | None = None
    warnings: list[str] = Field(default_factory=list)

