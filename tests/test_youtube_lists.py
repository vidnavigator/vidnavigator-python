"""Unit tests for the YouTube lists without AI: /youtube/search with analyze=false,
/youtube/live/search and /youtube/channel, sync and async clients (mocked HTTP)."""

import asyncio
import json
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
    YouTubeChannel,
    YouTubeChannelVideosResponse,
    YouTubeListedVideo,
    YouTubeSearchListResponse,
)

BASE = "https://api.test/v1"

VIDEO = {
    "id": "HINeyiUpecg",
    "title": "Evening news",
    "url": "https://www.youtube.com/watch?v=HINeyiUpecg",
    "thumbnail": "https://i.ytimg.com/vi/HINeyiUpecg/hqdefault.jpg",
    "description": "The headlines of the day...",
    "duration": 313,
    "views": 3400,
    "published_text": "3 days ago",
    "channel": "FRANCE 24",
    "channel_id": "UCCCPCZNChQdGa9EkATeye4g",
    "channel_url": "https://www.youtube.com/@FRANCE24",
    "is_short": False,
    "is_live": False,
    "is_upcoming": False,
}
# A Short found by a search: no length, no channel name.
SHORT = {
    "id": "s1", "url": "https://www.youtube.com/shorts/s1", "title": "A Short", "views": 3800000,
    "published_text": "12 minutes ago", "is_short": True, "is_live": False, "is_upcoming": False,
}
# A live broadcast: viewers now, no length, no view count.
LIVE = {
    "id": "l1", "url": "https://www.youtube.com/watch?v=l1", "title": "Live", "live_viewers": 1520,
    "channel": "FRANCE 24", "is_short": False, "is_live": True, "is_upcoming": False,
}
# Arbitrary numbers: only the parsing of the block is tested here.
USAGE = {"charges": [], "total_credits": 0.5, "credits_remaining_after": 120.0}
SEARCH_LIST_RAW = {
    "status": "success",
    "data": {"results": [VIDEO, SHORT, LIVE], "query": "evening news", "total_found": 3, "next_cursor": "c2"},
    "usage": USAGE,
}
# Broadcasts live now: each one has is_live and live_viewers, no length, no age.
LIVE_RAW = {
    "status": "success",
    "data": {"results": [LIVE, {**LIVE, "id": "l2", "url": "https://www.youtube.com/watch?v=l2", "live_viewers": 87}],
             "query": "breaking news", "total_found": 2, "next_cursor": "lc2"},
}
CHANNEL = {
    "id": "UCCCPCZNChQdGa9EkATeye4g",
    "title": "FRANCE 24",
    "handle": "@FRANCE24",
    "url": "https://www.youtube.com/@FRANCE24",
    "thumbnail": "https://yt3.ggpht.com/avatar.jpg",
    "subscriber_count": 8800000,
    "video_count": 151000,
}
CHANNEL_RAW = {
    "status": "success",
    "data": {"channel": CHANNEL, "videos": [{k: v for k, v in VIDEO.items() if k != "description"}],
             "total_found": 1, "next_cursor": None},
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

def test_list_youtube_search_sends_analyze_false_and_only_the_query(client):
    with patch.object(client, "_request", return_value=SEARCH_LIST_RAW) as req:
        client.list_youtube_search("evening news")
    args, kw = req.call_args
    assert args == ("POST", "/youtube/search")
    assert kw["json_body"] == {"analyze": False, "query": "evening news"}


def test_list_youtube_search_sends_every_given_filter(client):
    with patch.object(client, "_request", return_value=SEARCH_LIST_RAW) as req:
        client.list_youtube_search(
            query="evening news", max_results=100, upload_date="week", focus="popularity",
            include_shorts=False, include_usage=True,
        )
    assert req.call_args.kwargs["json_body"] == {
        "analyze": False,
        "query": "evening news",
        "max_results": 100,
        "upload_date": "week",
        "focus": "popularity",
        "include_shorts": False,   # False is sent: it is a value, not an absence
        "include_usage": True,
    }


def test_list_youtube_search_next_page_with_the_cursor_alone(client):
    with patch.object(client, "_request", return_value=SEARCH_LIST_RAW) as req:
        client.list_youtube_search(cursor="c2")
    assert req.call_args.kwargs["json_body"] == {"analyze": False, "cursor": "c2"}


def test_list_youtube_search_sends_type_length_features_and_country_only_when_given(client):
    with patch.object(client, "_request", return_value=SEARCH_LIST_RAW) as req:
        client.list_youtube_search("street food", type="shorts")
        client.list_youtube_search("election results", country="ca")
        client.list_youtube_search(
            "machine learning lecture", type="videos", length="long", features=["hd", "subtitles"],
            country="fr", upload_date="month",
        )
    assert {c.args for c in req.call_args_list} == {("POST", "/youtube/search")}
    assert [c.kwargs["json_body"] for c in req.call_args_list] == [
        {"analyze": False, "query": "street food", "type": "shorts"},
        {"analyze": False, "query": "election results", "country": "ca"},
        {"analyze": False, "query": "machine learning lecture", "type": "videos", "length": "long",
         "features": ["hd", "subtitles"], "country": "fr", "upload_date": "month"},
    ]


def test_features_are_sent_as_a_json_list(client):
    with patch.object(client, "_request", return_value=SEARCH_LIST_RAW) as req:
        client.list_youtube_search("q", features=("4k", "hdr"))   # a tuple
        client.list_youtube_search("q", features="creative_commons")   # a single feature
        client.list_youtube_live("q", features=("hd",))
    assert [c.kwargs["json_body"]["features"] for c in req.call_args_list] == [
        ["4k", "hdr"], ["creative_commons"], ["hd"],
    ]


def test_list_youtube_live_sends_only_the_given_fields(client):
    with patch.object(client, "_request", return_value=LIVE_RAW) as req:
        client.list_youtube_live("breaking news")
        client.list_youtube_live(
            query="breaking news", max_results=100, focus="popularity", features=["hd"], country="gb",
            include_usage=True,
        )
        client.list_youtube_live(cursor="lc2")
    calls = req.call_args_list
    assert {c.args for c in calls} == {("POST", "/youtube/live/search")}
    # No `analyze` (nor any search-only filter): the endpoint refuses them.
    assert [c.kwargs["json_body"] for c in calls] == [
        {"query": "breaking news"},
        {"query": "breaking news", "max_results": 100, "focus": "popularity", "features": ["hd"],
         "country": "gb", "include_usage": True},
        {"cursor": "lc2"},
    ]


def test_list_youtube_channel_videos_sends_only_the_given_fields(client):
    with patch.object(client, "_request", return_value=CHANNEL_RAW) as req:
        client.list_youtube_channel_videos("@FRANCE24")
        client.list_youtube_channel_videos(channel="https://www.youtube.com/@FRANCE24", sort="oldest",
                                           max_results=300, include_usage=True)
        client.list_youtube_channel_videos(cursor="c2", max_results=50)
    calls = req.call_args_list
    assert {c.args for c in calls} == {("POST", "/youtube/channel")}
    assert [c.kwargs["json_body"] for c in calls] == [
        {"channel": "@FRANCE24"},
        {"channel": "https://www.youtube.com/@FRANCE24", "sort": "oldest", "max_results": 300,
         "include_usage": True},
        {"cursor": "c2", "max_results": 50},
    ]


@pytest.mark.parametrize("configured, expected", [(30, 60.0), (300, 300)])
def test_lists_raise_the_timeout_never_lower_it(configured, expected):
    client = VidNavigatorClient(api_key="test_key", timeout=configured)
    with patch.object(client.session, "request",
                      side_effect=[_response(200, SEARCH_LIST_RAW), _response(200, CHANNEL_RAW),
                                   _response(200, LIVE_RAW)]) as send:
        client.list_youtube_search("q")
        client.list_youtube_channel_videos("@FRANCE24")
        client.list_youtube_live("q")
    assert [c.kwargs["timeout"] for c in send.call_args_list] == [expected, expected, expected]


# ---------------------------------------------------------------------------
# Local validation
# ---------------------------------------------------------------------------

def test_list_youtube_search_needs_a_query_or_a_cursor(client):
    with patch.object(client, "_request") as req:
        for kwargs in ({}, {"query": ""}, {"query": None, "cursor": None}, {"max_results": 5}):
            with pytest.raises(ValueError, match="query"):
                client.list_youtube_search(**kwargs)
    req.assert_not_called()


def test_list_youtube_live_needs_a_query_or_a_cursor(client):
    with patch.object(client, "_request") as req:
        for kwargs in ({}, {"query": ""}, {"query": None, "cursor": None}, {"country": "ca"},
                       {"features": ["hd"], "focus": "popularity"}):
            with pytest.raises(ValueError, match="query"):
                client.list_youtube_live(**kwargs)
    req.assert_not_called()


def test_list_youtube_channel_videos_needs_a_channel_or_a_cursor(client):
    with patch.object(client, "_request") as req:
        for kwargs in ({}, {"channel": ""}, {"sort": "popular"}):
            with pytest.raises(ValueError, match="channel"):
                client.list_youtube_channel_videos(**kwargs)
    req.assert_not_called()


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------

def test_list_youtube_search_parses_the_listed_videos(client):
    with patch.object(client, "_request", return_value=SEARCH_LIST_RAW):
        resp = client.list_youtube_search("evening news", include_usage=True)
    assert isinstance(resp, YouTubeSearchListResponse)
    assert (resp.data.query, resp.data.total_found, resp.data.next_cursor) == ("evening news", 3, "c2")
    video, short, live = resp.data.results
    assert isinstance(video, YouTubeListedVideo)
    assert (video.id, video.duration, video.views, video.published_text) == ("HINeyiUpecg", 313, 3400, "3 days ago")
    assert (video.channel, video.channel_id, video.channel_url) == (
        "FRANCE 24", "UCCCPCZNChQdGa9EkATeye4g", "https://www.youtube.com/@FRANCE24")
    assert video.description == "The headlines of the day..."
    assert not (video.is_short or video.is_live or video.is_upcoming)
    # Fields YouTube does not show are None.
    assert short.is_short and short.duration is None and short.channel is None and short.views == 3800000
    assert live.is_live and live.live_viewers == 1520 and live.views is None and live.duration is None
    assert (resp.usage.total_credits, resp.usage.credits_remaining_after) == (0.5, 120.0)


def test_list_youtube_search_last_page_has_no_cursor(client):
    raw = {"status": "success", "data": {"results": [], "query": "q", "total_found": 0, "next_cursor": None}}
    with patch.object(client, "_request", return_value=raw):
        resp = client.list_youtube_search(cursor="c9")
    assert resp.data.results == [] and resp.data.next_cursor is None and resp.usage is None


def test_list_youtube_live_parses_the_broadcasts(client):
    with patch.object(client, "_request", return_value=LIVE_RAW):
        resp = client.list_youtube_live("breaking news")
    assert isinstance(resp, YouTubeSearchListResponse)
    assert (resp.data.query, resp.data.total_found, resp.data.next_cursor) == ("breaking news", 2, "lc2")
    first, second = resp.data.results
    assert isinstance(first, YouTubeListedVideo)
    assert first.is_live and not (first.is_short or first.is_upcoming)
    assert (first.live_viewers, second.live_viewers) == (1520, 87)
    # A live broadcast has no length, no view count and no age.
    assert first.duration is None and first.views is None and first.published_text is None
    assert resp.usage is None


def test_list_youtube_channel_videos_parses_the_channel_and_its_videos(client):
    with patch.object(client, "_request", return_value=CHANNEL_RAW):
        resp = client.list_youtube_channel_videos("@FRANCE24")
    assert isinstance(resp, YouTubeChannelVideosResponse)
    channel = resp.data.channel
    assert isinstance(channel, YouTubeChannel)
    assert (channel.id, channel.title, channel.handle) == ("UCCCPCZNChQdGa9EkATeye4g", "FRANCE 24", "@FRANCE24")
    assert (channel.subscriber_count, channel.video_count) == (8800000, 151000)
    assert channel.thumbnail == "https://yt3.ggpht.com/avatar.jpg"
    assert resp.data.total_found == 1 and resp.data.next_cursor is None
    video = resp.data.videos[0]
    assert video.url == "https://www.youtube.com/watch?v=HINeyiUpecg" and video.description is None
    assert resp.usage is None


def test_numbers_sent_as_strings_are_read_as_integers():
    video = parse_model(YouTubeListedVideo, {"id": "a", "url": "https://www.youtube.com/watch?v=a",
                                             "duration": "61", "views": "1,200", "is_short": False,
                                             "is_live": False, "is_upcoming": False})
    channel = parse_model(YouTubeChannel, {"id": "UCa", "subscriber_count": "8800000", "video_count": 151000.0})
    assert (video.duration, video.views) == (61, 1200)
    assert (channel.subscriber_count, channel.video_count) == (8800000, 151000)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("status, code, exc_cls", [
    (404, "channel_not_found", NotFoundError),
    (502, "youtube_unavailable", ServerError),
    (400, "invalid_channel", BadRequestError),
    (400, "invalid_cursor", BadRequestError),
    (400, "invalid_parameter", BadRequestError),
    (402, "insufficient_credits", InsufficientCreditsError),
])
def test_channel_errors_map_to_the_sdk_exceptions(client, status, code, exc_cls):
    with patch.object(client.session, "request", return_value=_response(status, _error(code))):
        with pytest.raises(exc_cls) as exc_info:
            client.list_youtube_channel_videos("https://www.youtube.com/@nobody-here")
    assert type(exc_info.value) is exc_cls
    assert exc_info.value.status_code == status and exc_info.value.error_code == code


@pytest.mark.parametrize("status, code, exc_cls", [
    (502, "youtube_unavailable", ServerError),
    (400, "invalid_cursor", BadRequestError),
    (400, "missing_parameter", BadRequestError),
])
def test_search_list_errors_map_to_the_sdk_exceptions(client, status, code, exc_cls):
    with patch.object(client.session, "request", return_value=_response(status, _error(code))):
        with pytest.raises(exc_cls) as exc_info:
            client.list_youtube_search(cursor="from-another-endpoint")
    assert type(exc_info.value) is exc_cls and exc_info.value.error_code == code


@pytest.mark.parametrize("status, code, exc_cls", [
    (400, "invalid_cursor", BadRequestError),     # e.g. a cursor of list_youtube_search
    (400, "invalid_parameter", BadRequestError),  # e.g. an unknown country
    (402, "insufficient_credits", InsufficientCreditsError),
    (502, "youtube_unavailable", ServerError),
])
def test_live_errors_map_to_the_sdk_exceptions(client, status, code, exc_cls):
    with patch.object(client.session, "request", return_value=_response(status, _error(code))):
        with pytest.raises(exc_cls) as exc_info:
            client.list_youtube_live(cursor="from-another-endpoint")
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


def test_async_lists_send_the_same_bodies_and_parse_the_same_models():
    sent = []

    def api(request):
        sent.append((request.url.path, json.loads(request.content)))
        raw = SEARCH_LIST_RAW if request.url.path == "/v1/youtube/search" else CHANNEL_RAW
        return httpx.Response(200, json=raw)

    async def calls(client):
        return (await client.list_youtube_search("evening news", focus="popularity", include_shorts=False),
                await client.list_youtube_channel_videos(cursor="c2", include_usage=True))

    search, channel = _async_run(api, calls)
    assert isinstance(search, YouTubeSearchListResponse) and search.data.results[1].is_short
    assert isinstance(channel, YouTubeChannelVideosResponse) and channel.data.channel.handle == "@FRANCE24"
    assert sent == [
        ("/v1/youtube/search", {"analyze": False, "query": "evening news", "focus": "popularity",
                                "include_shorts": False}),
        ("/v1/youtube/channel", {"cursor": "c2", "include_usage": True}),
    ]


def test_async_search_filters_and_live_send_the_same_bodies():
    sent = []

    def api(request):
        sent.append((request.url.path, json.loads(request.content)))
        raw = LIVE_RAW if request.url.path == "/v1/youtube/live/search" else SEARCH_LIST_RAW
        return httpx.Response(200, json=raw)

    async def calls(client):
        return (await client.list_youtube_search("street food", type="shorts", length="short",
                                                  features=("hd",), country="jp"),
                await client.list_youtube_live("breaking news", focus="popularity", country="gb",
                                               include_usage=True),
                await client.list_youtube_live(cursor="lc2"))

    search, live, next_live = _async_run(api, calls)
    assert isinstance(search, YouTubeSearchListResponse)
    assert isinstance(live, YouTubeSearchListResponse) and live.data.results[0].live_viewers == 1520
    assert next_live.data.next_cursor == "lc2"
    assert sent == [
        ("/v1/youtube/search", {"analyze": False, "query": "street food", "type": "shorts", "length": "short",
                                "features": ["hd"], "country": "jp"}),
        ("/v1/youtube/live/search", {"query": "breaking news", "focus": "popularity", "country": "gb",
                                     "include_usage": True}),
        ("/v1/youtube/live/search", {"cursor": "lc2"}),
    ]


def test_async_channel_not_found_and_youtube_unavailable():
    answers = [(404, _error("channel_not_found")), (502, _error("youtube_unavailable"))]

    def api(request):
        status, body = answers.pop(0)
        return httpx.Response(status, json=body)

    async def calls(client):
        errors = []
        for _ in range(2):
            try:
                await client.list_youtube_channel_videos("@nobody")
            except (NotFoundError, ServerError) as exc:
                errors.append(exc)
        return errors

    not_found, unavailable = _async_run(api, calls)
    assert type(not_found) is NotFoundError and not_found.error_code == "channel_not_found"
    assert type(unavailable) is ServerError and unavailable.error_code == "youtube_unavailable"


def test_async_lists_validate_before_sending():
    def api(request):
        raise AssertionError("no request expected")

    async def calls(client):
        with pytest.raises(ValueError):
            await client.list_youtube_search()
        with pytest.raises(ValueError):
            await client.list_youtube_channel_videos(sort="latest")
        with pytest.raises(ValueError):
            await client.list_youtube_live(country="ca")

    _async_run(api, calls)
