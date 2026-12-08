"""Unit tests for one YouTube live (/youtube/live/info), sync and async clients (mocked HTTP).

The answers have the shape of the API's, recorded on 2026-12-08; names, ids and messages are made up.
"""

import asyncio
import json
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import httpx
import pytest
import requests

from vidnavigator import (
    AsyncVidNavigatorClient,
    BadRequestError,
    InsufficientCreditsError,
    NotFoundError,
    ServerError,
    VidNavigatorClient,
)
from vidnavigator._core import parse_model
from vidnavigator.models import (
    YouTubeLive,
    YouTubeLiveComment,
    YouTubeLiveInfoResponse,
    YouTubeLivePinnedComment,
)

BASE = "https://api.test/v1"

LIVE = {
    "id": "Ab3dEf6hIj0",
    "url": "https://www.youtube.com/watch?v=Ab3dEf6hIj0",
    "title": "LIVE: Evening news",
    "description": "The news of the day, live.\n\nMore: https://example.com",
    "thumbnail": "https://i.ytimg.com/vi/Ab3dEf6hIj0/hqdefault.jpg",
    "status": "live",
    "is_live": True,
    "viewers": 3189,
    "views": None,
    "likes": 405,
    "date_text": "Started streaming 8 hours ago",
    "channel": "News Channel",
    "channel_id": "UCnewsChannel0000000000a",
    "channel_url": "https://www.youtube.com/@newschannel",
    "channel_subscribers": 12200000,
    "channel_verified": True,
    "chat_enabled": True,
}
USAGE = {"charges": [{"service_type": "residential_request", "quantity": 1.0, "credits": 0.005}],
         "total_credits": 0.005}
LIVE_RAW = {"status": "success", "data": {"live": LIVE}, "usage": USAGE}

COMMENTS = [
    {"id": "ChwKGkNvbW1lbnQx", "author": "@viewer_one", "author_channel_id": "UCviewerOne000000000000a",
     "text": "Hello from Lyon", "created_at": "2026-12-08T20:00:05.329Z", "type": "text", "amount": None,
     "badges": []},
    {"id": "ChwKGkNvbW1lbnQy", "author": "@viewer_two", "author_channel_id": "UCviewerTwo000000000000a",
     "text": "Thanks for the coverage", "created_at": "2026-12-08T19:59:58.100Z", "type": "super_chat",
     "amount": "$5.00", "badges": ["member"]},
    {"id": "ChwKGkNvbW1lbnQz", "author": "@newschannel", "author_channel_id": "UCnewsChannel0000000000a",
     "text": "Welcome everyone", "created_at": "2026-12-08T19:59:00.259Z", "type": "text", "amount": None,
     "badges": ["owner", "verified"]},
    {"id": "ChwKGkNvbW1lbnQ0", "author": "@viewer_three", "author_channel_id": None,
     "text": "Welcome to Members!", "created_at": "2026-12-08T19:58:30.000Z", "type": "membership",
     "amount": None, "badges": ["member"]},
]
CHAT_RAW = {
    "status": "success",
    "data": {"live": LIVE, "comments": COMMENTS,
             "pinned_comment": {"author": "@newschannel", "text": "Be kind in the chat"}},
    "usage": USAGE,
}


@pytest.fixture
def client():
    return VidNavigatorClient(api_key="test_key")


def _response(status_code, body):
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    resp.reason = "Mocked"
    resp.text = ""
    resp.json.return_value = body
    return resp


def _error(code, message="No."):
    return {"status": "error", "error": code, "message": message}


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------

def test_sends_only_the_given_fields(client):
    with patch.object(client, "_request", return_value=LIVE_RAW) as req:
        client.get_youtube_live_info(video_id="Ab3dEf6hIj0")
        client.get_youtube_live_info(url="https://www.youtube.com/live/Ab3dEf6hIj0", include_usage=True)
        client.get_youtube_live_info(channel="@newschannel", include_comments=True, comments_limit=20)
        client.get_youtube_live_info(channel="UCnewsChannel0000000000a", include_comments=False)
    calls = req.call_args_list
    assert {c.args for c in calls} == {("POST", "/youtube/live/info")}
    assert [c.kwargs["json_body"] for c in calls] == [
        {"video_id": "Ab3dEf6hIj0"},
        {"url": "https://www.youtube.com/live/Ab3dEf6hIj0", "include_usage": True},
        {"channel": "@newschannel", "include_comments": True, "comments_limit": 20},
        {"channel": "UCnewsChannel0000000000a", "include_comments": False},   # False is a value, sent
    ]


@pytest.mark.parametrize("configured, expected", [(30, 60.0), (300, 300)])
def test_raises_the_timeout_never_lowers_it(configured, expected):
    client = VidNavigatorClient(api_key="test_key", timeout=configured)
    with patch.object(client.session, "request", return_value=_response(200, LIVE_RAW)) as send:
        client.get_youtube_live_info(video_id="Ab3dEf6hIj0")
    assert send.call_args.kwargs["timeout"] == expected


@pytest.mark.parametrize("kwargs", [
    {},
    {"video_id": ""},
    {"include_comments": True},
    {"video_id": "Ab3dEf6hIj0", "url": "https://youtu.be/Ab3dEf6hIj0"},
    {"video_id": "Ab3dEf6hIj0", "channel": "@newschannel"},
    {"url": "https://www.youtube.com/@newschannel", "channel": "@newschannel"},
    {"video_id": "Ab3dEf6hIj0", "url": "https://youtu.be/Ab3dEf6hIj0", "channel": "@newschannel"},
])
def test_needs_exactly_one_of_video_id_url_or_channel(client, kwargs):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match="exactly one of video_id, url or channel"):
            client.get_youtube_live_info(**kwargs)
    req.assert_not_called()


def test_the_three_inputs_are_keyword_only(client):
    with pytest.raises(TypeError):
        client.get_youtube_live_info("Ab3dEf6hIj0")


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------

def test_parses_the_live(client):
    with patch.object(client, "_request", return_value=LIVE_RAW):
        resp = client.get_youtube_live_info(video_id="Ab3dEf6hIj0", include_usage=True)
    assert isinstance(resp, YouTubeLiveInfoResponse)
    live = resp.data.live
    assert isinstance(live, YouTubeLive)
    assert (live.id, live.url, live.status, live.is_live) == (
        "Ab3dEf6hIj0", "https://www.youtube.com/watch?v=Ab3dEf6hIj0", "live", True)
    assert (live.title, live.thumbnail) == ("LIVE: Evening news", "https://i.ytimg.com/vi/Ab3dEf6hIj0/hqdefault.jpg")
    assert live.description.startswith("The news of the day") and "\n\n" in live.description
    assert (live.viewers, live.views, live.likes) == (3189, None, 405)
    assert live.date_text == "Started streaming 8 hours ago"
    assert (live.channel, live.channel_id, live.channel_url) == (
        "News Channel", "UCnewsChannel0000000000a", "https://www.youtube.com/@newschannel")
    assert (live.channel_subscribers, live.channel_verified, live.chat_enabled) == (12200000, True, True)
    # Without include_comments, no chat fields.
    assert resp.data.comments is None and resp.data.pinned_comment is None
    assert resp.usage.charge_for("residential_request").quantity == 1.0
    assert resp.usage.total_credits == 0.005


def test_parses_the_chat(client):
    with patch.object(client, "_request", return_value=CHAT_RAW):
        resp = client.get_youtube_live_info(channel="@newschannel", include_comments=True)
    comments = resp.data.comments
    assert len(comments) == 4 and all(isinstance(c, YouTubeLiveComment) for c in comments)
    first, paid, owner, member = comments
    assert (first.id, first.author, first.author_channel_id, first.text) == (
        "ChwKGkNvbW1lbnQx", "@viewer_one", "UCviewerOne000000000000a", "Hello from Lyon")
    assert first.created_at == datetime(2026, 12, 8, 20, 0, 5, 329000, tzinfo=timezone.utc)
    assert (first.type, first.amount, first.badges) == ("text", None, [])
    assert (paid.type, paid.amount, paid.badges) == ("super_chat", "$5.00", ["member"])
    assert owner.badges == ["owner", "verified"]
    assert (member.type, member.author_channel_id) == ("membership", None)
    # Newest first, as the API sends them.
    assert [c.created_at for c in comments] == sorted((c.created_at for c in comments), reverse=True)
    pinned = resp.data.pinned_comment
    assert isinstance(pinned, YouTubeLivePinnedComment)
    assert (pinned.author, pinned.text) == ("@newschannel", "Be kind in the chat")


def test_a_live_whose_chat_is_off_has_no_comments(client):
    raw = {"status": "success",
           "data": {"live": {**LIVE, "chat_enabled": False}, "comments": [], "pinned_comment": None}}
    with patch.object(client, "_request", return_value=raw):
        resp = client.get_youtube_live_info(video_id="Ab3dEf6hIj0", include_comments=True)
    assert resp.data.live.chat_enabled is False
    assert resp.data.comments == [] and resp.data.pinned_comment is None
    assert resp.usage is None


def test_an_ended_live_and_a_scheduled_one():
    ended = parse_model(YouTubeLive, {
        **LIVE, "status": "ended", "is_live": False, "viewers": None, "views": 38306,
        "date_text": "Streamed live on Dec 7, 2026", "chat_enabled": False,
    })
    upcoming = parse_model(YouTubeLive, {
        **LIVE, "status": "upcoming", "is_live": False, "viewers": None, "views": None, "likes": None,
        "date_text": "Scheduled for Dec 10, 2026", "channel_subscribers": None, "channel_verified": False,
    })
    assert (ended.status, ended.is_live, ended.viewers, ended.views, ended.chat_enabled) == (
        "ended", False, None, 38306, False)
    assert (upcoming.status, upcoming.is_live, upcoming.views, upcoming.likes) == ("upcoming", False, None, None)
    assert upcoming.date_text == "Scheduled for Dec 10, 2026"
    assert upcoming.channel_subscribers is None and upcoming.channel_verified is False


def test_numbers_sent_as_strings_are_read_as_integers_and_null_badges_as_none():
    live = parse_model(YouTubeLive, {**LIVE, "viewers": "3,189", "likes": 405.0, "channel_subscribers": "59100"})
    comment = parse_model(YouTubeLiveComment, {"text": "hi", "badges": None})
    assert (live.viewers, live.likes, live.channel_subscribers) == (3189, 405, 59100)
    assert comment.badges == [] and comment.type is None and comment.created_at is None


def test_missing_optional_fields_are_none():
    live = parse_model(YouTubeLive, {"id": "Ab3dEf6hIj0", "url": "https://www.youtube.com/watch?v=Ab3dEf6hIj0",
                                     "status": "live", "is_live": True, "channel_verified": False,
                                     "chat_enabled": True})
    assert live.title is None and live.channel is None and live.viewers is None and live.date_text is None


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("status, code, exc_cls", [
    (404, "live_not_found", NotFoundError),
    (502, "youtube_unavailable", ServerError),
    (400, "invalid_parameter", BadRequestError),
    (400, "invalid_video_id", BadRequestError),
    (400, "invalid_url", BadRequestError),
    (400, "invalid_channel", BadRequestError),
    (400, "invalid_comments_limit", BadRequestError),
    (402, "insufficient_credits", InsufficientCreditsError),
])
def test_errors_map_to_the_sdk_exceptions(client, status, code, exc_cls):
    with patch.object(client.session, "request", return_value=_response(status, _error(code))):
        with pytest.raises(exc_cls) as exc_info:
            client.get_youtube_live_info(channel="@nobody-here")
    assert type(exc_info.value) is exc_cls
    assert exc_info.value.status_code == status and exc_info.value.error_code == code


# ---------------------------------------------------------------------------
# Async client
# ---------------------------------------------------------------------------

def _async_run(api, call):
    async def go():
        http = httpx.AsyncClient(transport=httpx.MockTransport(api))
        async with AsyncVidNavigatorClient(api_key="test_key", base_url=BASE, http_client=http) as client:
            return await call(client)

    return asyncio.run(go())


def test_async_sends_the_same_bodies_and_parses_the_same_models():
    sent = []

    def api(request):
        body = json.loads(request.content)
        sent.append((request.url.path, body))
        return httpx.Response(200, json=CHAT_RAW if body.get("include_comments") else LIVE_RAW)

    async def calls(client):
        return (await client.get_youtube_live_info(video_id="Ab3dEf6hIj0", include_usage=True),
                await client.get_youtube_live_info(channel="@newschannel", include_comments=True,
                                                   comments_limit=5))

    plain, chat = _async_run(api, calls)
    assert isinstance(plain, YouTubeLiveInfoResponse) and plain.data.live.viewers == 3189
    assert plain.data.comments is None and plain.usage.total_credits == 0.005
    assert chat.data.comments[1].amount == "$5.00" and chat.data.pinned_comment.author == "@newschannel"
    assert sent == [
        ("/v1/youtube/live/info", {"video_id": "Ab3dEf6hIj0", "include_usage": True}),
        ("/v1/youtube/live/info", {"channel": "@newschannel", "include_comments": True, "comments_limit": 5}),
    ]


def test_async_live_not_found_and_youtube_unavailable():
    answers = [(404, _error("live_not_found")), (502, _error("youtube_unavailable"))]

    def api(request):
        status, body = answers.pop(0)
        return httpx.Response(status, json=body)

    async def calls(client):
        errors = []
        for _ in range(2):
            try:
                await client.get_youtube_live_info(url="https://www.youtube.com/@nobody-here")
            except (NotFoundError, ServerError) as exc:
                errors.append(exc)
        return errors

    not_found, unavailable = _async_run(api, calls)
    assert type(not_found) is NotFoundError and not_found.error_code == "live_not_found"
    assert type(unavailable) is ServerError and unavailable.error_code == "youtube_unavailable"


def test_async_validates_before_sending():
    def api(request):
        raise AssertionError("no request expected")

    async def calls(client):
        with pytest.raises(ValueError):
            await client.get_youtube_live_info()
        with pytest.raises(ValueError):
            await client.get_youtube_live_info(video_id="Ab3dEf6hIj0", channel="@newschannel")

    _async_run(api, calls)
