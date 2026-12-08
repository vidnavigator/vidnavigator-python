"""VidNavigator Developer API Python client."""

__version__ = "4.1.0"

from .client import VidNavigatorClient
from .async_client import AsyncVidNavigatorClient
from .jobs import AsyncJob, Job
from .exceptions import (
    VidNavigatorError,
    AuthenticationError,
    AccessDeniedError,
    PaymentRequiredError,
    InsufficientCreditsError,
    NotFoundError,
    RateLimitExceededError,
    TooManyActiveJobsError,
    TooManyActiveSessionsError,
    LiveEndedError,
    BadRequestError,
    GeoRestrictedError,
    StorageQuotaExceededError,
    ScenesNotAvailableError,
    SystemOverloadError,
    ServerError,
    TaskTimeoutError,
    WebhookSignatureError,
)
from .webhooks import construct_webhook_event, verify_webhook_signature

__all__ = [
    "VidNavigatorClient",
    "AsyncVidNavigatorClient",
    "Job",
    "AsyncJob",
    "VidNavigatorError",
    "AuthenticationError",
    "AccessDeniedError",
    "PaymentRequiredError",
    "InsufficientCreditsError",
    "NotFoundError",
    "RateLimitExceededError",
    "TooManyActiveJobsError",
    "TooManyActiveSessionsError",
    "LiveEndedError",
    "BadRequestError",
    "GeoRestrictedError",
    "StorageQuotaExceededError",
    "ScenesNotAvailableError",
    "SystemOverloadError",
    "ServerError",
    "TaskTimeoutError",
    "WebhookSignatureError",
    "construct_webhook_event",
    "verify_webhook_signature",
]
