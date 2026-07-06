from typing import Any, Callable, Iterable, Optional, Set, Tuple

from langchain_core.messages import HumanMessage

from utils.chunk_config import ARTIFACT_VALIDATION_MAX_RETRIES
from llm.structured_invoke import invoke_structured


ValidationResult = Tuple[Set[str], Set[str]]


def _to_error_set(values: Optional[Iterable[Any]]) -> Set[str]:
    return {str(value) for value in values or [] if value}


def _format_errors(errors: Set[str]) -> str:
    return "\n".join(f"- {error}" for error in sorted(errors))


def invoke_validated_structured(
    llm: Any,
    messages: list,
    *,
    label: str,
    validate_result: Callable[[Any], ValidationResult],
    retry_context: str = "",
    max_validation_retries: int = ARTIFACT_VALIDATION_MAX_RETRIES,
) -> Tuple[Any, Set[str], Set[str]]:
    """Invoke an LLM, validate the artifact, and retry with feedback if needed."""
    current_messages = list(messages)
    last_result = None
    last_errors: Set[str] = set()
    last_warnings: Set[str] = set()

    for attempt in range(max_validation_retries + 1):
        result = invoke_structured(
            llm,
            current_messages,
            label=f"{label}_attempt_{attempt + 1}",
        )
        errors, warnings = validate_result(result)
        errors = _to_error_set(errors)
        warnings = _to_error_set(warnings)

        last_result = result
        last_errors = errors
        last_warnings = warnings

        if not errors:
            return result, errors, warnings

        print(
            f"[WARN] {label} validation failed "
            f"(attempt {attempt + 1}/{max_validation_retries + 1}): "
            + "; ".join(sorted(errors))
        )

        if attempt < max_validation_retries:
            current_messages = list(messages) + [
                HumanMessage(
                    content=f"""
The previous {label} output was rejected by artifact validation.

Validation errors:
{_format_errors(errors)}

Regenerate the complete artifact for the same request.
Use the provided requirements, plan, tasks, sprints, skeletons, and selected
scope as the source of truth.
Do not invent, rename, skip, merge, or move IDs.
Do not include work outside the selected phase, epic, sprint, theme, or batch.

{retry_context}
"""
                )
            ]

    return last_result, last_errors, last_warnings
