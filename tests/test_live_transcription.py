"""Unit tests for LIVE transcription, TikTok then YouTube: sessions, the event stream, polling.

Mocked HTTP, no API key needed. The two "real stream" tests talk to a small
server on 127.0.0.1 to read a real chunked stream that is cut and resumed.
"""

import asyncio
import contextlib
import json
import socket
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import httpx
import pytest
import requests

import vidnavigator
from vidnavigator import (
    AccessDeniedError,
    AsyncVidNavigatorClient,
    AuthenticationError,
    BadRequestError,
    InsufficientCreditsError,
    LiveEndedError,
    NotFoundError,
    RateLimitExceededError,
    ServerError,
    SystemOverloadError,
    TooManyActiveSessionsError,
    VidNavigatorClient,
    VidNavigatorError,
)
from vidnavigator import _core
from vidnavigator.client import USER_AGENT
from vidnavigator.models import (
    LiveTranscriptionEvent,
    LiveTranscriptionListResponse,
    LiveTranscriptionResponse,
    LiveTranscriptionSession,
    LiveTranscriptionStartResponse,
    LiveTranscriptionStopResponse,
    LiveTranscriptPartial,
    LiveTranscriptSegment,
)

from .helpers import (
    LIVE_SESSION_ID as SID,
    YOUTUBE_CHANNEL_ID,
    YOUTUBE_VIDEO_ID,
    live_page,
    live_segment,
    live_session,
    sse,
    youtube_live_session,
)

BASE = "https://api.test/v1"
OTHER = "9a1b2c3d-0000-4000-8000-000000000001"
EVENTS_PATH = "/tiktok/live/transcribe/events"


@pytest.fixture
def client():
    return VidNavigatorClient(api_key="test_key")


def run(coro):
    return asyncio.run(coro)


def started(session_id=SID):
    return {"status": "success", "data": {
        "session": live_session("starting", session_id=session_id),
        "events_url": f"/v1/tiktok/live/transcribe/events?session_id={session_id}",
        "check_status_url": f"/v1/tiktok/live/transcribe/{session_id}",
    }}


def api_error(code, message="No."):
    return {"status": "error", "error": code, "error_code": code, "message": message}


# ---------------------------------------------------------------------------
# Start, list, get, stop (sync client)
# ---------------------------------------------------------------------------

def test_start_by_room_id_sends_every_option_and_parses_the_session(client):
    with patch.object(client, "_request", return_value=started()) as req:
        resp = client.start_tiktok_live_transcription(
            7705498471838665494, language="en", max_duration_minutes=90, include_partials=True,
            include_speakers=True, webhook_url="https://example.com/hooks/vidnavigator",
        )
    assert isinstance(resp, LiveTranscriptionStartResponse)
    session = resp.data.session
    assert isinstance(session, LiveTranscriptionSession)
    assert (session.id, session.status, session.is_active, session.is_finished) == (SID, "starting", True, False)
    assert session.platform == "tiktok"
    assert (session.room.id, session.room.url) == ("7705498471838665494", "https://www.tiktok.com/@streamer/live")
    assert (session.room.author.unique_id, session.room.author.nickname) == ("streamer", "Streamer")
    assert session.created_at == datetime(2026, 12, 3, 11, 18, 20, tzinfo=timezone.utc)
    assert session.started_at is None and session.ended_at is None and session.error is None
    assert (session.max_duration_minutes, session.segments_count, session.duration_seconds) == (60, 57, 104.9)
    assert resp.data.events_url == f"/v1/tiktok/live/transcribe/events?session_id={SID}"
    assert resp.data.check_status_url == f"/v1/tiktok/live/transcribe/{SID}"
    req.assert_called_once_with(
        "POST", "/tiktok/live/transcribe",
        json_body={
            # The room id goes as a string: it has more digits than a JavaScript number holds.
            "room_id": "7705498471838665494", "language": "en", "max_duration_minutes": 90,
            "include_partials": True, "include_speakers": True,
            "webhook_url": "https://example.com/hooks/vidnavigator",
        },
        min_timeout=120.0,
    )


@pytest.mark.parametrize("target", [
    {"room_id": "7705498471838665494"},
    {"username": "@streamer"},
    {"url": "https://www.tiktok.com/@streamer/live"},
])
def test_start_sends_only_what_was_given(client, target):
    with patch.object(client, "_request", return_value=started()) as req:
        client.start_tiktok_live_transcription(**target)
    assert req.call_args[1]["json_body"] == target


def test_start_takes_the_target_positionally(client):
    with patch.object(client, "_request", return_value=started()) as req:
        client.start_tiktok_live_transcription(None, "streamer", include_partials=False)
    assert req.call_args[1]["json_body"] == {"username": "streamer", "include_partials": False}


def test_start_needs_exactly_one_target(client):
    with patch.object(client, "_request") as req:
        for kwargs in ({}, {"room_id": "1", "username": "a"},
                       {"username": "a", "url": "https://www.tiktok.com/@a/live"}):
            with pytest.raises(ValueError, match="exactly one"):
                client.start_tiktok_live_transcription(**kwargs)
    req.assert_not_called()


class Ok:
    """A plain `requests` answer with a JSON body."""

    reason = "OK"

    def __init__(self, payload, status_code=200):
        self.payload, self.status_code, self.ok = payload, status_code, status_code < 400

    def json(self):
        return self.payload


@pytest.mark.parametrize("status_code", [201, 200])
def test_a_new_session_and_a_running_one_are_both_a_success(client, status_code):
    # 201: started. 200: the organization already transcribes this room, the running session comes back.
    with patch.object(client.session, "request", return_value=Ok(started(), status_code)) as send:
        resp = client.start_tiktok_live_transcription(username="streamer")
    assert resp.data.session.id == SID
    assert send.call_args[0] == ("POST", "https://api.vidnavigator.com/v1/tiktok/live/transcribe")
    assert send.call_args[1]["timeout"] == 120.0  # the room is looked up first: up to two minutes


def test_list_sessions(client):
    raw = {"status": "success", "data": {"sessions": [live_session(), live_session("ended", session_id=OTHER)]}}
    with patch.object(client, "_request", return_value=raw) as req:
        active = client.list_tiktok_live_transcriptions()
        everything = client.list_tiktok_live_transcriptions("all")
    assert isinstance(active, LiveTranscriptionListResponse)
    assert [s.id for s in everything.data.sessions] == [SID, OTHER]
    ended = everything.data.sessions[1]
    assert (ended.status, ended.end_reason, ended.is_finished, ended.is_active) == ("ended", "stopped", True, False)
    assert ended.ended_at == datetime(2026, 12, 3, 11, 20, 10, tzinfo=timezone.utc)
    assert [c[0] for c in req.call_args_list] == [("GET", "/tiktok/live/transcribe")] * 2
    assert [c[1] for c in req.call_args_list] == [{"params": {"status": "active"}}, {"params": {"status": "all"}}]


def test_list_without_sessions(client):
    with patch.object(client, "_request", return_value={"status": "success", "data": {"sessions": []}}):
        assert client.list_tiktok_live_transcriptions().data.sessions == []


def test_get_session_page(client):
    raw = live_page([live_segment(58, speaker="A"), live_segment(59, language=None, timestamp=None)],
                    after_seq=57, has_more=True, partial={"text": "And then", "start": 61.2})
    with patch.object(client, "_request", return_value=raw) as req:
        resp = client.get_tiktok_live_transcription(SID, 57, 2)
    assert isinstance(resp, LiveTranscriptionResponse)
    first, second = resp.data.segments
    assert isinstance(first, LiveTranscriptSegment)
    assert (first.seq, first.start, first.end, first.text, first.language, first.speaker) == (
        58, 58.0, 58.5, "Sentence 58.", "en", "A")
    assert first.timestamp == datetime(2026, 12, 3, 11, 20, 3, 290000, tzinfo=timezone.utc)
    assert (second.language, second.speaker, second.timestamp) == (None, None, None)
    assert isinstance(resp.data.partial, LiveTranscriptPartial)
    assert (resp.data.partial.text, resp.data.partial.start) == ("And then", 61.2)
    page = resp.data.pagination
    assert (page.after_seq, page.next_after_seq, page.has_more) == (57, 59, True)
    assert resp.data.session.status == "listening"
    req.assert_called_once_with("GET", f"/tiktok/live/transcribe/{SID}", params={"after_seq": 57, "limit": 2})


def test_get_session_defaults(client):
    with patch.object(client, "_request", return_value=live_page([])) as req:
        resp = client.get_tiktok_live_transcription(SID)
    assert resp.data.segments == [] and resp.data.partial is None
    req.assert_called_once_with("GET", f"/tiktok/live/transcribe/{SID}", params={"after_seq": 0})


def test_stop_session(client):
    raw = {"status": "success", "data": {"session": live_session(stop_requested=True)}}
    with patch.object(client, "_request", return_value=raw) as req:
        resp = client.stop_tiktok_live_transcription(SID)
    assert isinstance(resp, LiveTranscriptionStopResponse)
    assert resp.data.session.stop_requested is True and resp.data.session.is_active
    req.assert_called_once_with("DELETE", f"/tiktok/live/transcribe/{SID}")


def test_get_and_stop_need_a_session_id(client):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match="session_id"):
            client.get_tiktok_live_transcription("")
        with pytest.raises(ValueError, match="session_id"):
            client.stop_tiktok_live_transcription(None)
    req.assert_not_called()


def test_a_failed_session_says_why(client):
    raw = live_page([], status="failed")
    raw["data"]["session"]["error"] = {"code": "stream_unavailable", "message": "The sound could not be read."}
    with patch.object(client, "_request", return_value=raw):
        session = client.get_tiktok_live_transcription(SID).data.session
    assert session.is_finished and not session.is_active
    assert (session.error.code, session.error.message) == ("stream_unavailable", "The sound could not be read.")


def test_fields_the_sdk_does_not_know_do_not_break_parsing(client):
    raw = live_page([live_segment(1, confidence=0.93, words=[{"w": "hi"}])])
    raw["data"]["session"].update(status="paused", region="eu", room={"id": "1", "viewers": 12, "author": None})
    raw["data"]["pagination"]["total"] = 1
    raw["data"]["stats"] = {"anything": True}
    raw["usage"] = {"total_credits": 0}
    with patch.object(client, "_request", return_value=raw):
        resp = client.get_tiktok_live_transcription(SID)
    assert resp.data.session.status == "paused"  # a status the SDK has never seen is kept as it is
    assert not resp.data.session.is_active and not resp.data.session.is_finished
    assert resp.data.session.room.author is None and resp.data.segments[0].text == "Sentence 1."


def test_a_session_with_nothing_but_an_id_parses(client):
    raw = {"status": "success", "data": {"session": {"id": SID}}}
    with patch.object(client, "_request", return_value=raw):
        resp = client.get_tiktok_live_transcription(SID)
    assert resp.data.session.id == SID and resp.data.session.room is None
    assert resp.data.segments == [] and resp.data.pagination is None


# ---------------------------------------------------------------------------
# Errors: every code of the endpoint, on both clients
# ---------------------------------------------------------------------------

ERRORS = [
    (400, "request_body_required", BadRequestError),
    (400, "invalid_parameter", BadRequestError),
    (401, "invalid_api_key", AuthenticationError),
    (402, "insufficient_credits", InsufficientCreditsError),
    (403, "access_denied", AccessDeniedError),
    (404, "live_not_found", NotFoundError),
    (404, "session_not_found", NotFoundError),
    (409, "live_ended", LiveEndedError),
    (429, "too_many_active_sessions", TooManyActiveSessionsError),
    (429, "rate_limit_exceeded", RateLimitExceededError),
    (502, "live_room_unavailable", ServerError),
    (503, "system_overload", SystemOverloadError),
    (503, "service_unavailable", SystemOverloadError),
]


@pytest.mark.parametrize("status_code, code, exc_cls", ERRORS)
def test_error_codes_sync(client, status_code, code, exc_cls):
    with patch.object(client.session, "request", return_value=Ok(api_error(code), status_code)):
        with pytest.raises(exc_cls) as exc_info:
            client.start_tiktok_live_transcription(username="streamer")
    assert type(exc_info.value) is exc_cls
    assert (exc_info.value.status_code, exc_info.value.error_code) == (status_code, code)
    assert exc_info.value.message == "No."


@pytest.mark.parametrize("status_code, code, exc_cls", ERRORS)
def test_error_codes_async(status_code, code, exc_cls):
    api = Api().on("POST", "/v1/tiktok/live/transcribe", (status_code, api_error(code)))

    async def go():
        async with make_client(api) as client:
            await client.start_tiktok_live_transcription(username="streamer")

    with pytest.raises(exc_cls) as exc_info:
        run(go())
    assert type(exc_info.value) is exc_cls
    assert (exc_info.value.status_code, exc_info.value.error_code) == (status_code, code)


def test_too_many_sessions_is_not_a_rate_limit(client):
    # Waiting and calling again does not help: a session has to end first. So code that
    # retries on RateLimitExceededError must not catch it.
    body = api_error("too_many_active_sessions", "Your organization already transcribes 3 LIVE rooms at once.")
    with patch.object(client.session, "request", return_value=Ok(body, 429)):
        with pytest.raises(TooManyActiveSessionsError) as exc_info:
            client.start_tiktok_live_transcription(room_id="1")
    assert not isinstance(exc_info.value, RateLimitExceededError)
    assert isinstance(exc_info.value, VidNavigatorError)
    assert "3 LIVE rooms" in str(exc_info.value)


def test_no_room_left_carries_retry_after_seconds(client):
    body = {**api_error("system_overload", "LIVE transcription is at full capacity right now."),
            "retry_after_seconds": 60, "charge_user": False}
    with patch.object(client.session, "request", return_value=Ok(body, 503)):
        with pytest.raises(SystemOverloadError) as exc_info:
            client.start_tiktok_live_transcription(room_id="1")
    assert exc_info.value.retry_after_seconds == 60 and exc_info.value.error_code == "system_overload"


def test_the_new_error_classes_are_exported():
    for name in ("LiveEndedError", "TooManyActiveSessionsError"):
        assert name in vidnavigator.__all__ and issubclass(getattr(vidnavigator, name), VidNavigatorError)


def test_get_stop_and_list_errors(client):
    with patch.object(client.session, "request", return_value=Ok(api_error("session_not_found"), 404)):
        for call in (lambda: client.get_tiktok_live_transcription(SID),
                     lambda: client.stop_tiktok_live_transcription(SID)):
            with pytest.raises(NotFoundError) as exc_info:
                call()
            assert exc_info.value.error_code == "session_not_found"
    with patch.object(client.session, "request", return_value=Ok(api_error("access_denied"), 403)):
        with pytest.raises(AccessDeniedError):
            client.list_tiktok_live_transcriptions()


# ---------------------------------------------------------------------------
# Server-Sent Events: the decoder
# ---------------------------------------------------------------------------

FINAL_1 = {"session_id": SID, **live_segment(1, speaker="A")}
STREAM = (
    b"retry: 3000\n\n"
    + sse("started", {"session_id": SID, "status": "listening", "started_at": "2026-12-03T11:18:21.250Z"}, 4820)
    + b": keep-alive\n\n"
    + sse("partial", {"session_id": SID, "text": "Sent", "start": 1.0})
    + sse("final", FINAL_1, 4821)
    + sse("ended", {"session_id": SID, "status": "ended", "end_reason": "stopped", "error": None,
                    "duration_seconds": 12.5, "segments_count": 1, "ended_at": "2026-12-03T11:20:10.000Z"}, 4822)
)


def decode(*chunks):
    decoder = _core.SSEDecoder()
    return [event for chunk in chunks for event in decoder.feed(chunk)], decoder


def test_decoder_reads_events_and_ignores_comments():
    events, decoder = decode(STREAM)
    assert [(e.event, e.id) for e in events] == [
        ("started", "4820"), ("partial", None), ("final", "4821"), ("ended", "4822")]
    assert json.loads(events[2].data) == FINAL_1
    assert decoder.retry == 3000  # `retry:` is no event: it only says how long to wait before connecting again


def test_decoder_gives_the_same_events_wherever_the_bytes_are_cut():
    whole, _ = decode(STREAM)
    for cut in range(1, len(STREAM)):
        assert decode(STREAM[:cut], STREAM[cut:])[0] == whole, cut


def test_decoder_gives_the_same_events_byte_by_byte():
    whole, _ = decode(STREAM)
    assert decode(*(STREAM[i:i + 1] for i in range(len(STREAM))))[0] == whole


@pytest.mark.parametrize("line_end", [b"\r\n", b"\r"])
def test_decoder_reads_crlf_and_cr_line_endings(line_end):
    other = STREAM.replace(b"\n", line_end) + b":\n"  # a last line, so that a final CR is not held back
    expected, _ = decode(STREAM)
    assert decode(other)[0] == expected
    for cut in range(1, len(other)):
        assert decode(other[:cut], other[cut:])[0] == expected, cut


def test_decoder_joins_the_lines_of_a_multi_line_data():
    events, _ = decode(b'event: final\nid: 7\ndata: {"session_id":"s",\ndata:  "seq": 3,\ndata:"text":"a b"}\n\n')
    assert len(events) == 1 and events[0].id == "7"
    assert events[0].data == '{"session_id":"s",\n "seq": 3,\n"text":"a b"}'
    assert json.loads(events[0].data) == {"session_id": "s", "seq": 3, "text": "a b"}


def test_decoder_details_of_the_format():
    events, _ = decode(
        b"\xef\xbb\xbf"                       # a byte order mark at the very start is skipped
        b"data: no event name\n\n"            # the default event name is "message"
        b"event: empty\n\n"                   # no data: nothing is dispatched, and the name is forgotten
        b"data\n\n"                           # a field without a colon has an empty value
        b"id: 5\nfoo: bar\ndata:x\n\n"        # unknown fields are ignored; the space after the colon is optional
        b"data: kept: with a colon\n\n"
        b"data: never ended"                  # no empty line: not an event
    )
    assert [tuple(e) for e in events] == [
        ("message", "no event name", None),
        ("message", "", None),
        ("message", "x", "5"),
        ("message", "kept: with a colon", None),
    ]


def test_decoder_keeps_the_last_id_even_when_it_comes_without_data():
    # The stream opens with the id it starts after, next to `retry`: no event, and still where to resume.
    decoder = _core.SSEDecoder()
    assert decoder.feed(b"retry: 3000\nid: 41\n\n") == [] and decoder.last_event_id == "41"
    assert [e.id for e in decoder.feed(sse("partial", {"text": "He"}))] == [None]
    assert decoder.last_event_id == "41"  # a partial has no id: the last one stands
    assert [e.id for e in decoder.feed(sse("final", {"seq": 1}, 42))] == ["42"] and decoder.last_event_id == "42"
    assert decoder.feed(b"id: 43\ndata: half") == [] and decoder.last_event_id == "42"  # not ended yet


def test_decoder_keeps_line_separators_that_json_does_not_escape():
    # U+2028 and U+0085 end a line for str.splitlines(), not in an event stream.
    text = "one\u2028two\u0085three"
    events, _ = decode(sse("final", {"session_id": SID, "seq": 1, "text": text}, 1))
    assert json.loads(events[0].data)["text"] == text


def test_decoder_reads_text_cut_inside_a_character():
    raw = sse("final", {"session_id": SID, "seq": 1, "text": "Ça va ? 你好 👋"}, 1)
    for cut in range(1, len(raw)):
        events, _ = decode(raw[:cut], raw[cut:])
        assert json.loads(events[0].data)["text"] == "Ça va ? 你好 👋", cut


# ---------------------------------------------------------------------------
# The event stream (sync client)
# ---------------------------------------------------------------------------

class FakeStream:
    """A streamed `requests` response: scripted chunks, then the end of the body or an error."""

    reason = "Mocked"
    text = ""

    def __init__(self, *chunks, error=None, status=200, body=None, content_type="text/event-stream"):
        self.status_code, self.ok = status, status < 400
        self.headers = {"Content-Type": content_type}
        self._chunks, self._error, self._body = chunks, error, body
        self.closed = False
        self.read = 0

    def iter_content(self, chunk_size=None):
        for chunk in self._chunks:
            self.read += 1
            yield chunk
        if self._error is not None:
            raise self._error

    def json(self):
        if self._body is None:
            raise ValueError("no JSON")
        return self._body

    def close(self):
        self.closed = True


def refused(status, code):
    return FakeStream(status=status, body=api_error(code), content_type="application/json")


# A stream that should have stopped and connects again and again fails at this many waits, instead of hanging.
MAX_WAITS = 50


@pytest.fixture
def sleeps():
    """The waits between two connections, none of them really waited."""
    waited = []

    def sleep(seconds):
        waited.append(seconds)
        assert len(waited) <= MAX_WAITS, "the stream connects again and again"

    with patch("vidnavigator.client.time.sleep", sleep):
        yield waited


def event(name, event_id, session_id=SID, **data):
    return sse(name, {"session_id": session_id, **data}, event_id)


def ended(event_id, session_id=SID):
    return event("ended", event_id, session_id, status="ended", end_reason="stopped", error=None,
                 duration_seconds=12.5, segments_count=1, ended_at="2026-12-03T11:20:10.000Z")


def final(event_id, seq, session_id=SID):
    return sse("final", {"session_id": session_id, **live_segment(seq)}, event_id)


def test_stream_yields_typed_events_and_ends_after_the_session_ended(client, sleeps):
    response = FakeStream(STREAM, b": keep-alive\n\n", final(4823, 2))
    with patch.object(client.session, "request", side_effect=[response]) as send:
        events = list(client.stream_tiktok_live_transcription_events(SID))

    assert all(isinstance(e, LiveTranscriptionEvent) for e in events)
    assert [(e.event, e.id, e.session_id) for e in events] == [
        ("started", 4820, SID), ("partial", None, SID), ("final", 4821, SID), ("ended", 4822, SID)]
    start, partial, sentence, end = events
    assert start.data == {"session_id": SID, "status": "listening", "started_at": "2026-12-03T11:18:21.250Z"}
    assert start.segment is None and start.partial is None
    assert isinstance(partial.partial, LiveTranscriptPartial)
    assert (partial.partial.text, partial.partial.start, partial.segment) == ("Sent", 1.0, None)
    assert isinstance(sentence.segment, LiveTranscriptSegment)
    assert (sentence.segment.seq, sentence.segment.text, sentence.segment.speaker) == (1, "Sentence 1.", "A")
    assert sentence.segment.timestamp == datetime(2026, 12, 3, 11, 20, 3, 290000, tzinfo=timezone.utc)
    assert sentence.data == FINAL_1 and sentence.partial is None
    assert (end.data["end_reason"], end.data["segments_count"], end.data["error"]) == ("stopped", 1, None)

    # One request, the stream's own: it stopped by itself, without reading what followed `ended`.
    send.assert_called_once()
    assert send.call_args[0] == ("GET", f"https://api.vidnavigator.com/v1{EVENTS_PATH}")
    kwargs = send.call_args[1]
    assert kwargs["params"] == {"session_id": SID}
    assert kwargs["headers"] == {"Accept": "text/event-stream", "Cache-Control": "no-cache"}
    assert kwargs["stream"] is True
    assert response.read == 1 and response.closed
    assert sleeps == []


@pytest.mark.parametrize("configured, expected", [(30, (30, 60.0)), (5, (5, 60.0)), (300, (300, 60.0)),
                                                  ((3, 10), (3, 60.0)), (None, (None, 60.0))])
def test_stream_read_timeout_outlasts_the_keep_alive(sleeps, configured, expected):
    # A comment line comes every 15 s: 60 s of silence is a dead connection, whatever the client's timeout.
    client = VidNavigatorClient(api_key="test_key", timeout=configured)
    with patch.object(client.session, "request", side_effect=[FakeStream(ended(1))]) as send:
        list(client.stream_tiktok_live_transcription_events(SID))
    assert send.call_args[1]["timeout"] == expected


def test_stream_sends_the_api_key_and_asks_for_an_event_stream(sleeps):
    # The session's own headers and the stream's, as `requests` merges them on the wire.
    client = VidNavigatorClient(api_key="test_key", base_url=BASE)
    seen = {}

    def send(request, **kwargs):
        seen.update(request.headers)
        seen["url"] = request.url
        raise requests.ConnectionError("stop here")

    with patch.object(client.session, "send", side_effect=send):
        with pytest.raises(VidNavigatorError, match="Request failed"):
            next(client.stream_tiktok_live_transcription_events(SID, after=0))
    assert seen["Accept"] == "text/event-stream"
    assert seen["X-API-Key"] == "test_key" and seen["User-Agent"] == USER_AGENT
    assert seen["url"] == f"{BASE}{EVENTS_PATH}?session_id={SID}&after=0"


def test_stream_resumes_with_last_event_id_when_the_connection_breaks(client, sleeps):
    broken = FakeStream(event("started", 10), final(11, 1), sse("partial", {"session_id": SID, "text": "Se"}),
                        error=requests.exceptions.ChunkedEncodingError("Connection broken: IncompleteRead"))
    resumed = FakeStream(final(12, 2), ended(13))
    with patch.object(client.session, "request", side_effect=[broken, resumed]) as send:
        events = list(client.stream_tiktok_live_transcription_events(SID, after=5))

    assert [(e.event, e.id) for e in events] == [
        ("started", 10), ("final", 11), ("partial", None), ("final", 12), ("ended", 13)]
    first, second = send.call_args_list
    assert first[1]["params"] == {"session_id": SID, "after": 5}
    assert "Last-Event-ID" not in first[1]["headers"]
    # A partial has no id: the stream resumes after the last final, and `after` is not sent again.
    assert second[1]["params"] == {"session_id": SID}
    assert second[1]["headers"]["Last-Event-ID"] == "11"
    assert second[1]["headers"]["Accept"] == "text/event-stream"
    assert broken.closed and resumed.closed
    assert sleeps == [1.0]


def test_stream_resumes_when_the_api_closes_the_connection(client, sleeps):
    # A deployment: the body just ends. The API asked for 3 s before the next connection (`retry:`).
    closed = FakeStream(b"retry: 3000\n\n", final(21, 1))
    with patch.object(client.session, "request", side_effect=[closed, FakeStream(ended(22))]) as send:
        events = list(client.stream_tiktok_live_transcription_events(SID))
    assert [e.id for e in events] == [21, 22]
    assert send.call_args_list[1][1]["headers"]["Last-Event-ID"] == "21"
    assert sleeps == [3.0]


def test_stream_resumes_after_a_silent_connection(client, sleeps):
    # No byte for 60 s, not even the keep-alive: `requests` raises the read timeout as a ConnectionError.
    silent = FakeStream(final(31, 1), error=requests.exceptions.ConnectionError("Read timed out."))
    with patch.object(client.session, "request", side_effect=[silent, FakeStream(ended(32))]) as send:
        events = list(client.stream_tiktok_live_transcription_events(SID))
    assert [e.id for e in events] == [31, 32]
    assert send.call_args_list[1][1]["headers"]["Last-Event-ID"] == "31"
    assert sleeps == [1.0]


def test_stream_cut_before_any_event_resumes_after_the_id_it_opened_with(client, sleeps):
    # The API starts the stream with the id it starts after: cut before any event, the next
    # connection asks for what followed that id, and not for "the events to come" once more.
    cut = FakeStream(b"retry: 3000\nid: 41\n\n", b": keep-alive\n\n",
                     error=requests.exceptions.ChunkedEncodingError("broken"))
    with patch.object(client.session, "request", side_effect=[cut, FakeStream(final(42, 1), ended(43))]) as send:
        events = list(client.stream_tiktok_live_transcription_events(SID))
    assert [(e.event, e.id) for e in events] == [("final", 42), ("ended", 43)]
    first, second = send.call_args_list
    assert first[1]["params"] == {"session_id": SID} and "Last-Event-ID" not in first[1]["headers"]
    assert second[1]["params"] == {"session_id": SID} and second[1]["headers"]["Last-Event-ID"] == "41"
    assert sleeps == [3.0]


def test_stream_read_from_zero_and_cut_resumes_from_zero_with_the_header(client, sleeps):
    cut = FakeStream(b"retry: 3000\nid: 0\n\n", error=requests.exceptions.ConnectionError("Read timed out."))
    with patch.object(client.session, "request", side_effect=[cut, FakeStream(ended(1))]) as send:
        list(client.stream_tiktok_live_transcription_events(SID, after=0))
    first, second = send.call_args_list
    assert first[1]["params"] == {"session_id": SID, "after": 0}
    assert second[1]["params"] == {"session_id": SID} and second[1]["headers"]["Last-Event-ID"] == "0"


def test_stream_of_a_session_already_over_ends_at_once(client, sleeps):
    # Asked without `after`, the API starts with that session's `ended` event: nothing more will come.
    over = FakeStream(b"retry: 3000\nid: 56\n\n", ended(57), b": keep-alive\n\n")
    with patch.object(client.session, "request", side_effect=[over]) as send:
        events = list(client.stream_tiktok_live_transcription_events(SID))
    assert [(e.event, e.id, e.data["end_reason"]) for e in events] == [("ended", 57, "stopped")]
    send.assert_called_once()
    assert over.closed and sleeps == []


def test_stream_without_an_id_yet_reconnects_as_it_first_connected(client, sleeps):
    # An API that does not say which id the stream starts after: nothing to resume from yet.
    nothing_yet = FakeStream(b": keep-alive\n\n", sse("partial", {"session_id": SID, "text": "He"}))
    with patch.object(client.session, "request", side_effect=[nothing_yet, FakeStream(ended(2))]) as send:
        list(client.stream_tiktok_live_transcription_events(SID, after=0))
    assert [c[1]["params"] for c in send.call_args_list] == [{"session_id": SID, "after": 0}] * 2
    assert all("Last-Event-ID" not in c[1]["headers"] for c in send.call_args_list)


def test_stream_waits_longer_after_each_failure_up_to_a_maximum(client, sleeps):
    down = requests.ConnectionError("connection refused")
    script = [FakeStream(final(1, 1))] + [down] * 4 + [refused(503, "service_unavailable")] * 3 + [
        FakeStream(final(2, 2)),          # back: the next wait starts short again
        down, FakeStream(ended(3))]
    with patch.object(client.session, "request", side_effect=script) as send:
        events = list(client.stream_tiktok_live_transcription_events(SID))
    assert [e.id for e in events] == [1, 2, 3]
    assert sleeps == [1.0, 2.0, 4.0, 8.0, 16.0, 30.0, 30.0, 30.0, 1.0, 2.0]
    assert [c[1]["headers"].get("Last-Event-ID") for c in send.call_args_list] == [None] + ["1"] * 8 + ["2"] * 2


def test_stream_waits_what_the_api_asked_then_longer(client, sleeps):
    down = requests.ConnectionError("connection refused")
    script = [FakeStream(b"retry: 3000\n\n", final(1, 1)), down, down, down, down, FakeStream(ended(2))]
    with patch.object(client.session, "request", side_effect=script):
        list(client.stream_tiktok_live_transcription_events(SID))
    assert sleeps == [3.0, 6.0, 12.0, 24.0, 30.0]


@pytest.mark.parametrize("status, code, exc_cls", [
    (401, "invalid_api_key", AuthenticationError),
    (403, "access_denied", AccessDeniedError),
    (404, "session_not_found", NotFoundError),
    (429, "rate_limit_exceeded", RateLimitExceededError),
    (400, "invalid_parameter", BadRequestError),
    (503, "service_unavailable", SystemOverloadError),
    (500, "internal_server_error", ServerError),
])
def test_stream_raises_at_connect_time_and_does_not_try_again(client, sleeps, status, code, exc_cls):
    response = refused(status, code)
    with patch.object(client.session, "request", side_effect=[response]) as send:
        with pytest.raises(exc_cls) as exc_info:
            next(client.stream_tiktok_live_transcription_events(SID))
    assert (exc_info.value.status_code, exc_info.value.error_code) == (status, code)
    send.assert_called_once()
    assert response.closed and sleeps == []


def test_stream_raises_when_the_first_connection_cannot_be_made(client, sleeps):
    with patch.object(client.session, "request", side_effect=[requests.ConnectionError("refused")]) as send:
        with pytest.raises(VidNavigatorError, match="Request failed"):
            next(client.stream_tiktok_live_transcription_events())
    send.assert_called_once()
    assert sleeps == []


@pytest.mark.parametrize("status, code, exc_cls", [
    (401, "invalid_api_key", AuthenticationError),
    (403, "access_denied", AccessDeniedError),
    (404, "session_not_found", NotFoundError),
    (429, "rate_limit_exceeded", RateLimitExceededError),
])
def test_stream_raises_a_refusal_met_while_reconnecting(client, sleeps, status, code, exc_cls):
    # The key was revoked, the session is no longer kept: trying again would never end.
    with patch.object(client.session, "request",
                      side_effect=[FakeStream(final(1, 1)), refused(status, code)]) as send:
        events = client.stream_tiktok_live_transcription_events(SID)
        assert next(events).id == 1
        with pytest.raises(exc_cls):
            next(events)
    assert send.call_count == 2 and sleeps == [1.0]


def test_stream_without_reconnect_ends_when_the_api_closes_and_raises_when_it_breaks(client, sleeps):
    with patch.object(client.session, "request", side_effect=[FakeStream(final(1, 1))]) as send:
        assert [e.id for e in client.stream_tiktok_live_transcription_events(SID, reconnect=False)] == [1]
    send.assert_called_once()

    broken = FakeStream(final(1, 1), error=requests.exceptions.ChunkedEncodingError("broken"))
    with patch.object(client.session, "request", side_effect=[broken]) as send:
        events = client.stream_tiktok_live_transcription_events(SID, reconnect=False)
        assert next(events).id == 1
        with pytest.raises(VidNavigatorError, match="Request failed"):
            next(events)
    send.assert_called_once()
    assert broken.closed and sleeps == []


def test_stream_of_every_session_goes_on_after_one_has_ended(client, sleeps):
    response = FakeStream(final(1, 1), ended(2), final(3, 1, OTHER), ended(4, OTHER), final(5, 1, "third"))
    with patch.object(client.session, "request", side_effect=[response, FakeStream(final(6, 2, "third"))]) as send:
        events = client.stream_tiktok_live_transcription_events()
        got = [next(events) for _ in range(6)]
        events.close()
    assert [(e.id, e.event, e.session_id) for e in got] == [
        (1, "final", SID), (2, "ended", SID), (3, "final", OTHER), (4, "ended", OTHER),
        (5, "final", "third"), (6, "final", "third")]
    assert send.call_args_list[0][1]["params"] == {}
    assert send.call_args_list[1][1]["headers"]["Last-Event-ID"] == "5"


def test_stream_for_one_session_ignores_the_end_of_another(client, sleeps):
    with patch.object(client.session, "request", side_effect=[FakeStream(ended(1, OTHER), final(2, 1), ended(3))]):
        events = list(client.stream_tiktok_live_transcription_events(SID))
    assert [(e.id, e.session_id) for e in events] == [(1, OTHER), (2, SID), (3, SID)]


def test_closing_the_generator_closes_the_connection(client, sleeps):
    response = FakeStream(final(1, 1), final(2, 2), final(3, 3))
    with patch.object(client.session, "request", side_effect=[response]) as send:
        events = client.stream_tiktok_live_transcription_events(SID)
        with contextlib.closing(events):
            assert next(events).id == 1
            assert not response.closed
    assert response.closed and response.read == 1
    send.assert_called_once()
    with pytest.raises(StopIteration):
        next(events)


def test_stream_passes_unknown_events_on_and_skips_what_is_not_json(client, sleeps):
    response = FakeStream(
        sse("viewers", {"session_id": SID, "count": 12}, 1),      # an event this SDK has never seen
        b"id: 2\nevent: final\ndata: not json\n\n",
        b"id: 3\nevent: final\ndata: [1, 2]\n\n",
        b"id: abc\nevent: final\ndata: {\"session_id\": \"" + SID.encode() + b"\", \"seq\": 4, \"extra\": true}\n\n",
        b"data: {\"hello\": 1}\n\n",
        ended(5),
    )
    with patch.object(client.session, "request", side_effect=[response]):
        events = list(client.stream_tiktok_live_transcription_events(SID))
    assert [(e.event, e.id, e.session_id) for e in events] == [
        ("viewers", 1, SID), ("final", None, SID), ("message", None, None), ("ended", 5, SID)]
    assert events[0].data == {"session_id": SID, "count": 12} and events[0].segment is None
    assert events[1].segment.seq == 4 and events[1].segment.text == ""
    assert events[2].data == {"hello": 1}


def test_stream_refuses_an_answer_that_is_not_an_event_stream(client, sleeps):
    page = FakeStream(b"<html>Welcome</html>", content_type="text/html; charset=utf-8")
    with patch.object(client.session, "request", side_effect=[page]) as send:
        with pytest.raises(VidNavigatorError, match="expected an event stream"):
            next(client.stream_tiktok_live_transcription_events(SID))
    send.assert_called_once()
    assert page.closed and sleeps == []


@pytest.mark.parametrize("after", [-1, "12", 1.5, True])
def test_stream_refuses_an_after_that_is_not_an_event_id(client, sleeps, after):
    with patch.object(client.session, "request") as send:
        with pytest.raises(ValueError, match="after"):
            next(client.stream_tiktok_live_transcription_events(SID, after=after))
    send.assert_not_called()


def test_stream_reads_a_chunked_answer_chunk_by_chunk_and_another_byte_by_byte():
    from vidnavigator.client import _stream_chunks

    class Raw:
        def __init__(self, chunked):
            self.chunked = chunked

    class Response:
        def __init__(self, chunked):
            self.raw = Raw(chunked)

        def iter_content(self, chunk_size):
            return iter([chunk_size])

    assert list(_stream_chunks(Response(True))) == [None]
    assert list(_stream_chunks(Response(False))) == [1]


# ---------------------------------------------------------------------------
# Polling until the session is over (sync client)
# ---------------------------------------------------------------------------

def test_iter_segments_pages_then_polls_until_the_session_is_over(client, sleeps):
    pages = [
        live_page([live_segment(1), live_segment(2)], has_more=True),               # more already: no wait
        live_page([live_segment(3)], after_seq=2),                                  # read up to now: wait
        live_page([], after_seq=3),                                                 # nothing new: wait
        live_page([live_segment(4), live_segment(5)], status="ended", after_seq=3, has_more=True),
        live_page([live_segment(6)], status="ended", after_seq=5),                  # over, all read: stop
    ]
    with patch.object(client, "_request", side_effect=pages) as req:
        segments = list(client.iter_tiktok_live_transcription_segments(SID, poll_interval=7))
    assert all(isinstance(s, LiveTranscriptSegment) for s in segments)
    assert [s.seq for s in segments] == [1, 2, 3, 4, 5, 6]
    assert [c[0] for c in req.call_args_list] == [("GET", f"/tiktok/live/transcribe/{SID}")] * 5
    assert [c[1]["params"] for c in req.call_args_list] == [
        {"after_seq": n, "limit": 500} for n in (0, 2, 3, 3, 5)]
    assert sleeps == [7, 7]


def test_iter_segments_starts_after_a_given_sentence_and_stops_on_a_failed_session(client, sleeps):
    with patch.object(client, "_request", return_value=live_page([], status="failed", after_seq=40)) as req:
        assert list(client.iter_tiktok_live_transcription_segments(SID, after_seq=40)) == []
    req.assert_called_once_with("GET", f"/tiktok/live/transcribe/{SID}", params={"after_seq": 40, "limit": 500})
    assert sleeps == []


def test_iter_segments_default_poll_interval(client, sleeps):
    pages = [live_page([live_segment(1)]), live_page([], status="ended", after_seq=1)]
    with patch.object(client, "_request", side_effect=pages):
        assert [s.seq for s in client.iter_tiktok_live_transcription_segments(SID)] == [1]
    assert sleeps == [2.0]


# ---------------------------------------------------------------------------
# The async client
# ---------------------------------------------------------------------------

class Api:
    """A scripted fake API for httpx: the answers of each (method, path) in order, every request recorded."""

    def __init__(self):
        self.routes = {}
        self.requests = []

    def on(self, method, path, *responses):
        self.routes.setdefault((method, path), []).extend(responses)
        return self

    def __call__(self, request):
        self.requests.append(request)
        queue = self.routes.get((request.method, request.url.path))
        if not queue:
            return httpx.Response(404, json=api_error("route_not_mocked"))
        item = queue.pop(0)  # each answer once: a call too many is a 404, not the last answer again
        if isinstance(item, Exception):
            raise item
        if isinstance(item, httpx.Response):
            return item
        status, body = item if isinstance(item, tuple) else (200, item)
        return httpx.Response(status, json=body)


def make_client(api, **kwargs):
    http = httpx.AsyncClient(transport=httpx.MockTransport(api))
    return AsyncVidNavigatorClient(api_key="test_key", base_url=BASE, http_client=http, **kwargs)


class Body(httpx.AsyncByteStream):
    """The body of a streamed answer: scripted chunks, then its end or an error."""

    def __init__(self, *chunks, error=None):
        self.chunks, self.error = chunks, error
        self.read = 0
        self.closed = False

    async def __aiter__(self):
        for chunk in self.chunks:
            self.read += 1
            yield chunk
        if self.error is not None:
            raise self.error

    async def aclose(self):
        self.closed = True


def event_stream(*chunks, error=None):
    return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=Body(*chunks, error=error))


@pytest.fixture
def async_sleeps():
    delays = []
    real_sleep = asyncio.sleep

    async def fake_sleep(seconds):
        if seconds:  # `sleep(0)` is the event loop's own way to yield, not a wait of the stream
            delays.append(seconds)
            assert len(delays) <= MAX_WAITS, "the stream connects again and again"
        await real_sleep(0)

    with patch("vidnavigator.async_client.asyncio.sleep", fake_sleep):
        yield delays


STREAM_PATH = f"/v1{EVENTS_PATH}"
SESSION_PATH = f"/v1/tiktok/live/transcribe/{SID}"


def test_async_start_list_get_stop():
    api = (Api()
           .on("POST", "/v1/tiktok/live/transcribe", (201, started()), (200, started()))
           .on("GET", "/v1/tiktok/live/transcribe", {"status": "success", "data": {"sessions": [live_session()]}})
           .on("GET", SESSION_PATH, live_page([live_segment(58)], after_seq=57))
           .on("DELETE", SESSION_PATH, {"status": "success", "data": {"session": live_session("ended")}}))

    async def go():
        async with make_client(api) as client:
            return (
                await client.start_tiktok_live_transcription(
                    url="https://www.tiktok.com/@streamer/live", language="fr", max_duration_minutes=30,
                    include_partials=True, include_speakers=False, webhook_url="https://example.com/hook"),
                await client.start_tiktok_live_transcription(7705498471838665494),
                await client.list_tiktok_live_transcriptions("all"),
                await client.get_tiktok_live_transcription(SID, 57, 100),
                await client.stop_tiktok_live_transcription(SID),
            )

    new, running, listed, page, stopped = run(go())
    assert isinstance(new, LiveTranscriptionStartResponse) and new.data.session.id == running.data.session.id == SID
    assert isinstance(listed, LiveTranscriptionListResponse) and listed.data.sessions[0].is_active
    assert isinstance(page, LiveTranscriptionResponse) and page.data.segments[0].seq == 58
    assert page.data.pagination.next_after_seq == 58
    assert isinstance(stopped, LiveTranscriptionStopResponse) and stopped.data.session.end_reason == "stopped"

    start, again, list_, get, stop = api.requests
    assert json.loads(start.content) == {
        "url": "https://www.tiktok.com/@streamer/live", "language": "fr", "max_duration_minutes": 30,
        "include_partials": True, "include_speakers": False, "webhook_url": "https://example.com/hook"}
    assert json.loads(again.content) == {"room_id": "7705498471838665494"}
    assert start.extensions["timeout"]["read"] == 120.0
    assert dict(list_.url.params) == {"status": "all"}
    assert dict(get.url.params) == {"after_seq": "57", "limit": "100"}
    assert (stop.method, stop.url.path) == ("DELETE", SESSION_PATH)
    assert start.headers["X-API-Key"] == "test_key"


def test_async_start_needs_exactly_one_target():
    api = Api()

    async def go():
        async with make_client(api) as client:
            await client.start_tiktok_live_transcription(room_id="1", username="a")

    with pytest.raises(ValueError, match="exactly one"):
        run(go())
    assert api.requests == []


def collect(api, session_id=SID, take=None, **kwargs):
    """Every event of the stream (or the first `take`), then the generator closed."""
    async def go():
        async with make_client(api) as client:
            events = client.stream_tiktok_live_transcription_events(session_id, **kwargs)
            got = []
            try:
                async for item in events:
                    got.append(item)
                    if take is not None and len(got) == take:
                        break
            finally:
                await events.aclose()
            return got

    return run(go())


def test_async_stream_yields_typed_events_and_ends_after_the_session_ended(async_sleeps):
    body = Body(STREAM, b": keep-alive\n\n", final(4823, 2))
    api = Api().on("GET", STREAM_PATH, httpx.Response(200, headers={"Content-Type": "text/event-stream"},
                                                      stream=body))
    events = collect(api)

    assert all(isinstance(e, LiveTranscriptionEvent) for e in events)
    assert [(e.event, e.id, e.session_id) for e in events] == [
        ("started", 4820, SID), ("partial", None, SID), ("final", 4821, SID), ("ended", 4822, SID)]
    assert events[1].partial.text == "Sent" and events[2].segment.text == "Sentence 1."
    assert events[2].segment.timestamp == datetime(2026, 12, 3, 11, 20, 3, 290000, tzinfo=timezone.utc)
    assert events[3].data["end_reason"] == "stopped"

    (request,) = api.requests
    assert (request.method, request.url.path) == ("GET", STREAM_PATH)
    assert dict(request.url.params) == {"session_id": SID}
    assert request.headers["Accept"] == "text/event-stream"
    assert request.headers["X-API-Key"] == "test_key" and request.headers["User-Agent"] == USER_AGENT
    assert "Last-Event-ID" not in request.headers
    # 60 s of silence is a dead connection (a comment line comes every 15 s); the rest is the client's timeout.
    assert request.extensions["timeout"] == {"connect": 30, "read": 60.0, "write": 30, "pool": 30}
    assert body.read == 1 and body.closed
    assert async_sleeps == []


def test_async_stream_cut_before_any_event_resumes_after_the_id_it_opened_with(async_sleeps):
    api = Api().on(
        "GET", STREAM_PATH,
        event_stream(b"retry: 3000\nid: 41\n\n", b": keep-alive\n\n", error=httpx.ReadError("reset")),
        event_stream(b"retry: 3000\nid: 41\n\n", final(42, 1), ended(43)),
    )
    events = collect(api)
    assert [(e.event, e.id) for e in events] == [("final", 42), ("ended", 43)]
    first, second = api.requests
    assert "Last-Event-ID" not in first.headers and second.headers["Last-Event-ID"] == "41"
    assert dict(first.url.params) == dict(second.url.params) == {"session_id": SID}
    assert async_sleeps == [3.0]


def test_async_stream_of_a_session_already_over_ends_at_once(async_sleeps):
    api = Api().on("GET", STREAM_PATH, event_stream(b"retry: 3000\nid: 56\n\n", ended(57), b": keep-alive\n\n"))
    events = collect(api)
    assert [(e.event, e.id) for e in events] == [("ended", 57)]
    assert len(api.requests) == 1 and async_sleeps == []


def test_async_stream_reads_events_cut_anywhere(async_sleeps):
    for cut in range(1, len(STREAM), 7):
        api = Api().on("GET", STREAM_PATH, event_stream(STREAM[:cut], STREAM[cut:]))
        assert [(e.event, e.id) for e in collect(api)] == [
            ("started", 4820), ("partial", None), ("final", 4821), ("ended", 4822)], cut


def test_async_stream_resumes_with_last_event_id(async_sleeps):
    api = Api().on(
        "GET", STREAM_PATH,
        event_stream(event("started", 10), final(11, 1), sse("partial", {"session_id": SID, "text": "Se"}),
                     error=httpx.RemoteProtocolError("peer closed connection without sending complete message body")),
        event_stream(b"retry: 3000\n\n", final(12, 2)),                  # then closed by the API: a deployment
        event_stream(final(13, 3), error=httpx.ReadTimeout("silent")),   # then nothing, not even the keep-alive
        event_stream(ended(14)),
    )
    events = collect(api, after=5)
    assert [(e.event, e.id) for e in events] == [
        ("started", 10), ("final", 11), ("partial", None), ("final", 12), ("final", 13), ("ended", 14)]
    first, *resumed = api.requests
    assert dict(first.url.params) == {"session_id": SID, "after": "5"} and "Last-Event-ID" not in first.headers
    assert [r.headers["Last-Event-ID"] for r in resumed] == ["11", "12", "13"]
    assert all(dict(r.url.params) == {"session_id": SID} for r in resumed)
    assert all(r.headers["Accept"] == "text/event-stream" for r in resumed)
    assert async_sleeps == [1.0, 3.0, 3.0]


def test_async_stream_waits_longer_after_each_failure_up_to_a_maximum(async_sleeps):
    down = httpx.ConnectError("connection refused")
    api = Api().on("GET", STREAM_PATH, event_stream(final(1, 1)), down, down, down, down,
                   (503, api_error("service_unavailable")), (502, api_error("bad_gateway")), down,
                   event_stream(final(2, 2)), down, event_stream(ended(3)))
    assert [e.id for e in collect(api)] == [1, 2, 3]
    assert async_sleeps == [1.0, 2.0, 4.0, 8.0, 16.0, 30.0, 30.0, 30.0, 1.0, 2.0]
    assert [r.headers.get("Last-Event-ID") for r in api.requests] == [None] + ["1"] * 8 + ["2"] * 2


@pytest.mark.parametrize("status, code, exc_cls", [
    (401, "invalid_api_key", AuthenticationError),
    (403, "access_denied", AccessDeniedError),
    (404, "session_not_found", NotFoundError),
    (429, "rate_limit_exceeded", RateLimitExceededError),
    (503, "service_unavailable", SystemOverloadError),
])
def test_async_stream_raises_at_connect_time_and_does_not_try_again(async_sleeps, status, code, exc_cls):
    api = Api().on("GET", STREAM_PATH, (status, api_error(code)))
    with pytest.raises(exc_cls) as exc_info:
        collect(api)
    assert (exc_info.value.status_code, exc_info.value.error_code) == (status, code)
    assert len(api.requests) == 1 and async_sleeps == []


def test_async_stream_raises_when_the_first_connection_cannot_be_made(async_sleeps):
    api = Api().on("GET", STREAM_PATH, httpx.ConnectError("refused"))
    with pytest.raises(VidNavigatorError, match="Request failed"):
        collect(api)
    assert len(api.requests) == 1 and async_sleeps == []


@pytest.mark.parametrize("status, code, exc_cls", [
    (401, "invalid_api_key", AuthenticationError),
    (404, "session_not_found", NotFoundError),
    (429, "rate_limit_exceeded", RateLimitExceededError),
])
def test_async_stream_raises_a_refusal_met_while_reconnecting(async_sleeps, status, code, exc_cls):
    api = Api().on("GET", STREAM_PATH, event_stream(final(1, 1)), (status, api_error(code)))
    with pytest.raises(exc_cls):
        collect(api)
    assert len(api.requests) == 2 and async_sleeps == [1.0]


def test_async_stream_without_reconnect(async_sleeps):
    api = Api().on("GET", STREAM_PATH, event_stream(final(1, 1)))
    assert [e.id for e in collect(api, reconnect=False)] == [1]
    assert len(api.requests) == 1

    api = Api().on("GET", STREAM_PATH, event_stream(final(1, 1), error=httpx.ReadError("reset")))
    with pytest.raises(VidNavigatorError, match="Request failed"):
        collect(api, reconnect=False)
    assert len(api.requests) == 1 and async_sleeps == []


def test_async_stream_of_every_session_goes_on_after_one_has_ended(async_sleeps):
    api = Api().on("GET", STREAM_PATH, event_stream(final(1, 1), ended(2), final(3, 1, OTHER)),
                   event_stream(final(4, 2, OTHER)))
    events = collect(api, session_id=None, take=4)
    assert [(e.id, e.session_id) for e in events] == [(1, SID), (2, SID), (3, OTHER), (4, OTHER)]
    assert dict(api.requests[0].url.params) == {}
    assert api.requests[1].headers["Last-Event-ID"] == "3"


def test_async_closing_the_generator_closes_the_connection(async_sleeps):
    body = Body(final(1, 1), final(2, 2), final(3, 3))
    api = Api().on("GET", STREAM_PATH, httpx.Response(200, headers={"Content-Type": "text/event-stream"},
                                                      stream=body))

    async def go():
        async with make_client(api) as client:
            events = client.stream_tiktok_live_transcription_events(SID)
            first = await events.__anext__()
            open_while_reading = not body.closed
            await events.aclose()
            with pytest.raises(StopAsyncIteration):
                await events.__anext__()
            return first, open_while_reading

    first, open_while_reading = run(go())
    assert first.id == 1 and open_while_reading
    assert body.closed and body.read == 1
    assert len(api.requests) == 1


def test_async_stream_refuses_an_answer_that_is_not_an_event_stream(async_sleeps):
    api = Api().on("GET", STREAM_PATH, httpx.Response(200, html="<html>Welcome</html>"))
    with pytest.raises(VidNavigatorError, match="expected an event stream"):
        collect(api)
    assert len(api.requests) == 1 and async_sleeps == []


def test_async_stream_keeps_the_parts_of_an_httpx_timeout(async_sleeps):
    api = Api().on("GET", STREAM_PATH, event_stream(ended(1)))
    collect_with = httpx.Timeout(5.0, connect=2.0)

    async def go():
        async with make_client(api, timeout=collect_with) as client:
            return [e async for e in client.stream_tiktok_live_transcription_events(SID)]

    assert [e.id for e in run(go())] == [1]
    assert api.requests[0].extensions["timeout"] == {"connect": 2.0, "read": 60.0, "write": 5.0, "pool": 5.0}


def test_async_iter_segments_pages_then_polls_until_the_session_is_over(async_sleeps):
    api = Api().on(
        "GET", SESSION_PATH,
        live_page([live_segment(1), live_segment(2)], has_more=True),
        live_page([live_segment(3)], after_seq=2),
        live_page([], after_seq=3),
        live_page([live_segment(4)], status="ended", after_seq=3),
    )

    async def go():
        async with make_client(api) as client:
            return [s async for s in client.iter_tiktok_live_transcription_segments(SID, poll_interval=7)]

    segments = run(go())
    assert [s.seq for s in segments] == [1, 2, 3, 4]
    assert [dict(r.url.params) for r in api.requests] == [
        {"after_seq": str(n), "limit": "500"} for n in (0, 2, 3, 3)]
    assert async_sleeps == [7, 7]


# ---------------------------------------------------------------------------
# A real stream: chunked, cut by the server, resumed (127.0.0.1, both clients)
# ---------------------------------------------------------------------------

class StreamServer:
    """A server on 127.0.0.1 that plays one scripted event-stream connection after the other.

    Each script is a list of steps: bytes to send as one HTTP chunk, ``"cut"`` to
    drop the connection in the middle of the body, ``"hold"`` to leave it open
    until the client goes away.
    """

    def __init__(self, *scripts):
        self.scripts = list(scripts)
        self.seen = []
        self.released = threading.Event()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_GET(self):
                outer.seen.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}})
                script = outer.scripts.pop(0)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Transfer-Encoding", "chunked")
                # Every script ends with the connection closed: said here, so that no client keeps it to use it again.
                self.send_header("Connection", "close")
                self.end_headers()
                for step in script:
                    if step == "cut":
                        self.connection.shutdown(socket.SHUT_RDWR)
                        self.close_connection = True
                        return
                    if step == "hold":
                        outer.released.wait(10)
                        self.close_connection = True
                        return
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(step), step))
                    self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
                self.close_connection = True

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.released.set()
        self.server.shutdown()
        self.server.server_close()


def real_stream_script():
    sentence = final(2, 1)
    return (
        # Cut before any event: only the id the stream starts after was received.
        [b"retry: 20\nid: 0\n\n", "cut"],
        # Cut in the middle of the body, and the second event cut between two chunks.
        [b"retry: 20\nid: 0\n\n", event("started", 1), sentence[:25], sentence[25:], "cut"],
        # Closed properly by the server, as a deployment does.
        [b": keep-alive\n\n", final(3, 2)],
        # The session ends; the server leaves the connection open: the client has to stop by itself.
        [sse("partial", {"session_id": SID, "text": "Sen", "start": 3.0}), final(4, 3), ended(5), "hold"],
    )


def check_real_stream(events, server):
    assert [(e.event, e.id) for e in events] == [
        ("started", 1), ("final", 2), ("final", 3), ("partial", None), ("final", 4), ("ended", 5)]
    assert [e.segment.seq for e in events if e.event == "final"] == [1, 2, 3]
    assert [r["path"] for r in server.seen] == [f"/v1{EVENTS_PATH}?session_id={SID}&after=0"] + [
        f"/v1{EVENTS_PATH}?session_id={SID}"] * 3
    assert [r["headers"].get("last-event-id") for r in server.seen] == [None, "0", "2", "3"]
    assert all(r["headers"]["accept"] == "text/event-stream" for r in server.seen)
    assert all(r["headers"]["x-api-key"] == "test_key" for r in server.seen)


def test_real_stream_cut_and_resumed_sync(sleeps):
    with StreamServer(*real_stream_script()) as server:
        with VidNavigatorClient(api_key="test_key", base_url=server.base_url) as client:
            client.session.trust_env = False  # 127.0.0.1 is reached directly, whatever the environment says
            events = list(client.stream_tiktok_live_transcription_events(SID, after=0))
        check_real_stream(events, server)
    assert sleeps == [0.02, 0.02, 0.02]  # what the server asked for with `retry: 20`


def test_real_stream_cut_and_resumed_async(async_sleeps):
    async def go(base_url):
        http = httpx.AsyncClient(trust_env=False)
        try:
            client = AsyncVidNavigatorClient(api_key="test_key", base_url=base_url, http_client=http)
            return [e async for e in client.stream_tiktok_live_transcription_events(SID, after=0)]
        finally:
            await http.aclose()

    with StreamServer(*real_stream_script()) as server:
        events = run(go(server.base_url))
        check_real_stream(events, server)
    assert async_sleeps == [0.02, 0.02, 0.02]


# ---------------------------------------------------------------------------
# YouTube LIVE transcription: the same sessions and events, on the /youtube/live/transcribe paths
# ---------------------------------------------------------------------------

YT_PATH = "/youtube/live/transcribe"
YT_EVENTS_PATH = f"{YT_PATH}/events"
YT_STREAM_PATH = f"/v1{YT_EVENTS_PATH}"
YT_SESSION_PATH = f"/v1{YT_PATH}/{SID}"
YT_WATCH_URL = f"https://www.youtube.com/watch?v={YOUTUBE_VIDEO_ID}"


def yt_started(session_id=SID):
    return {"status": "success", "data": {
        "session": youtube_live_session("starting", session_id=session_id),
        "events_url": f"/v1{YT_EVENTS_PATH}?session_id={session_id}",
        "check_status_url": f"/v1{YT_PATH}/{session_id}",
    }}


def yt_event(name, event_id, session_id=SID, **data):
    return sse(name, {"session_id": session_id, "platform": "youtube", **data}, event_id)


def yt_final(event_id, seq, session_id=SID):
    return sse("final", {"session_id": session_id, "platform": "youtube", **live_segment(seq)}, event_id)


def yt_ended(event_id, session_id=SID):
    return yt_event("ended", event_id, session_id, status="ended", end_reason="live_ended", error=None,
                    duration_seconds=3540.5, segments_count=2, ended_at="2026-12-07T12:17:21.000Z")


def test_youtube_start_by_video_id_sends_every_option_and_parses_the_session(client):
    with patch.object(client, "_request", return_value=yt_started()) as req:
        resp = client.start_youtube_live_transcription(
            video_id=YOUTUBE_VIDEO_ID, language="en", max_duration_minutes=240, include_partials=True,
            include_speakers=True, webhook_url="https://example.com/hooks/vidnavigator",
        )
    assert isinstance(resp, LiveTranscriptionStartResponse)
    session = resp.data.session
    assert isinstance(session, LiveTranscriptionSession)
    assert (session.id, session.platform, session.status, session.is_active) == (SID, "youtube", "starting", True)
    # The same `room` object: the live video, its channel as the author.
    assert (session.room.id, session.room.url, session.room.title) == (YOUTUBE_VIDEO_ID, YT_WATCH_URL, "Live news")
    assert (session.room.author.unique_id, session.room.author.nickname) == (YOUTUBE_CHANNEL_ID, "News Channel")
    assert resp.data.events_url == f"/v1/youtube/live/transcribe/events?session_id={SID}"
    assert resp.data.check_status_url == f"/v1/youtube/live/transcribe/{SID}"
    req.assert_called_once_with(
        "POST", "/youtube/live/transcribe",
        json_body={
            "video_id": YOUTUBE_VIDEO_ID, "language": "en", "max_duration_minutes": 240,
            "include_partials": True, "include_speakers": True,
            "webhook_url": "https://example.com/hooks/vidnavigator",
        },
        min_timeout=120.0,
    )


@pytest.mark.parametrize("target", [
    {"video_id": YOUTUBE_VIDEO_ID},
    {"url": f"https://youtu.be/{YOUTUBE_VIDEO_ID}"},
    {"url": "https://www.youtube.com/@newschannel/live"},
    {"channel": "@newschannel"},
    {"channel": YOUTUBE_CHANNEL_ID},
])
def test_youtube_start_sends_only_what_was_given(client, target):
    with patch.object(client, "_request", return_value=yt_started()) as req:
        client.start_youtube_live_transcription(**target)
    assert req.call_args[1]["json_body"] == target


@pytest.mark.parametrize("kwargs", [
    {},
    {"language": "en"},
    {"video_id": "", "url": None},
    {"video_id": YOUTUBE_VIDEO_ID, "url": YT_WATCH_URL},
    {"url": "https://www.youtube.com/@newschannel", "channel": "@newschannel"},
    {"video_id": YOUTUBE_VIDEO_ID, "channel": "@newschannel"},
    {"video_id": YOUTUBE_VIDEO_ID, "url": YT_WATCH_URL, "channel": "@newschannel"},
])
def test_youtube_start_needs_exactly_one_of_video_id_url_or_channel(client, kwargs):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match="Pass exactly one of video_id, url or channel"):
            client.start_youtube_live_transcription(**kwargs)
    req.assert_not_called()


def test_youtube_start_takes_its_target_by_name_only(client):
    with patch.object(client, "_request") as req:
        with pytest.raises(TypeError):
            client.start_youtube_live_transcription(YOUTUBE_VIDEO_ID)
    req.assert_not_called()


def test_tiktok_targets_keep_their_own_message(client):
    # The check is shared between the platforms; each names its own arguments.
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match="Pass exactly one of room_id, username or url"):
            client.start_tiktok_live_transcription()
        with pytest.raises(ValueError, match="Pass exactly one of room_id, username or url"):
            client.get_tiktok_live_room(room_id="1", url="https://www.tiktok.com/@a/live")
    req.assert_not_called()


@pytest.mark.parametrize("status_code", [201, 200])
def test_youtube_start_over_http_waits_for_the_lookup(client, status_code):
    # 201: started. 200: the organization already transcribes this live, the running session comes back.
    with patch.object(client.session, "request", return_value=Ok(yt_started(), status_code)) as send:
        resp = client.start_youtube_live_transcription(channel="@newschannel")
    assert (resp.data.session.id, resp.data.session.platform) == (SID, "youtube")
    assert send.call_args[0] == ("POST", "https://api.vidnavigator.com/v1/youtube/live/transcribe")
    assert send.call_args[1]["json"] == {"channel": "@newschannel"}
    assert send.call_args[1]["timeout"] == 120.0  # the live is looked up first: up to two minutes


def test_youtube_list_get_and_stop_use_the_youtube_paths(client):
    listed = {"status": "success", "data": {"sessions": [
        youtube_live_session(), youtube_live_session("ended", session_id=OTHER)]}}
    page = live_page([live_segment(58, speaker="A")], after_seq=57, has_more=True,
                     partial={"text": "And then", "start": 61.2}, session=youtube_live_session)
    stopped = {"status": "success", "data": {"session": youtube_live_session(stop_requested=True)}}
    answers = [listed, listed, page, live_page([], session=youtube_live_session), stopped]
    with patch.object(client, "_request", side_effect=answers) as req:
        active = client.list_youtube_live_transcriptions()
        everything = client.list_youtube_live_transcriptions("all")
        resp = client.get_youtube_live_transcription(SID, 57, 2)
        client.get_youtube_live_transcription(SID)
        stop = client.stop_youtube_live_transcription(SID)

    assert isinstance(active, LiveTranscriptionListResponse)
    assert [(s.id, s.platform) for s in everything.data.sessions] == [(SID, "youtube"), (OTHER, "youtube")]
    assert everything.data.sessions[1].is_finished
    assert isinstance(resp, LiveTranscriptionResponse) and resp.data.session.platform == "youtube"
    assert (resp.data.segments[0].seq, resp.data.segments[0].speaker, resp.data.partial.text) == (58, "A", "And then")
    assert (resp.data.pagination.next_after_seq, resp.data.pagination.has_more) == (58, True)
    assert isinstance(stop, LiveTranscriptionStopResponse) and stop.data.session.stop_requested is True
    assert [(c[0], c[1]) for c in req.call_args_list] == [
        (("GET", "/youtube/live/transcribe"), {"params": {"status": "active"}}),
        (("GET", "/youtube/live/transcribe"), {"params": {"status": "all"}}),
        (("GET", f"/youtube/live/transcribe/{SID}"), {"params": {"after_seq": 57, "limit": 2}}),
        (("GET", f"/youtube/live/transcribe/{SID}"), {"params": {"after_seq": 0}}),
        (("DELETE", f"/youtube/live/transcribe/{SID}"), {}),
    ]


def test_youtube_get_and_stop_need_a_session_id(client):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match="session_id"):
            client.get_youtube_live_transcription("")
        with pytest.raises(ValueError, match="session_id"):
            client.stop_youtube_live_transcription(None)
    req.assert_not_called()


# The codes of `POST /youtube/live/transcribe` in the spec, and the 400 codes the API names.
YOUTUBE_ERRORS = [
    (400, "invalid_video_id", BadRequestError),
    (400, "invalid_url", BadRequestError),
    (400, "invalid_channel", BadRequestError),
    (401, "invalid_api_key", AuthenticationError),
    (402, "insufficient_credits", InsufficientCreditsError),
    (403, "access_denied", AccessDeniedError),
    (403, "insufficient_scope", AccessDeniedError),
    (404, "live_not_found", NotFoundError),
    (409, "live_ended", LiveEndedError),
    (429, "too_many_active_sessions", TooManyActiveSessionsError),
    (429, "rate_limit_exceeded", RateLimitExceededError),
    (500, "internal_error", ServerError),
    (502, "live_unavailable", ServerError),
    (503, "system_overload", SystemOverloadError),
    (503, "service_unavailable", SystemOverloadError),
]


@pytest.mark.parametrize("status_code, code, exc_cls", YOUTUBE_ERRORS)
def test_youtube_error_codes_sync(client, status_code, code, exc_cls):
    with patch.object(client.session, "request", return_value=Ok(api_error(code), status_code)):
        with pytest.raises(exc_cls) as exc_info:
            client.start_youtube_live_transcription(video_id=YOUTUBE_VIDEO_ID)
    assert type(exc_info.value) is exc_cls
    assert (exc_info.value.status_code, exc_info.value.error_code) == (status_code, code)
    assert exc_info.value.message == "No."


@pytest.mark.parametrize("status_code, code, exc_cls", YOUTUBE_ERRORS)
def test_youtube_error_codes_async(status_code, code, exc_cls):
    api = Api().on("POST", f"/v1{YT_PATH}", (status_code, api_error(code)))

    async def go():
        async with make_client(api) as client:
            await client.start_youtube_live_transcription(video_id=YOUTUBE_VIDEO_ID)

    with pytest.raises(exc_cls) as exc_info:
        run(go())
    assert type(exc_info.value) is exc_cls
    assert (exc_info.value.status_code, exc_info.value.error_code) == (status_code, code)


def test_youtube_session_errors(client):
    # A TikTok session asked on the YouTube paths is unknown there, like any other id.
    with patch.object(client.session, "request", return_value=Ok(api_error("session_not_found"), 404)):
        for ask in (lambda: client.get_youtube_live_transcription(SID),
                    lambda: client.stop_youtube_live_transcription(SID)):
            with pytest.raises(NotFoundError) as exc_info:
                ask()
            assert exc_info.value.error_code == "session_not_found"
    with patch.object(client.session, "request", return_value=Ok(api_error("access_denied"), 403)):
        with pytest.raises(AccessDeniedError):
            client.list_youtube_live_transcriptions()


def test_youtube_stream_reads_the_youtube_path_and_says_the_platform(client, sleeps):
    response = FakeStream(
        b"retry: 3000\nid: 4819\n\n",
        yt_event("started", 4820, status="listening", started_at="2026-12-07T11:18:21.250Z"),
        sse("partial", {"session_id": SID, "platform": "youtube", "text": "Breaking", "start": 1.0}),
        yt_final(4821, 1),
        yt_ended(4822),
        yt_final(4823, 2),
    )
    with patch.object(client.session, "request", side_effect=[response]) as send:
        events = list(client.stream_youtube_live_transcription_events(SID))

    assert all(isinstance(e, LiveTranscriptionEvent) for e in events)
    assert [(e.event, e.id, e.session_id, e.platform) for e in events] == [
        ("started", 4820, SID, "youtube"), ("partial", None, SID, "youtube"),
        ("final", 4821, SID, "youtube"), ("ended", 4822, SID, "youtube")]
    assert events[1].partial.text == "Breaking"
    assert (events[2].segment.seq, events[2].segment.text) == (1, "Sentence 1.")
    assert events[3].data["end_reason"] == "live_ended"
    send.assert_called_once()
    assert send.call_args[0] == ("GET", "https://api.vidnavigator.com/v1/youtube/live/transcribe/events")
    kwargs = send.call_args[1]
    assert kwargs["params"] == {"session_id": SID}
    assert kwargs["headers"] == {"Accept": "text/event-stream", "Cache-Control": "no-cache"}
    assert kwargs["stream"] is True and kwargs["timeout"] == (30, 60.0)
    assert response.closed and sleeps == []


def test_youtube_stream_resumes_over_ids_that_skip_numbers(client, sleeps):
    # Event ids are numbered per organization, TikTok and YouTube together: the YouTube stream
    # skips the ids of TikTok events, and resumes after the last id it received all the same.
    broken = FakeStream(yt_final(10, 1), error=requests.exceptions.ChunkedEncodingError("Connection broken"))
    resumed = FakeStream(b"retry: 3000\n\n", yt_final(14, 2), yt_ended(17))
    with patch.object(client.session, "request", side_effect=[broken, resumed]) as send:
        events = list(client.stream_youtube_live_transcription_events(SID, after=0))

    assert [(e.event, e.id) for e in events] == [("final", 10), ("final", 14), ("ended", 17)]
    first, second = send.call_args_list
    assert first[0] == second[0] == ("GET", "https://api.vidnavigator.com/v1/youtube/live/transcribe/events")
    assert first[1]["params"] == {"session_id": SID, "after": 0} and "Last-Event-ID" not in first[1]["headers"]
    assert second[1]["params"] == {"session_id": SID} and second[1]["headers"]["Last-Event-ID"] == "10"
    assert broken.closed and resumed.closed
    assert sleeps == [1.0]


def test_youtube_stream_of_every_youtube_session(client, sleeps):
    response = FakeStream(yt_final(1, 1), yt_ended(2), yt_final(3, 1, OTHER), yt_final(4, 2, OTHER))
    with patch.object(client.session, "request", side_effect=[response]) as send:
        events = client.stream_youtube_live_transcription_events()
        with contextlib.closing(events):
            got = [next(events) for _ in range(3)]
            assert not response.closed
    assert [(e.id, e.session_id, e.platform) for e in got] == [
        (1, SID, "youtube"), (2, SID, "youtube"), (3, OTHER, "youtube")]
    assert send.call_args[1]["params"] == {}
    assert response.closed
    with pytest.raises(StopIteration):
        next(events)


@pytest.mark.parametrize("status, code, exc_cls", [
    (401, "invalid_api_key", AuthenticationError),
    (403, "insufficient_scope", AccessDeniedError),
    (404, "session_not_found", NotFoundError),
])
def test_youtube_stream_raises_at_connect_time_and_does_not_try_again(client, sleeps, status, code, exc_cls):
    with patch.object(client.session, "request", side_effect=[refused(status, code)]) as send:
        with pytest.raises(exc_cls) as exc_info:
            next(client.stream_youtube_live_transcription_events(SID))
    assert exc_info.value.error_code == code
    send.assert_called_once()
    assert sleeps == []


def test_youtube_stream_refuses_an_after_that_is_not_an_event_id(client, sleeps):
    with patch.object(client.session, "request") as send:
        with pytest.raises(ValueError, match="after"):
            next(client.stream_youtube_live_transcription_events(SID, after=-1))
    send.assert_not_called()


def test_tiktok_stream_events_say_their_platform(client, sleeps):
    response = FakeStream(
        sse("final", {"session_id": SID, "platform": "tiktok", **live_segment(1)}, 1),
        sse("final", {"session_id": SID, "platform": 5, **live_segment(2)}, 2),  # not a name: left out
        ended(3),                                                                  # no platform at all
    )
    with patch.object(client.session, "request", side_effect=[response]) as send:
        events = list(client.stream_tiktok_live_transcription_events(SID))
    assert [(e.id, e.platform) for e in events] == [(1, "tiktok"), (2, None), (3, None)]
    assert send.call_args[0] == ("GET", f"https://api.vidnavigator.com/v1{EVENTS_PATH}")


def test_youtube_iter_segments_polls_the_youtube_session_until_it_is_over(client, sleeps):
    pages = [
        live_page([live_segment(1), live_segment(2)], has_more=True, session=youtube_live_session),
        live_page([], after_seq=2, session=youtube_live_session),
        live_page([live_segment(3)], status="ended", after_seq=2, session=youtube_live_session),
    ]
    with patch.object(client, "_request", side_effect=pages) as req:
        segments = list(client.iter_youtube_live_transcription_segments(SID, poll_interval=5))
    assert all(isinstance(s, LiveTranscriptSegment) for s in segments)
    assert [s.seq for s in segments] == [1, 2, 3]
    assert [c[0] for c in req.call_args_list] == [("GET", f"/youtube/live/transcribe/{SID}")] * 3
    assert [c[1]["params"] for c in req.call_args_list] == [{"after_seq": n, "limit": 500} for n in (0, 2, 2)]
    assert sleeps == [5]


def test_async_youtube_start_list_get_stop():
    api = (Api()
           .on("POST", f"/v1{YT_PATH}", (201, yt_started()))
           .on("GET", f"/v1{YT_PATH}", {"status": "success", "data": {"sessions": [youtube_live_session()]}})
           .on("GET", YT_SESSION_PATH, live_page([live_segment(58)], after_seq=57, session=youtube_live_session))
           .on("DELETE", YT_SESSION_PATH, {"status": "success", "data": {"session": youtube_live_session("ended")}}))

    async def go():
        async with make_client(api) as client:
            return (
                await client.start_youtube_live_transcription(
                    url=YT_WATCH_URL, language="fr", max_duration_minutes=30, include_partials=False,
                    include_speakers=True, webhook_url="https://example.com/hook"),
                await client.list_youtube_live_transcriptions("all"),
                await client.get_youtube_live_transcription(SID, 57, 100),
                await client.stop_youtube_live_transcription(SID),
            )

    new, listed, page, stopped = run(go())
    assert isinstance(new, LiveTranscriptionStartResponse)
    assert (new.data.session.platform, new.data.session.room.id) == ("youtube", YOUTUBE_VIDEO_ID)
    assert isinstance(listed, LiveTranscriptionListResponse) and listed.data.sessions[0].platform == "youtube"
    assert isinstance(page, LiveTranscriptionResponse) and page.data.segments[0].seq == 58
    assert isinstance(stopped, LiveTranscriptionStopResponse) and stopped.data.session.end_reason == "stopped"

    start, list_, get, stop = api.requests
    assert json.loads(start.content) == {
        "url": YT_WATCH_URL, "language": "fr", "max_duration_minutes": 30, "include_partials": False,
        "include_speakers": True, "webhook_url": "https://example.com/hook"}
    assert start.extensions["timeout"]["read"] == 120.0
    assert start.headers["X-API-Key"] == "test_key"
    assert (list_.url.path, dict(list_.url.params)) == (f"/v1{YT_PATH}", {"status": "all"})
    assert (get.url.path, dict(get.url.params)) == (YT_SESSION_PATH, {"after_seq": "57", "limit": "100"})
    assert (stop.method, stop.url.path) == ("DELETE", YT_SESSION_PATH)


def test_async_youtube_start_needs_exactly_one_target():
    api = Api()

    async def go():
        async with make_client(api) as client:
            await client.start_youtube_live_transcription(video_id=YOUTUBE_VIDEO_ID, channel="@newschannel")

    with pytest.raises(ValueError, match="exactly one of video_id, url or channel"):
        run(go())
    assert api.requests == []


def collect_youtube(api, session_id=SID, **kwargs):
    async def go():
        async with make_client(api) as client:
            events = client.stream_youtube_live_transcription_events(session_id, **kwargs)
            try:
                return [e async for e in events]
            finally:
                await events.aclose()

    return run(go())


def test_async_youtube_stream_reads_the_youtube_path_and_resumes(async_sleeps):
    api = Api().on(
        "GET", YT_STREAM_PATH,
        event_stream(yt_final(10, 1), error=httpx.ReadError("reset")),
        event_stream(b"retry: 3000\n\n", yt_final(14, 2), yt_ended(17)),
    )
    events = collect_youtube(api, after=0)
    assert [(e.event, e.id, e.platform) for e in events] == [
        ("final", 10, "youtube"), ("final", 14, "youtube"), ("ended", 17, "youtube")]
    first, second = api.requests
    assert first.url.path == second.url.path == YT_STREAM_PATH
    assert dict(first.url.params) == {"session_id": SID, "after": "0"} and "Last-Event-ID" not in first.headers
    assert dict(second.url.params) == {"session_id": SID} and second.headers["Last-Event-ID"] == "10"
    assert async_sleeps == [1.0]


def test_async_youtube_stream_raises_at_connect_time(async_sleeps):
    api = Api().on("GET", YT_STREAM_PATH, (404, api_error("session_not_found")))
    with pytest.raises(NotFoundError):
        collect_youtube(api)
    assert len(api.requests) == 1 and async_sleeps == []


def test_async_youtube_closing_the_generator_closes_the_connection(async_sleeps):
    body = Body(yt_final(1, 1), yt_final(2, 2), yt_final(3, 3))
    api = Api().on("GET", YT_STREAM_PATH, httpx.Response(200, headers={"Content-Type": "text/event-stream"},
                                                         stream=body))

    async def go():
        async with make_client(api) as client:
            events = client.stream_youtube_live_transcription_events(SID)
            first = await events.__anext__()
            open_while_reading = not body.closed
            await events.aclose()
            with pytest.raises(StopAsyncIteration):
                await events.__anext__()
            return first, open_while_reading

    first, open_while_reading = run(go())
    assert (first.id, first.platform) == (1, "youtube") and open_while_reading
    assert body.closed and body.read == 1
    assert len(api.requests) == 1


def test_async_youtube_iter_segments(async_sleeps):
    api = Api().on("GET", YT_SESSION_PATH,
                   live_page([live_segment(1)], session=youtube_live_session),
                   live_page([live_segment(2)], status="ended", after_seq=1, session=youtube_live_session))

    async def go():
        async with make_client(api) as client:
            return [s async for s in client.iter_youtube_live_transcription_segments(SID, poll_interval=4)]

    assert [s.seq for s in run(go())] == [1, 2]
    assert [dict(r.url.params) for r in api.requests] == [
        {"after_seq": "0", "limit": "500"}, {"after_seq": "1", "limit": "500"}]
    assert async_sleeps == [4]


def test_async_iter_segments_closed_early_stops_polling(async_sleeps):
    api = Api().on("GET", YT_SESSION_PATH, live_page([live_segment(1), live_segment(2)], has_more=True,
                                                     session=youtube_live_session))

    async def go():
        async with make_client(api) as client:
            segments = client.iter_youtube_live_transcription_segments(SID)
            first = await segments.__anext__()
            await segments.aclose()
            with pytest.raises(StopAsyncIteration):
                await segments.__anext__()
            return first

    assert run(go()).seq == 1
    assert len(api.requests) == 1 and async_sleeps == []
