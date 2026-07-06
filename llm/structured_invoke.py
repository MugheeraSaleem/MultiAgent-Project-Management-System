import time
from typing import Any, Optional, TypeVar

from utils.chunk_config import LLM_MAX_RETRIES


T = TypeVar("T")


TRANSIENT_LLM_ERROR_NAMES = (
    "APIConnectionError",
    "APITimeoutError",
    "ConnectError",
    "ConnectionError",
    "ConnectTimeout",
    "InternalServerError",
    "NetworkError",
    "RateLimitError",
    "ReadError",
    "ReadTimeout",
    "RemoteProtocolError",
    "ServiceUnavailableError",
    "TimeoutException",
    "WriteError",
    "WriteTimeout",
)


class LLMServiceUnavailableError(RuntimeError):
    def __init__(self, label: str, attempts: int, original_error: Exception):
        self.label = label
        self.attempts = attempts
        self.original_error = original_error
        super().__init__(
            f"{label} API did not respond after {attempts} attempts: "
            f"{original_error}"
        )


class LLMGenerationFailedError(RuntimeError):
    def __init__(self, label: str, attempts: int, original_error: Exception):
        self.label = label
        self.attempts = attempts
        self.original_error = original_error
        super().__init__(
            f"{label} failed to produce a valid structured response after "
            f"{attempts} attempts: {original_error}"
        )


def _iter_exception_chain(exc: Exception):
    current = exc
    seen = set()
    while current and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def _is_transient_llm_error(exc: Exception) -> bool:
    for chained in _iter_exception_chain(exc):
        class_name = chained.__class__.__name__
        module_name = chained.__class__.__module__
        message = str(chained).lower()
        if class_name in TRANSIENT_LLM_ERROR_NAMES:
            return True
        if "httpx" in module_name or "httpcore" in module_name:
            return True
        if any(
            marker in message
            for marker in (
                "connection error",
                "connect error",
                "connection reset",
                "connection refused",
                "getaddrinfo failed",
                "timed out",
                "timeout",
                "temporarily unavailable",
                "service unavailable",
                "rate limit",
                "too many requests",
                "overloaded",
                "status code: 429",
                "status code: 500",
                "status code: 502",
                "status code: 503",
                "status code: 504",
                "status code: 529",
            )
        ):
            return True
    return False


def _is_generation_format_error(exc: Exception) -> bool:
    for chained in _iter_exception_chain(exc):
        class_name = chained.__class__.__name__
        message = str(chained).lower()
        if class_name in (
            "JSONDecodeError",
            "OutputParserException",
            "ValidationError",
        ):
            return True
        if any(
            marker in message
            for marker in (
                "could not parse",
                "invalid json",
                "jsondecodeerror",
                "outputparserexception",
                "structured output",
                "validation error",
                "unexpected end",
                "unterminated",
                "truncated",
            )
        ):
            return True
    return False


def invoke_with_retries(
    llm: Any,
    messages: list,
    *,
    label: str = "llm",
    max_retries: int = LLM_MAX_RETRIES,
) -> T:
    last_error: Optional[Exception] = None
    total_attempts = max_retries + 1

    for attempt in range(total_attempts):
        try:
            return llm.invoke(messages)
        except Exception as exc:
            last_error = exc
            if attempt < max_retries:
                print(
                    f"[WARN] {label} invoke failed "
                    f"(attempt {attempt + 1}/{total_attempts}): {exc}"
                )
                time.sleep(min(2 ** attempt, 8))

    if last_error is not None:
        if _is_transient_llm_error(last_error):
            raise LLMServiceUnavailableError(
                label,
                total_attempts,
                last_error,
            ) from last_error
        if _is_generation_format_error(last_error):
            raise LLMGenerationFailedError(
                label,
                total_attempts,
                last_error,
            ) from last_error
        raise last_error
    raise RuntimeError(f"{label} invoke failed with no result")


def invoke_structured(
    llm: Any,
    messages: list,
    *,
    label: str = "structured",
    max_retries: int = LLM_MAX_RETRIES,
) -> T:
    return invoke_with_retries(
        llm,
        messages,
        label=label,
        max_retries=max_retries,
    )
