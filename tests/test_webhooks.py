"""Unit tests for webhook signature verification and event parsing."""

import hashlib
import hmac
import json

import pytest

from vidnavigator import (
    WebhookSignatureError,
    construct_webhook_event,
    verify_webhook_signature,
)
from vidnavigator.webhooks import compute_webhook_signature

SECRET = "whsec_test"
NOW = 1_790_000_000

EVENT = {
    "id": "evt_9f2c1b4e8a7d4c1e9b3a5f6d7c8e9a0b",
    "type": "transcribe.completed",
    "created_at": "2026-09-25T15:41:13Z",
    "api_version": "1.0.0",
    "data": {
        "task_id": "task_1",
        "task_status": "completed",
        "job_type": "transcribe",
        "check_status_url": "/v1/transcribe/task_1",
        "result": {"video_info": {"title": "T"}, "transcript": "hello"},
        "result_truncated": False,
    },
}
BODY = json.dumps(EVENT).encode("utf-8")


def _header(body=BODY, secret=SECRET, ts=NOW):
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


def test_compute_signature_matches_spec():
    expected = hmac.new(SECRET.encode(), f"{NOW}.".encode() + BODY, hashlib.sha256).hexdigest()
    assert compute_webhook_signature(BODY, SECRET, NOW) == expected
    assert compute_webhook_signature(BODY.decode(), SECRET, NOW) == expected


def test_verify_valid_signature_bytes_and_str():
    verify_webhook_signature(BODY, _header(), SECRET, now=NOW)
    verify_webhook_signature(BODY.decode("utf-8"), _header(), SECRET, now=NOW + 10)


def test_verify_accepts_any_matching_v1():
    good = _header().split("v1=")[1]
    header = f"t={NOW},v1={'0' * 64},v1={good}"
    verify_webhook_signature(BODY, header, SECRET, now=NOW)


def test_verify_tolerates_whitespace_in_header():
    ts, v1 = _header().split(",")
    verify_webhook_signature(BODY, f" {ts} , {v1} ", SECRET, now=NOW)


@pytest.mark.parametrize(
    "header",
    [None, "", "garbage", f"t={NOW}", "v1=abc", f"t=notanint,v1=abc"],
    ids=["none", "empty", "garbage", "no-v1", "no-t", "bad-t"],
)
def test_verify_rejects_missing_or_malformed_header(header):
    with pytest.raises(WebhookSignatureError):
        verify_webhook_signature(BODY, header, SECRET, now=NOW)


def test_verify_rejects_wrong_secret():
    with pytest.raises(WebhookSignatureError, match="does not match"):
        verify_webhook_signature(BODY, _header(secret="other"), SECRET, now=NOW)


def test_verify_rejects_tampered_body():
    with pytest.raises(WebhookSignatureError, match="does not match"):
        verify_webhook_signature(BODY + b" ", _header(), SECRET, now=NOW)


def test_verify_rejects_stale_and_future_timestamps():
    with pytest.raises(WebhookSignatureError, match="tolerance"):
        verify_webhook_signature(BODY, _header(), SECRET, now=NOW + 301)
    with pytest.raises(WebhookSignatureError, match="tolerance"):
        verify_webhook_signature(BODY, _header(), SECRET, now=NOW - 301)


def test_verify_custom_or_disabled_tolerance():
    verify_webhook_signature(BODY, _header(), SECRET, now=NOW + 3000, tolerance_seconds=3600)
    verify_webhook_signature(BODY, _header(), SECRET, now=NOW + 10 ** 6, tolerance_seconds=None)


def test_construct_webhook_event_parses_completed_event():
    event = construct_webhook_event(BODY, _header(), SECRET, now=NOW)
    assert event.id.startswith("evt_")
    assert event.type == "transcribe.completed"
    assert event.api_version == "1.0.0"
    assert event.data.task_id == "task_1"
    assert event.data.task_status == "completed"
    assert event.data.result["transcript"] == "hello"
    assert event.data.result_truncated is False


def test_construct_webhook_event_failed_and_tiktok_events():
    failed = {
        "id": "evt_1",
        "type": "extract_video.failed",
        "data": {
            "task_id": "t",
            "task_status": "failed",
            "error": {"error": "video_too_long", "message": "x", "http_status": 400},
        },
    }
    body = json.dumps(failed).encode()
    event = construct_webhook_event(body, _header(body), SECRET, now=NOW)
    assert event.data.error.error == "video_too_long"
    assert event.data.result is None

    tiktok = {
        "id": "evt_2",
        "type": "tiktok_search.completed",
        "data": {
            "task_id": "s1",
            "task_status": "completed",
            "result": {"stats": {"results_count": 42}, "download_url_available": True},
        },
    }
    body = json.dumps(tiktok).encode()
    event = construct_webhook_event(body, _header(body), SECRET, now=NOW)
    assert event.data.result["stats"] == {"results_count": 42}
    assert event.data.result["download_url_available"] is True


def test_construct_webhook_event_live_transcription_segments():
    from datetime import datetime, timezone

    from vidnavigator.models import LiveTranscriptionWebhookEvent, LiveTranscriptSegment, WebhookEvent

    delivery = {
        "id": "evt_3",
        "type": "tiktok_live_transcribe.segments",
        "created_at": "2026-12-03T11:20:05.100Z",
        "api_version": "1.0.0",
        "data": {
            "session_id": "3f0c1c1e-7a52-4d0e-9a3b-0d2f8c1b7e55",
            "segments": [
                {"seq": 57, "start": 103.29, "end": 104.88, "text": "I'm from Gambia.", "language": "en",
                 "speaker": "A", "timestamp": "2026-12-03T11:20:03.290Z"},
                {"seq": 58, "start": 105.0, "end": 106.5, "text": "And you?", "language": "en",
                 "timestamp": "2026-12-03T11:20:05.000Z", "confidence": 0.9},
            ],
        },
    }
    body = json.dumps(delivery).encode()
    event = construct_webhook_event(body, _header(body), SECRET, now=NOW)
    # A WebhookEvent like the others, whose data is the session's sentences instead of a job.
    assert isinstance(event, LiveTranscriptionWebhookEvent) and isinstance(event, WebhookEvent)
    assert (event.id, event.type, event.api_version) == ("evt_3", "tiktok_live_transcribe.segments", "1.0.0")
    assert event.data.session_id == "3f0c1c1e-7a52-4d0e-9a3b-0d2f8c1b7e55"
    first, second = event.data.segments
    assert isinstance(first, LiveTranscriptSegment)
    assert (first.seq, first.start, first.end, first.text, first.speaker) == (57, 103.29, 104.88, "I'm from Gambia.", "A")
    assert first.timestamp == datetime(2026, 12, 3, 11, 20, 3, 290000, tzinfo=timezone.utc)
    assert (second.seq, second.speaker) == (58, None)
    assert event.data.status is None and event.data.end_reason is None and event.data.error is None


def test_construct_webhook_event_live_transcription_ended():
    from datetime import datetime, timezone

    from vidnavigator.models import LiveTranscriptionWebhookEvent

    def delivered(data):
        body = json.dumps({"id": "evt_4", "type": "tiktok_live_transcribe.ended", "data": data}).encode()
        return construct_webhook_event(body, _header(body), SECRET, now=NOW)

    ended = delivered({"session_id": "s1", "status": "ended", "end_reason": "live_ended", "error": None,
                       "duration_seconds": 3540.5, "segments_count": 812, "ended_at": "2026-12-03T12:17:21.000Z"})
    assert isinstance(ended, LiveTranscriptionWebhookEvent)
    assert (ended.data.session_id, ended.data.status, ended.data.end_reason) == ("s1", "ended", "live_ended")
    assert (ended.data.duration_seconds, ended.data.segments_count) == (3540.5, 812)
    assert ended.data.ended_at == datetime(2026, 12, 3, 12, 17, 21, tzinfo=timezone.utc)
    assert ended.data.error is None and ended.data.segments is None

    failed = delivered({"session_id": "s1", "status": "failed", "end_reason": None,
                        "error": {"code": "stream_unavailable", "message": "The sound of the LIVE could not be read."},
                        "duration_seconds": 12.0, "segments_count": 3, "ended_at": "2026-12-03T12:17:21.000Z"})
    assert (failed.data.status, failed.data.error.code) == ("failed", "stream_unavailable")
    assert failed.data.error.message == "The sound of the LIVE could not be read."


def test_job_events_are_not_live_transcription_events():
    from vidnavigator.models import LiveTranscriptionWebhookEvent, WebhookEvent
    from vidnavigator.webhooks import LIVE_TRANSCRIPTION_EVENT_TYPES

    event = construct_webhook_event(BODY, _header(), SECRET, now=NOW)
    assert type(event) is WebhookEvent and not isinstance(event, LiveTranscriptionWebhookEvent)
    assert LIVE_TRANSCRIPTION_EVENT_TYPES == (
        "tiktok_live_transcribe.segments", "tiktok_live_transcribe.ended",
        "youtube_live_transcribe.segments", "youtube_live_transcribe.ended",
    )


def test_construct_webhook_event_youtube_live_transcription():
    from datetime import datetime, timezone

    from vidnavigator.models import LiveTranscriptionWebhookEvent, LiveTranscriptSegment

    def delivered(event_type, data):
        body = json.dumps({"id": "evt_5", "type": event_type, "api_version": "1.0.0", "data": data}).encode()
        return construct_webhook_event(body, _header(body), SECRET, now=NOW)

    segments = delivered("youtube_live_transcribe.segments", {
        "session_id": "s1", "platform": "youtube",
        "segments": [{"seq": 1, "start": 0.4, "end": 2.1, "text": "Good evening.", "language": "en"}],
    })
    assert isinstance(segments, LiveTranscriptionWebhookEvent)
    assert (segments.type, segments.data.session_id, segments.data.platform) == (
        "youtube_live_transcribe.segments", "s1", "youtube")
    (sentence,) = segments.data.segments
    assert isinstance(sentence, LiveTranscriptSegment) and (sentence.seq, sentence.text) == (1, "Good evening.")

    ended = delivered("youtube_live_transcribe.ended", {
        "session_id": "s1", "platform": "youtube", "status": "ended", "end_reason": "live_ended", "error": None,
        "duration_seconds": 600.0, "segments_count": 120, "ended_at": "2026-12-07T12:17:21.000Z",
    })
    assert isinstance(ended, LiveTranscriptionWebhookEvent)
    assert (ended.data.platform, ended.data.status, ended.data.end_reason, ended.data.segments_count) == (
        "youtube", "ended", "live_ended", 120)
    assert ended.data.ended_at == datetime(2026, 12, 7, 12, 17, 21, tzinfo=timezone.utc)

    # TikTok's events carry their platform too.
    tiktok = delivered("tiktok_live_transcribe.segments", {"session_id": "s2", "platform": "tiktok", "segments": []})
    assert isinstance(tiktok, LiveTranscriptionWebhookEvent) and tiktok.data.platform == "tiktok"


def test_construct_webhook_event_verifies_before_parsing():
    with pytest.raises(WebhookSignatureError):
        construct_webhook_event(BODY, _header(secret="other"), SECRET, now=NOW)


def test_construct_webhook_event_rejects_non_json_body():
    body = b"not json"
    with pytest.raises(WebhookSignatureError, match="JSON"):
        construct_webhook_event(body, _header(body), SECRET, now=NOW)
