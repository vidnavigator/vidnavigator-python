"""Helpers for receiving VidNavigator webhook deliveries.

Each delivery is signed in the ``X-VidNavigator-Signature`` header as
``t=<unix_ts>,v1=<hex>``, where ``v1`` is ``HMAC-SHA256(secret, f"{t}.{raw_body}")``.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import List, Optional, Tuple, Union

from .exceptions import WebhookSignatureError
from . import models

SIGNATURE_HEADER = "X-VidNavigator-Signature"
DELIVERY_HEADER = "X-VidNavigator-Delivery"
EVENT_HEADER = "X-VidNavigator-Event"
TASK_ID_HEADER = "X-VidNavigator-Task-Id"

DEFAULT_TOLERANCE_SECONDS = 300

#: The event types of a LIVE transcription session's webhook, TikTok then YouTube: the final
#: sentences since the previous delivery, and the end of the session. Their ``data`` is not a job's.
LIVE_TRANSCRIPTION_EVENT_TYPES = (
    "tiktok_live_transcribe.segments",
    "tiktok_live_transcribe.ended",
    "youtube_live_transcribe.segments",
    "youtube_live_transcribe.ended",
)

#: The same for a LIVE watch session: the scenes since the previous delivery, and the end.
LIVE_WATCH_EVENT_TYPES = (
    "tiktok_live_watch.scenes",
    "tiktok_live_watch.ended",
    "youtube_live_watch.scenes",
    "youtube_live_watch.ended",
)


def _to_bytes(value: Union[str, bytes]) -> bytes:
    return value.encode("utf-8") if isinstance(value, str) else value


def _parse_signature_header(header: str) -> Tuple[Optional[int], List[str]]:
    timestamp: Optional[int] = None
    signatures: List[str] = []
    for part in header.split(","):
        key, sep, value = part.strip().partition("=")
        if not sep:
            continue
        if key == "t":
            try:
                timestamp = int(value)
            except ValueError:
                timestamp = None
        elif key == "v1":
            signatures.append(value)
    return timestamp, signatures


def compute_webhook_signature(payload: Union[str, bytes], secret: str, timestamp: int) -> str:
    """Return the hex ``v1`` signature for *payload* signed at *timestamp*."""
    signed = f"{timestamp}.".encode("utf-8") + _to_bytes(payload)
    return hmac.new(_to_bytes(secret), signed, hashlib.sha256).hexdigest()


def verify_webhook_signature(
    payload: Union[str, bytes],
    signature_header: Optional[str],
    secret: str,
    *,
    tolerance_seconds: Optional[int] = DEFAULT_TOLERANCE_SECONDS,
    now: Optional[float] = None,
) -> None:
    """Verify a webhook delivery, raising :class:`WebhookSignatureError` if it is invalid.

    Parameters
    ----------
    payload:
        The **raw** request body, exactly as received (do not re-serialize parsed JSON).
    signature_header:
        Value of the ``X-VidNavigator-Signature`` header.
    secret:
        Your webhook signing secret from Studio → API.
    tolerance_seconds:
        Reject deliveries whose timestamp is further than this from *now*
        (default 5 minutes). Pass ``None`` to skip the freshness check.
    """
    if not signature_header:
        raise WebhookSignatureError("Missing webhook signature header")
    timestamp, signatures = _parse_signature_header(signature_header)
    if timestamp is None or not signatures:
        raise WebhookSignatureError("Malformed webhook signature header")

    expected = compute_webhook_signature(payload, secret, timestamp)
    if not any(hmac.compare_digest(expected, sig) for sig in signatures):
        raise WebhookSignatureError("Webhook signature does not match")

    if tolerance_seconds is not None:
        current = time.time() if now is None else now
        if abs(current - timestamp) > tolerance_seconds:
            raise WebhookSignatureError("Webhook timestamp is outside the tolerance window")


def construct_webhook_event(
    payload: Union[str, bytes],
    signature_header: Optional[str],
    secret: str,
    *,
    tolerance_seconds: Optional[int] = DEFAULT_TOLERANCE_SECONDS,
    now: Optional[float] = None,
) -> models.WebhookEvent:
    """Verify a webhook delivery and parse it into a :class:`~vidnavigator.models.WebhookEvent`.

    The events of a LIVE transcription session (``tiktok_live_transcribe.segments``
    and ``tiktok_live_transcribe.ended``, or ``youtube_live_transcribe.*`` for a
    YouTube live) come back as a
    :class:`~vidnavigator.models.LiveTranscriptionWebhookEvent`, whose ``data``
    holds the ``session_id``, the ``platform`` and the sentences or the closing state.
    Those of a LIVE watch session (``tiktok_live_watch.scenes``, ``.ended`` and
    ``youtube_live_watch.*``) come back as a
    :class:`~vidnavigator.models.LiveWatchWebhookEvent`, with the scenes instead.
    """
    verify_webhook_signature(
        payload,
        signature_header,
        secret,
        tolerance_seconds=tolerance_seconds,
        now=now,
    )
    try:
        raw = json.loads(_to_bytes(payload).decode("utf-8"))
    except ValueError as exc:
        raise WebhookSignatureError(f"Webhook body is not valid JSON: {exc}") from exc
    event_cls = models.WebhookEvent
    event_type = raw.get("type") if isinstance(raw, dict) else None
    if event_type in LIVE_TRANSCRIPTION_EVENT_TYPES:
        event_cls = models.LiveTranscriptionWebhookEvent
    elif event_type in LIVE_WATCH_EVENT_TYPES:
        event_cls = models.LiveWatchWebhookEvent
    if hasattr(event_cls, "model_validate"):
        return event_cls.model_validate(raw)
    return event_cls.parse_obj(raw)
