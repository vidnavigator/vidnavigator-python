"""Custom exception classes for VidNavigator SDK."""

from typing import Any, Dict, Optional


class VidNavigatorError(Exception):
    """Base class for all VidNavigator SDK errors.

    API errors carry the details from the JSON error body:

    - ``status_code``: HTTP status (``None`` for client-side errors)
    - ``error_code``: machine-readable code such as ``"invalid_schema"``
    - ``docs_url``: link to the relevant documentation, when provided
    - ``payload``: the full decoded error body
    """

    def __init__(
        self,
        message: str = "",
        *,
        status_code: Optional[int] = None,
        error_code: Optional[str] = None,
        docs_url: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.docs_url = docs_url
        self.payload = payload


class AuthenticationError(VidNavigatorError):
    """Raised when authentication fails (e.g., missing/invalid API key, HTTP 401)."""


class BadRequestError(VidNavigatorError):
    """Raised on HTTP 400 errors (invalid parameters)."""


class AccessDeniedError(VidNavigatorError):
    """Raised on HTTP 403 errors (insufficient permissions)."""


class NotFoundError(VidNavigatorError):
    """Raised when a requested resource is not found (HTTP 404)."""


class RateLimitExceededError(VidNavigatorError):
    """Raised on HTTP 429: too many requests (``rate_limit_exceeded``). Wait ``Retry-After`` seconds."""


class TooManyActiveJobsError(RateLimitExceededError):
    """Raised when a job submit is rejected (HTTP 429) because too many jobs are already running.

    No task is created; retry once some of your running jobs finish. Also raised by
    ``upload_file(source_url=...)``, and by ``retry_file_processing`` for a file given as a link,
    when too many files given as links are still on their way: retry once one of them has arrived.
    """


class TooManyActiveSessionsError(VidNavigatorError):
    """Raised when a LIVE transcription or a LIVE watch cannot start (HTTP 429,
    ``too_many_active_sessions``): the organization already transcribes, or already watches, as
    many LIVEs at once (TikTok and YouTube together) as its own limit allows. The two are
    counted apart.

    Not a :class:`RateLimitExceededError`: waiting and calling again does not help. Stop a
    session of the same kind (``stop_tiktok_live_transcription``, ``stop_tiktok_live_watch``
    and their YouTube twins) or wait for one to end, then start again.
    """


class LiveEndedError(VidNavigatorError):
    """Raised when a LIVE transcription or a LIVE watch is asked on a LIVE that is not on air
    (HTTP 409, ``live_ended``): it has ended, or the streamer is offline; on YouTube, the live has ended or not started yet,
    or the video is not a live. Nothing was started."""


class PaymentRequiredError(VidNavigatorError):
    """Raised on HTTP 402. Catch it for any 402, or one of its subclasses to know which:
    :class:`InsufficientCreditsError` (not enough credits) or
    :class:`StorageQuotaExceededError` (the storage of the plan is full)."""


class InsufficientCreditsError(PaymentRequiredError):
    """Raised when the account does not have enough credits: HTTP 402 ``insufficient_credits``.

    Raised at job submit time (no task is created) and by ``result()`` or a blocking call
    when a job runs out of credits. A ``PaymentRequiredError``, so code that catches that
    one keeps working."""


class GeoRestrictedError(VidNavigatorError):
    """Raised when content is not available in the user's region (HTTP 451)."""


class StorageQuotaExceededError(PaymentRequiredError):
    """Raised when the storage of the plan is full: HTTP 402 ``storage_quota_exceeded`` on ``upload_file``.

    A ``PaymentRequiredError``, so code that catches that one keeps working (413 is still mapped here too)."""


class ScenesNotAvailableError(VidNavigatorError):
    """Raised on HTTP 409 when ``include_scenes=True`` is asked on a file that has no scenes to read.

    ``scenes_status`` says where the scene analysis of the file stands:

    - ``"none"``: never asked for. Start it with ``watch_file(file_id)``,
      or upload with ``include_scenes=True``.
    - ``"processing"``: it is running. Call again once ``get_file`` reports
      ``file_info.scenes_status == "completed"``.
    - ``"failed"``: the file has no picture to read (an audio file, for example);
      ``payload["scenes_error"]`` says why.
    """

    @property
    def scenes_status(self) -> Optional[str]:
        status = (self.payload or {}).get("scenes_status")
        return status if isinstance(status, str) else None


class SystemOverloadError(VidNavigatorError):
    """Raised when the API is temporarily overloaded or returns HTTP 503."""

    def __init__(
        self,
        message: str = "",
        *,
        retry_after_seconds: Optional[int] = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(message, **kwargs)
        self.retry_after_seconds = retry_after_seconds


class ServerError(VidNavigatorError):
    """Raised on 5xx server errors (excluding overload mapped to SystemOverloadError)."""


class TaskTimeoutError(VidNavigatorError):
    """Raised when a blocking call stops waiting for a job that has not finished.

    The job keeps running server-side and its result stays readable for 1 hour
    after it finishes. ``task_id`` identifies it; ``job`` is a ready-to-use
    :class:`~vidnavigator.Job` handle, so ``exc.job.result()`` resumes waiting.
    """

    def __init__(self, message: str, *, task_id: str, job: Any = None) -> None:
        super().__init__(message)
        self.task_id = task_id
        self.job = job


class WebhookSignatureError(VidNavigatorError):
    """Raised when a webhook delivery fails signature or timestamp verification."""


_STATUS_EXCEPTIONS = {
    400: BadRequestError,
    401: AuthenticationError,
    402: PaymentRequiredError,
    403: AccessDeniedError,
    404: NotFoundError,
    413: StorageQuotaExceededError,
    429: RateLimitExceededError,
    451: GeoRestrictedError,
}

_ERROR_CODE_EXCEPTIONS = {
    "insufficient_credits": InsufficientCreditsError,
    "insufficient_credits_video_search": InsufficientCreditsError,
    "too_many_active_jobs": TooManyActiveJobsError,
    "too_many_active_sessions": TooManyActiveSessionsError,
    "live_ended": LiveEndedError,
    "scenes_not_available": ScenesNotAvailableError,
    "storage_quota_exceeded": StorageQuotaExceededError,
}


def error_from_response(
    status_code: Optional[int],
    payload: Optional[Dict[str, Any]] = None,
    *,
    reason: Optional[str] = None,
) -> VidNavigatorError:
    """Build the exception matching an API error status and body.

    Used both for HTTP error responses and for the ``error`` object of failed
    async jobs, so the same ``except`` clauses work for sync and async calls.
    """
    payload = payload or {}
    message = payload.get("message") or reason or ""
    error_code = payload.get("error_code") or payload.get("error")
    if not isinstance(error_code, str):
        error_code = None
    kwargs: Dict[str, Any] = {
        "status_code": status_code,
        "error_code": error_code,
        "docs_url": payload.get("docs_url"),
        "payload": payload,
    }

    exc_cls = _ERROR_CODE_EXCEPTIONS.get(error_code or "")
    if exc_cls is not None:
        return exc_cls(message, **kwargs)
    if status_code in _STATUS_EXCEPTIONS:
        return _STATUS_EXCEPTIONS[status_code](message, **kwargs)
    if status_code == 503:
        retry_int = None
        raw_retry = payload.get("retry_after_seconds")
        if raw_retry is not None:
            try:
                retry_int = int(raw_retry)
            except (TypeError, ValueError):
                retry_int = None
        return SystemOverloadError(message, retry_after_seconds=retry_int, **kwargs)
    if status_code is not None and status_code >= 500:
        return ServerError(message, **kwargs)
    return VidNavigatorError(f"Unexpected response ({status_code}): {message}", **kwargs)
