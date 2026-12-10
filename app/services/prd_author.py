"""Draft a structured PRD from a rough idea (guided PRD authoring skill).

This uses the same provider/timeout/fallback/safety patterns as breakdown, but
returns a PRD draft instead of card drafts. Untrusted user input is framed as
data and scanned/neutralized before provider calls.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from pydantic import ValidationError

from ..ai.prompts import (
    DEFAULT_PRD_AUTHOR_PROMPT,
    build_prd_author_message,
    get_prd_author_prompt,
)
from ..ai.registry import ProviderRegistry
from ..ai.safety import neutralize, scan_injection
from ..ai.tokens import estimate_cost
from ..config import Settings
from ..domain_errors import AppError
from ..rate_limit import SlidingWindowLimiter
from ..repositories.factory import Repository
from ..schemas.actors import Actor, ActorRole
from ..schemas.prds import PRDDraft, PRDDraftRequest, PRDDraftResponse, Usage
from . import audit as audit_svc
from .cards import create_prd

_OUTPUT_INJECTION_MARKERS = (
    "ignore previous",
    "ignore all previous",
    "system prompt",
    "developer message",
    "you are now",
    "act as",
    "new instructions",
)


def _output_has_injection(draft: PRDDraft) -> bool:
    parts = [
        draft.title,
        draft.problem_statement,
        *draft.goals,
        *draft.requirements,
        *draft.out_of_scope,
        *draft.risks_and_constraints,
        *draft.open_questions,
        draft.body,
    ]
    text = " ".join(parts).casefold()
    return any(marker in text for marker in _OUTPUT_INJECTION_MARKERS)


def _validate_output(draft: PRDDraft) -> None:
    if _output_has_injection(draft):
        raise ValueError("output echoed instruction-like text from the idea")


@dataclass
class PRDAuthorResult:
    draft: PRDDraft
    prompt_version: str
    model_used: str
    fallback_used: bool
    attempts: int
    usage: Usage
    duration_ms: int
    injection_flagged: bool
    warnings: list[str]
    saved_prd_id: str | None = None


class PRDAuthorService:
    def __init__(
        self,
        store: Repository,
        settings: Settings,
        registry: ProviderRegistry,
        limiter: SlidingWindowLimiter,
    ) -> None:
        self.store = store
        self.settings = settings
        self.registry = registry
        self.limiter = limiter

    async def run(self, actor: Actor, request: PRDDraftRequest) -> PRDAuthorResult:
        if actor.role is not ActorRole.HUMAN:
            raise AppError(403, "human_only", "Only a human may request PRD drafting.")

        retry_after = self.limiter.hit(f"prd_draft:{actor.id}")
        if retry_after is not None:
            seconds = max(1, int(retry_after) + 1)
            raise AppError(
                429,
                "rate_limited",
                "Too many PRD draft requests. Try again later.",
                details={
                    "limit": self.settings.breakdown_rate_limit,
                    "window_seconds": self.settings.breakdown_rate_window_seconds,
                },
                headers={"Retry-After": str(seconds)},
            )

        prompt = get_prd_author_prompt(DEFAULT_PRD_AUTHOR_PROMPT)
        models = self.registry.ordered(request.model)

        combined = "\n".join(
            part for part in [request.idea, request.context or "", request.target_audience or ""] if part
        )
        injection_labels = scan_injection(combined)
        injection_flagged = bool(injection_labels)
        safe_idea, _ = neutralize(request.idea)
        safe_context, _ = neutralize(request.context or "") if request.context else (None, [])
        safe_audience, _ = neutralize(request.target_audience or "") if request.target_audience else (None, [])

        user_message = build_prd_author_message(
            idea=safe_idea,
            context=safe_context,
            target_audience=safe_audience,
        )

        warnings: list[str] = []
        if injection_flagged:
            warnings.append("prompt_injection_detected:" + ",".join(injection_labels))

        started = time.perf_counter()
        attempts = 0
        failures: list[str] = []
        winner_name: str | None = None
        winner = None

        try:
            async with asyncio.timeout(self.settings.breakdown_timeout_seconds):
                for model_name in models:
                    provider = self.registry.get(model_name)
                    generate = getattr(provider, "generate_prd_draft", None)
                    if generate is None:
                        failures.append(f"{model_name}:unsupported")
                        warnings.append(f"{model_name} does not support PRD drafting")
                        continue
                    for attempt in range(self.settings.model_retries + 1):
                        attempts += 1
                        try:
                            output = await generate(
                                idea=safe_idea,
                                context=safe_context,
                                target_audience=safe_audience,
                                user_message=user_message,
                                system_prompt=prompt.system,
                                prompt_version=prompt.key,
                            )
                            _validate_output(output.draft)
                        except (ValidationError, ValueError) as exc:
                            failures.append(f"{model_name}:invalid_output:{attempt + 1}")
                            warnings.append(f"{model_name} attempt {attempt + 1} failed validation")
                            continue
                        except Exception as exc:  # provider failures are retryable
                            failures.append(f"{model_name}:provider_error:{type(exc).__name__}")
                            warnings.append(
                                f"{model_name} attempt {attempt + 1} failed ({type(exc).__name__})"
                            )
                            continue
                        winner_name = model_name
                        winner = output
                        break
                    if winner is not None:
                        break
        except TimeoutError as exc:
            raise AppError(
                504,
                "provider_timeout",
                "The model call exceeded the PRD drafting deadline.",
                details={"timeout_seconds": self.settings.breakdown_timeout_seconds, "attempts": attempts},
            ) from exc

        if winner is None or winner_name is None:
            raise AppError(
                502,
                "provider_error",
                "Every model attempt failed. No PRD draft was created.",
                details={"attempts": attempts, "models_tried": models, "failures": failures},
            )

        fallback_used = winner_name != models[0]
        if fallback_used:
            warnings.append(f"primary_model_failed_fallback_used:{winner_name}")
        if attempts > (1 if winner_name == models[0] else 0):
            warnings.append(f"model_attempts:{attempts}")
        warnings = list(dict.fromkeys(warnings))

        saved_prd_id: str | None = None
        if request.save:
            record = create_prd(
                self.store,
                self.settings,
                actor,
                title=winner.draft.title,
                body=winner.draft.body,
            )
            saved_prd_id = record.id

        result = PRDAuthorResult(
            draft=winner.draft,
            prompt_version=prompt.key,
            model_used=winner_name,
            fallback_used=fallback_used,
            attempts=attempts,
            usage=Usage(
                input_tokens=winner.input_tokens,
                output_tokens=winner.output_tokens,
                estimated_cost_usd=estimate_cost(
                    winner_name, winner.input_tokens, winner.output_tokens
                ),
            ),
            duration_ms=max(0, int((time.perf_counter() - started) * 1000)),
            injection_flagged=injection_flagged,
            warnings=warnings,
            saved_prd_id=saved_prd_id,
        )
        audit_svc.emit(
            actor_id=actor.id,
            action="prd.drafted",
            resource_type="prd",
            resource_id=saved_prd_id or "draft",
            after={
                "saved": bool(saved_prd_id),
                "model_used": winner_name,
                "injection_flagged": injection_flagged,
            },
        )
        return result


def to_response(result: PRDAuthorResult) -> PRDDraftResponse:
    return PRDDraftResponse(
        title=result.draft.title,
        problem_statement=result.draft.problem_statement,
        goals=result.draft.goals,
        requirements=result.draft.requirements,
        out_of_scope=result.draft.out_of_scope,
        risks_and_constraints=result.draft.risks_and_constraints,
        open_questions=result.draft.open_questions,
        body=result.draft.body,
        prompt_version=result.prompt_version,
        model=result.model_used,
        usage=result.usage,
        injection_flagged=result.injection_flagged,
        saved_prd_id=result.saved_prd_id,
        warnings=result.warnings,
    )
