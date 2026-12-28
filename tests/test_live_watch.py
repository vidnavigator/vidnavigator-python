"""Unit tests for LIVE watch, TikTok and YouTube: sessions, scenes, the event stream, polling, webhooks.

Mocked HTTP, no API key needed. The event stream itself (parsing, reconnection, waits) is the
one of LIVE transcription, tested in test_live_transcription.py; here, what a watch changes.
"""

import contextlib
import json
import time
from datetime import datetime, timezone
from unittest.mock import patch

import httpx
import pytest
import requests

from vidnavigator import (
    AccessDeniedError,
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
    construct_webhook_event,
)
from vidnavigator.models import (
    LiveScene,
    LiveTranscriptionEvent,
    LiveTranscriptionWebhookEvent,
    LiveWatchEvent,
    LiveWatchListResponse,
    LiveWatchResponse,
    LiveWatchSession,
    LiveWatchStartResponse,
    LiveWatchStopResponse,
    LiveWatchWebhookEvent,
)
from vidnavigator.webhooks import LIVE_WATCH_EVENT_TYPES, compute_webhook_signature

from .helpers import (
    LIVE_SESSION_ID as SID,
    YOUTUBE_CHANNEL_ID,
    YOUTUBE_VIDEO_ID,
    live_scene,
    live_watch_page,
    live_watch_session,
    sse,
)
from .test_live_transcription import (  # noqa: F401  (async_sleeps and sleeps are fixtures)
    Api,
    Body,
    FakeStream,
    Ok,
    api_error,
    async_sleeps,
    event_stream,
    make_client,
    refused,
    run,
    sleeps,
)

OTHER = "9a1b2c3d-0000-4000-8000-000000000001"
API = "https://api.vidnavigator.com/v1"

# One valid target per platform, by name: every test that is the same on both runs twice.
TARGETS = {"tiktok": {"username": "streamer"}, "youtube": {"channel": "@newschannel"}}


@pytest.fixture
def client():
    return VidNavigatorClient(api_key="test_key")


@pytest.fixture(params=["tiktok", "youtube"])
def platform(request):
    return request.param


def method(client, verb, platform, plural=False, suffix=""):
    """`start_tiktok_live_watch`, `list_youtube_live_watches`, `stream_tiktok_live_watch_events`..."""
    return getattr(client, f"{verb}_{platform}_live_{'watches' if plural else 'watch'}{suffix}")


def path(platform, tail=""):
    return f"/{platform}/live/watch{tail}"


def started(platform, session_id=SID):
    return {"status": "success", "data": {
        "session": live_watch_session(platform, "starting", session_id=session_id, scenes_count=0),
        "events_url": f"/v1{path(platform)}/events?session_id={session_id}",
        "check_status_url": f"/v1{path(platform)}/{session_id}",
    }}


def scene_event(platform, event_id, seq, session_id=SID, **extra):
    return sse("scene", {"session_id": session_id, **live_scene(seq, **extra), "platform": platform}, event_id)


def ended_event(platform, event_id, session_id=SID, **extra):
    return sse("ended", {"session_id": session_id, "platform": platform, "status": "ended",
                         "end_reason": "live_ended", "error": None, "duration_seconds": 104.9,
                         "billed_seconds": 99.4, "scenes_count": 2,
                         "ended_at": "2026-12-28T11:20:10.000Z", **extra}, event_id)


# ---------------------------------------------------------------------------
# Start, list, get, stop (sync client)
# ---------------------------------------------------------------------------

def test_start_tiktok_sends_every_option_and_parses_the_session(client):
    with patch.object(client, "_request", return_value=started("tiktok")) as req:
        resp = client.start_tiktok_live_watch(7705498471838665494, max_duration_minutes=90,
                                              webhook_url="https://example.com/hooks/vidnavigator")
    assert isinstance(resp, LiveWatchStartResponse)
    session = resp.data.session
    assert isinstance(session, LiveWatchSession)
    assert (session.id, session.platform, session.status) == (SID, "tiktok", "starting")
    assert (session.is_active, session.is_finished) == (True, False)
    assert (session.room.id, session.room.url) == ("7705498471838665494", "https://www.tiktok.com/@streamer/live")
    assert (session.room.author.unique_id, session.room.author.nickname) == ("streamer", "Streamer")
    assert session.created_at == datetime(2026, 12, 28, 11, 18, 20, tzinfo=timezone.utc)
    assert session.started_at is None and session.ended_at is None and session.error is None
    assert (session.max_duration_minutes, session.scenes_count, session.stop_requested) == (60, 0, False)
    assert resp.data.events_url == f"/v1/tiktok/live/watch/events?session_id={SID}"
    assert resp.data.check_status_url == f"/v1/tiktok/live/watch/{SID}"
    req.assert_called_once_with(
        "POST", "/tiktok/live/watch",
        json_body={
            # The room id goes as a string: it has more digits than a JavaScript number holds.
            "room_id": "7705498471838665494", "max_duration_minutes": 90,
            "webhook_url": "https://example.com/hooks/vidnavigator",
        },
        min_timeout=120.0,
    )


def test_start_youtube_sends_every_option_and_parses_the_session(client):
    with patch.object(client, "_request", return_value=started("youtube")) as req:
        resp = client.start_youtube_live_watch(video_id=YOUTUBE_VIDEO_ID, max_duration_minutes=240,
                                               webhook_url="https://example.com/hooks/vidnavigator")
    session = resp.data.session
    assert (session.id, session.platform, session.is_active) == (SID, "youtube", True)
    assert (session.room.id, session.room.author.unique_id, session.room.author.nickname) == (
        YOUTUBE_VIDEO_ID, YOUTUBE_CHANNEL_ID, "News Channel")
    assert resp.data.events_url == f"/v1/youtube/live/watch/events?session_id={SID}"
    req.assert_called_once_with(
        "POST", "/youtube/live/watch",
        json_body={"video_id": YOUTUBE_VIDEO_ID, "max_duration_minutes": 240,
                   "webhook_url": "https://example.com/hooks/vidnavigator"},
        min_timeout=120.0,
    )


@pytest.mark.parametrize("platform, target", [
    ("tiktok", {"room_id": "7705498471838665494"}),
    ("tiktok", {"username": "@streamer"}),
    ("tiktok", {"url": "https://www.tiktok.com/@streamer/live"}),
    ("youtube", {"video_id": YOUTUBE_VIDEO_ID}),
    ("youtube", {"url": f"https://youtu.be/{YOUTUBE_VIDEO_ID}"}),
    ("youtube", {"channel": "@newschannel"}),
])
def test_start_sends_only_what_was_given(client, platform, target):
    with patch.object(client, "_request", return_value=started(platform)) as req:
        method(client, "start", platform)(**target)
    assert req.call_args[1]["json_body"] == target


def test_start_takes_a_tiktok_target_positionally_and_a_youtube_one_by_name(client):
    with patch.object(client, "_request", return_value=started("tiktok")) as req:
        client.start_tiktok_live_watch(None, "streamer")
        with pytest.raises(TypeError):
            client.start_youtube_live_watch(YOUTUBE_VIDEO_ID)
    req.assert_called_once()
    assert req.call_args[1]["json_body"] == {"username": "streamer"}


@pytest.mark.parametrize("platform, names, kwargs", [
    ("tiktok", "room_id, username or url", {}),
    ("tiktok", "room_id, username or url", {"room_id": "1", "username": "a"}),
    ("youtube", "video_id, url or channel", {"max_duration_minutes": 5}),
    ("youtube", "video_id, url or channel", {"video_id": YOUTUBE_VIDEO_ID, "channel": "@newschannel"}),
])
def test_start_needs_exactly_one_target(client, platform, names, kwargs):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match=f"Pass exactly one of {names}"):
            method(client, "start", platform)(**kwargs)
    req.assert_not_called()


@pytest.mark.parametrize("option", ["language", "include_partials", "include_speakers"])
def test_the_options_of_a_transcription_are_not_those_of_a_watch(client, platform, option):
    with patch.object(client, "_request") as req:
        with pytest.raises(TypeError):
            method(client, "start", platform)(**TARGETS[platform], **{option: True})
    req.assert_not_called()


@pytest.mark.parametrize("status_code", [201, 200])
def test_a_new_session_and_a_running_one_are_both_a_success(client, platform, status_code):
    # 201: started. 200: the organization already watches this LIVE, the running session comes back.
    with patch.object(client.session, "request", return_value=Ok(started(platform), status_code)) as send:
        resp = method(client, "start", platform)(**TARGETS[platform])
    assert (resp.data.session.id, resp.data.session.platform) == (SID, platform)
    assert send.call_args[0] == ("POST", f"{API}{path(platform)}")
    assert send.call_args[1]["json"] == TARGETS[platform]
    assert send.call_args[1]["timeout"] == 120.0  # the LIVE is looked up first: up to two minutes


def test_list_get_and_stop_use_the_paths_of_their_platform(client, platform):
    listed = {"status": "success", "data": {"sessions": [
        live_watch_session(platform), live_watch_session(platform, "ended", session_id=OTHER)]}}
    page = live_watch_page([live_scene(8, on_screen_text="STEP 3"), live_scene(9, timestamp=None)],
                           platform, after_seq=7, has_more=True)
    stopped = {"status": "success", "data": {"session": live_watch_session(platform, stop_requested=True)}}
    answers = [listed, listed, page, live_watch_page([], platform), stopped]
    with patch.object(client, "_request", side_effect=answers) as req:
        active = method(client, "list", platform, plural=True)()
        everything = method(client, "list", platform, plural=True)("all")
        resp = method(client, "get", platform)(SID, 7, 2)
        empty = method(client, "get", platform)(SID)
        stop = method(client, "stop", platform)(SID)

    assert isinstance(active, LiveWatchListResponse)
    assert [(s.id, s.platform) for s in everything.data.sessions] == [(SID, platform), (OTHER, platform)]
    over = everything.data.sessions[1]
    assert (over.status, over.end_reason, over.is_finished, over.is_active) == ("ended", "stopped", True, False)
    assert (over.duration_seconds, over.billed_seconds, over.scenes_count) == (104.9, 99.4, 12)

    assert isinstance(resp, LiveWatchResponse) and resp.data.session.status == "watching"
    first, second = resp.data.scenes
    assert isinstance(first, LiveScene)
    assert (first.seq, first.start, first.end) == (8, 48.0, 53.5)
    assert (first.description, first.on_screen_text) == ("Scene 8.", "STEP 3")
    assert first.timestamp == datetime(2026, 12, 28, 11, 20, 3, 290000, tzinfo=timezone.utc)
    assert (second.on_screen_text, second.timestamp) == ("", None)
    assert (resp.data.pagination.next_after_seq, resp.data.pagination.has_more) == (9, True)
    assert empty.data.scenes == []

    assert isinstance(stop, LiveWatchStopResponse) and stop.data.session.stop_requested is True
    assert [(c[0], c[1]) for c in req.call_args_list] == [
        (("GET", path(platform)), {"params": {"status": "active"}}),
        (("GET", path(platform)), {"params": {"status": "all"}}),
        (("GET", path(platform, f"/{SID}")), {"params": {"after_seq": 7, "limit": 2}}),
        (("GET", path(platform, f"/{SID}")), {"params": {"after_seq": 0}}),
        (("DELETE", path(platform, f"/{SID}")), {}),
    ]


def test_a_failed_session_says_why(client):
    failed = live_watch_session("tiktok", "failed", error={"code": "no_capacity", "message": "No place was free."})
    with patch.object(client, "_request", return_value={"status": "success", "data": {"sessions": [failed]}}):
        (session,) = client.list_tiktok_live_watches("all").data.sessions
    assert (session.is_finished, session.end_reason, session.error.code) == (True, None, "no_capacity")


def test_get_and_stop_need_a_session_id(client, platform):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match="session_id"):
            method(client, "get", platform)("")
        with pytest.raises(ValueError, match="session_id"):
            method(client, "stop", platform)(None)
    req.assert_not_called()


# The codes of the two starts in the spec.
@pytest.mark.parametrize("status_code, code, exc_cls", [
    (400, "invalid_url", BadRequestError),
    (401, "invalid_api_key", AuthenticationError),
    (402, "insufficient_credits", InsufficientCreditsError),
    (403, "access_denied", AccessDeniedError),
    (404, "live_not_found", NotFoundError),
    (409, "live_ended", LiveEndedError),
    (429, "too_many_active_sessions", TooManyActiveSessionsError),
    (429, "rate_limit_exceeded", RateLimitExceededError),
    (502, "live_unavailable", ServerError),
    (502, "live_room_unavailable", ServerError),
    (503, "system_overload", SystemOverloadError),
])
def test_error_codes(client, platform, status_code, code, exc_cls):
    with patch.object(client.session, "request", return_value=Ok(api_error(code), status_code)):
        with pytest.raises(exc_cls) as exc_info:
            method(client, "start", platform)(**TARGETS[platform])
    assert type(exc_info.value) is exc_cls
    assert (exc_info.value.status_code, exc_info.value.error_code) == (status_code, code)


# ---------------------------------------------------------------------------
# The event stream and polling (sync client)
# ---------------------------------------------------------------------------

def test_stream_yields_scenes_and_ends_after_the_session_ended(client, sleeps, platform):  # noqa: F811
    response = FakeStream(
        b"retry: 3000\nid: 4819\n\n",
        sse("started", {"session_id": SID, "platform": platform, "status": "watching",
                        "started_at": "2026-12-28T11:18:24.250Z"}, 4820),
        b": keep-alive\n\n",
        scene_event(platform, 4821, 1, on_screen_text="STEP 3"),
        ended_event(platform, 4822),
        scene_event(platform, 4823, 2),
    )
    with patch.object(client.session, "request", side_effect=[response]) as send:
        events = list(method(client, "stream", platform, suffix="_events")(SID))

    assert all(isinstance(e, LiveWatchEvent) and not isinstance(e, LiveTranscriptionEvent) for e in events)
    assert [(e.event, e.id, e.session_id, e.platform) for e in events] == [
        ("started", 4820, SID, platform), ("scene", 4821, SID, platform), ("ended", 4822, SID, platform)]
    start, scene, end = events
    assert start.scene is None and start.data["status"] == "watching"
    assert isinstance(scene.scene, LiveScene)
    assert (scene.scene.seq, scene.scene.description, scene.scene.on_screen_text) == (1, "Scene 1.", "STEP 3")
    assert scene.data["description"] == "Scene 1."
    assert end.scene is None
    assert (end.data["end_reason"], end.data["billed_seconds"], end.data["scenes_count"]) == ("live_ended", 99.4, 2)

    send.assert_called_once()
    assert send.call_args[0] == ("GET", f"{API}{path(platform)}/events")
    kwargs = send.call_args[1]
    assert kwargs["params"] == {"session_id": SID}
    assert kwargs["headers"] == {"Accept": "text/event-stream", "Cache-Control": "no-cache"}
    assert kwargs["stream"] is True and kwargs["timeout"] == (30, 60.0)
    assert response.closed and sleeps == []


def test_stream_resumes_after_the_last_scene_received(client, sleeps, platform):  # noqa: F811
    broken = FakeStream(scene_event(platform, 10, 1),
                        error=requests.exceptions.ChunkedEncodingError("Connection broken"))
    resumed = FakeStream(scene_event(platform, 14, 2), ended_event(platform, 17))
    with patch.object(client.session, "request", side_effect=[broken, resumed]) as send:
        events = list(method(client, "stream", platform, suffix="_events")(SID, after=0))
    assert [(e.event, e.id) for e in events] == [("scene", 10), ("scene", 14), ("ended", 17)]
    first, second = send.call_args_list
    assert first[1]["params"] == {"session_id": SID, "after": 0} and "Last-Event-ID" not in first[1]["headers"]
    assert second[1]["params"] == {"session_id": SID} and second[1]["headers"]["Last-Event-ID"] == "10"
    assert broken.closed and resumed.closed and sleeps == [1.0]


def test_stream_of_every_session_goes_on_after_one_of_them_ended(client, sleeps, platform):  # noqa: F811
    response = FakeStream(scene_event(platform, 1, 1), ended_event(platform, 2), scene_event(platform, 3, 1, OTHER))
    with patch.object(client.session, "request", side_effect=[response]) as send:
        events = method(client, "stream", platform, suffix="_events")()
        with contextlib.closing(events):
            got = [next(events) for _ in range(3)]
    assert [(e.id, e.session_id) for e in got] == [(1, SID), (2, SID), (3, OTHER)]
    assert send.call_args[1]["params"] == {} and response.closed


def test_stream_raises_at_connect_time_and_does_not_try_again(client, sleeps, platform):  # noqa: F811
    with patch.object(client.session, "request", side_effect=[refused(404, "session_not_found")]) as send:
        with pytest.raises(NotFoundError):
            next(method(client, "stream", platform, suffix="_events")(SID))
    send.assert_called_once()
    assert sleeps == []


def test_iter_scenes_polls_until_the_session_is_over(client, sleeps, platform):  # noqa: F811
    pages = [
        live_watch_page([live_scene(1), live_scene(2)], platform, has_more=True),
        live_watch_page([], platform, after_seq=2),
        live_watch_page([live_scene(3)], platform, status="ended", after_seq=2),
    ]
    with patch.object(client, "_request", side_effect=pages) as req:
        scenes = list(method(client, "iter", platform, suffix="_scenes")(SID))
    assert all(isinstance(s, LiveScene) for s in scenes)
    assert [s.seq for s in scenes] == [1, 2, 3]
    assert [c[0] for c in req.call_args_list] == [("GET", path(platform, f"/{SID}"))] * 3
    assert [c[1]["params"] for c in req.call_args_list] == [{"after_seq": n, "limit": 500} for n in (0, 2, 2)]
    assert sleeps == [5.0]  # only once everything written so far was read


# ---------------------------------------------------------------------------
# Async client
# ---------------------------------------------------------------------------

def test_async_start_list_get_stop(platform):
    session_path = f"/v1{path(platform, f'/{SID}')}"
    api = (Api()
           .on("POST", f"/v1{path(platform)}", (201, started(platform)))
           .on("GET", f"/v1{path(platform)}", {"status": "success", "data": {"sessions": [
               live_watch_session(platform)]}})
           .on("GET", session_path, live_watch_page([live_scene(8)], platform, after_seq=7))
           .on("DELETE", session_path, {"status": "success", "data": {"session": live_watch_session(
               platform, "ended")}}))

    async def go():
        async with make_client(api) as client:
            return (
                await method(client, "start", platform)(**TARGETS[platform], max_duration_minutes=30,
                                                        webhook_url="https://example.com/hook"),
                await method(client, "list", platform, plural=True)("all"),
                await method(client, "get", platform)(SID, 7, 100),
                await method(client, "stop", platform)(SID),
            )

    new, listed, page, stopped = run(go())
    assert isinstance(new, LiveWatchStartResponse) and new.data.session.platform == platform
    assert isinstance(listed, LiveWatchListResponse) and listed.data.sessions[0].is_active
    assert isinstance(page, LiveWatchResponse) and page.data.scenes[0].seq == 8
    assert isinstance(stopped, LiveWatchStopResponse) and stopped.data.session.end_reason == "stopped"

    start, list_, get, stop = api.requests
    assert json.loads(start.content) == {**TARGETS[platform], "max_duration_minutes": 30,
                                         "webhook_url": "https://example.com/hook"}
    assert start.extensions["timeout"]["read"] == 120.0
    assert dict(list_.url.params) == {"status": "all"}
    assert dict(get.url.params) == {"after_seq": "7", "limit": "100"}
    assert (stop.method, stop.url.path) == ("DELETE", session_path)


def test_async_stream_yields_scenes_and_resumes(async_sleeps, platform):  # noqa: F811
    stream_path = f"/v1{path(platform)}/events"
    api = Api().on(
        "GET", stream_path,
        event_stream(scene_event(platform, 10, 1), error=httpx.ReadError("reset")),
        event_stream(scene_event(platform, 14, 2), ended_event(platform, 17)),
    )

    async def go():
        async with make_client(api) as client:
            return [e async for e in method(client, "stream", platform, suffix="_events")(SID, after=0)]

    events = run(go())
    assert all(isinstance(e, LiveWatchEvent) for e in events)
    assert [(e.event, e.id, e.platform) for e in events] == [
        ("scene", 10, platform), ("scene", 14, platform), ("ended", 17, platform)]
    assert events[1].scene.description == "Scene 2."
    first, second = api.requests
    assert dict(first.url.params) == {"session_id": SID, "after": "0"}
    assert second.headers["Last-Event-ID"] == "10" and async_sleeps == [1.0]


def test_async_closing_the_generator_closes_the_connection(async_sleeps, platform):  # noqa: F811
    body = Body(scene_event(platform, 1, 1), scene_event(platform, 2, 2))
    api = Api().on("GET", f"/v1{path(platform)}/events",
                   httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=body))

    async def go():
        async with make_client(api) as client:
            events = method(client, "stream", platform, suffix="_events")(SID)
            first = await events.__anext__()
            await events.aclose()
            return first

    assert run(go()).scene.seq == 1
    assert body.closed and body.read == 1 and len(api.requests) == 1


def test_async_iter_scenes(async_sleeps, platform):  # noqa: F811
    api = Api().on("GET", f"/v1{path(platform, f'/{SID}')}",
                   live_watch_page([live_scene(1)], platform),
                   live_watch_page([live_scene(2)], platform, status="ended", after_seq=1))

    async def go():
        async with make_client(api) as client:
            return [s async for s in method(client, "iter", platform, suffix="_scenes")(SID, poll_interval=4)]

    assert [s.seq for s in run(go())] == [1, 2]
    assert async_sleeps == [4]


# ---------------------------------------------------------------------------
# Webhooks
# ---------------------------------------------------------------------------

def delivered(event_type, data):
    body = json.dumps({"id": "evt_9", "type": event_type, "created_at": "2026-12-28T11:20:04.000Z",
                       "api_version": "1.0.0", "data": data}).encode()
    now = int(time.time())
    return construct_webhook_event(body, f"t={now},v1={compute_webhook_signature(body, 'whsec', now)}", "whsec")


def test_webhook_scenes_and_end(platform):
    scenes = delivered(f"{platform}_live_watch.scenes", {
        "session_id": SID, "platform": platform, "scenes": [live_scene(1), live_scene(2, on_screen_text="SALE")]})
    assert type(scenes) is LiveWatchWebhookEvent and not isinstance(scenes, LiveTranscriptionWebhookEvent)
    assert (scenes.id, scenes.data.session_id, scenes.data.platform) == ("evt_9", SID, platform)
    assert [(s.seq, s.on_screen_text) for s in scenes.data.scenes] == [(1, ""), (2, "SALE")]
    assert all(isinstance(s, LiveScene) for s in scenes.data.scenes) and scenes.data.status is None

    over = delivered(f"{platform}_live_watch.ended", {
        "session_id": SID, "platform": platform, "status": "failed", "end_reason": None,
        "error": {"code": "stream_unavailable", "message": "The LIVE could not be read."},
        "duration_seconds": 61.5, "billed_seconds": 55.0, "scenes_count": 9, "ended_at": "2026-12-28T11:20:10.000Z"})
    assert type(over) is LiveWatchWebhookEvent
    assert (over.data.status, over.data.error.code, over.data.scenes) == ("failed", "stream_unavailable", None)
    assert (over.data.duration_seconds, over.data.billed_seconds, over.data.scenes_count) == (61.5, 55.0, 9)
    assert over.data.ended_at == datetime(2026, 12, 28, 11, 20, 10, tzinfo=timezone.utc)


def test_webhook_event_types():
    assert LIVE_WATCH_EVENT_TYPES == ("tiktok_live_watch.scenes", "tiktok_live_watch.ended",
                                      "youtube_live_watch.scenes", "youtube_live_watch.ended")
    # `watch.completed` is the job of a recorded video, not a LIVE.
    assert type(delivered("watch.completed", {"task_id": "t1", "job_type": "watch"})) is not LiveWatchWebhookEvent
