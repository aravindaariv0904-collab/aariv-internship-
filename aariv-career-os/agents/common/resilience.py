"""Bounded retries and wall-clock timeout wrapper for resilient agent execution."""

from __future__ import annotations

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError


class AgentExecutionError(RuntimeError):
    """Structured recoverable error raised when an agent exceeds retries or timeout."""

    def __init__(
        self,
        *,
        stage: str,
        error_code: str,
        attempts: int,
        message: str,
    ) -> None:
        super().__init__(message)
        self.stage = stage
        self.error_code = error_code
        self.attempts = attempts
        self.message = message


def run_with_retry_and_timeout[T](
    fn: Callable[[int], T],
    *,
    stage: str,
    max_retries: int = 2,
    timeout_seconds: float = 15.0,
    backoff_seconds: float = 0.05,
) -> tuple[T, int, int]:
    """Execute `fn(attempt_index)` with bounded retries and timeout.

    Returns `(result, attempts_used, total_duration_ms)`.
    """
    started = time.monotonic()
    total_attempts = max(1, max_retries + 1)
    last_error_code = "AGENT_ERROR"
    last_message = "Unknown execution failure"

    for attempt in range(1, total_attempts + 1):
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(fn, attempt)
                result = future.result(timeout=timeout_seconds)
            elapsed_ms = int((time.monotonic() - started) * 1000)
            return result, attempt, elapsed_ms
        except FuturesTimeoutError:
            last_error_code = "AGENT_TIMEOUT"
            last_message = (
                f"Stage '{stage}' exceeded timeout ({timeout_seconds}s) on attempt {attempt}/{total_attempts}."
            )
        except Exception as exc:  # noqa: BLE001 - resilience wrapper converts any node failure to recoverable job error
            last_error_code = type(exc).__name__.upper()
            last_message = f"Stage '{stage}' failed on attempt {attempt}/{total_attempts}: {exc}"

        if attempt < total_attempts and backoff_seconds > 0:
            time.sleep(backoff_seconds * attempt)

    raise AgentExecutionError(
        stage=stage,
        error_code=last_error_code,
        attempts=total_attempts,
        message=last_message,
    )
