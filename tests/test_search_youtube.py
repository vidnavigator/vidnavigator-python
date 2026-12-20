"""Unit tests for search_youtube since 5.0: YouTube's own results by default, the same search
with each video analysed with analyze=True, sync and async clients (mocked HTTP)."""

import asyncio
import json
import sys
import typing
from unittest.mock import patch

import httpx
import pytest

from vidnavigator import AsyncVidNavigatorClient, PaymentRequiredError, VidNavigatorClient, models
from vidnavigator.models import (
    YouTubeAnalyzedVideo,
    YouTubeListedVideo,
    YouTubeSearchAnalyzedResponse,
    YouTubeSearchListResponse,
)

from .helpers import partial_youtube_search

BASE = "https://api.test/v1"

LIST_RAW = {
    "status": "success",
    "data": {
        "results": [{"id": "a1", "url": "https://www.youtube.com/watch?v=a1", "title": "Evening news",
                     "published_text": "3 days ago", "published_at": "2026-12-17T21:14:00Z",
                     "is_short": False, "is_live": False, "is_upcoming": False}],
        "query": "evening news",
        "total_found": 1,
        "next_cursor": "c2",
    },
}
ANALYZED_VIDEO = {
    "id": "a1",
    "title": "Evening news",
    "url": "https://www.youtube.com/watch?v=a1",
    "thumbnail": "https://i.ytimg.com/vi/a1/hqdefault.jpg",
    "duration": 313,
    "views": 3400,
    "published_text": "3 days ago",
    "published_at": "2026-12-17T21:14:00Z",
    "channel": "Example News",
    "channel_id": "UC0000000000000000000001",
    "channel_url": "https://www.youtube.com/@example_user",
    "is_short": False,
    "is_live": False,
    "is_upcoming": False,
    "likes": 120,
    "published_date": "2026-12-17",
    "relevance_score": 0.9,
    "transcript_summary": "The evening's main stories.",
    "people": ["Jane Doe"],
    "places": ["Paris"],
    "key_subjects": ["Elections", "Weather"],
    "timestamp": 42.5,
    "relevant_text": "Tonight's headlines.",
    "query_relevance": "A full evening news programme.",
}
AI_RAW = {
    "status": "success",
    "data": {
        "results": [ANALYZED_VIDEO],
        "query": "evening news",
        "total_found": 1,
        "next_cursor": "c2",
        "explanation": "top match",
    },
}
# Every parameter both modes take, as given to search_youtube, and as the API receives it.
EVERY_FILTER = {
    "query": "street food", "max_results": 100, "upload_date": "week", "focus": "popularity",
    "include_shorts": False, "type": "videos", "length": "long", "features": ("hd", "subtitles"),
    "country": "ca", "include_usage": True,
}
EVERY_FILTER_SENT = {**EVERY_FILTER, "features": ["hd", "subtitles"]}


@pytest.fixture
def client():
    return VidNavigatorClient(api_key="test_key")


# ---------------------------------------------------------------------------
# Without analysis: the default
# ---------------------------------------------------------------------------

def test_search_youtube_without_analyze_sends_analyze_false_and_returns_the_list(client):
    with patch.object(client, "_request", return_value=LIST_RAW) as req:
        resp = client.search_youtube("evening news")
    args, kw = req.call_args
    assert args == ("POST", "/youtube/search")
    assert kw["json_body"] == {"analyze": False, "query": "evening news"}
    assert isinstance(resp, YouTubeSearchListResponse)
    video = resp.data.results[0]
    assert video.id == "a1" and resp.data.next_cursor == "c2"
    assert video.published_text == "3 days ago" and video.published_at == "2026-12-17T21:14:00Z"


@pytest.mark.parametrize("kwargs", [
    {"query": "evening news"},
    {"query": "evening news", "analyze": False},
    {"cursor": "c2"},
    EVERY_FILTER,
])
def test_search_youtube_without_analysis_is_list_youtube_search(client, kwargs):
    """The same request as list_youtube_search, its longer timeout included."""
    listed = {k: v for k, v in kwargs.items() if k != "analyze"}
    with patch.object(client, "_request", return_value=LIST_RAW) as req:
        client.search_youtube(**kwargs)
        client.list_youtube_search(**listed)
    searched, listed_call = req.call_args_list
    assert searched == listed_call
    assert searched.kwargs["json_body"]["analyze"] is False
    assert searched.kwargs["min_timeout"] == 60.0


# ---------------------------------------------------------------------------
# With analysis: analyze=True, the same search
# ---------------------------------------------------------------------------

def test_search_youtube_with_analyze_sends_analyze_true_and_only_the_query(client):
    with patch.object(client, "_request", return_value=AI_RAW) as req:
        resp = client.search_youtube("evening news", analyze=True)
    args, kw = req.call_args
    assert args == ("POST", "/youtube/search")
    # Only what was given: no default focus, no include_usage=False. The list's timeout.
    assert kw == {"json_body": {"analyze": True, "query": "evening news"}, "min_timeout": 60.0}
    assert isinstance(resp, YouTubeSearchAnalyzedResponse)
    assert resp.data.explanation == "top match" and resp.data.next_cursor == "c2"


def test_the_analyzed_video_is_the_listed_video_with_its_analysis(client):
    with patch.object(client, "_request", return_value=AI_RAW):
        video = client.search_youtube("evening news", analyze=True).data.results[0]
    assert isinstance(video, YouTubeAnalyzedVideo) and isinstance(video, YouTubeListedVideo)
    # The listed fields.
    assert (video.id, video.url, video.duration, video.views) == ("a1", "https://www.youtube.com/watch?v=a1", 313, 3400)
    assert video.published_text == "3 days ago" and video.published_at == "2026-12-17T21:14:00Z"
    assert video.channel_url == "https://www.youtube.com/@example_user"
    assert (video.is_short, video.is_live, video.is_upcoming) == (False, False, False)
    # What the analysis adds.
    assert video.likes == 120 and video.published_date == "2026-12-17"
    assert video.relevance_score == 0.9 and video.transcript_summary == "The evening's main stories."
    assert video.people == ["Jane Doe"] and video.places == ["Paris"]
    assert video.key_subjects == ["Elections", "Weather"]
    assert video.timestamp == 42.5 and video.relevant_text == "Tonight's headlines."
    assert video.query_relevance == "A full evening news programme."


def test_both_modes_send_the_same_parameters(client):
    with patch.object(client, "_request", side_effect=[LIST_RAW, AI_RAW]) as req:
        client.search_youtube(**EVERY_FILTER)
        client.search_youtube(**EVERY_FILTER, analyze=True)
    listed, analysed = (c.kwargs["json_body"] for c in req.call_args_list)
    assert listed == {**EVERY_FILTER_SENT, "analyze": False}
    assert analysed == {**EVERY_FILTER_SENT, "analyze": True}


def test_the_next_analysed_results_with_the_cursor_alone(client):
    with patch.object(client, "_request", return_value=AI_RAW) as req:
        client.search_youtube(cursor="c2", analyze=True)
    assert req.call_args.kwargs["json_body"] == {"analyze": True, "cursor": "c2"}


def test_purpose_is_sent_with_analyze(client):
    with patch.object(client, "_request", return_value=AI_RAW) as req:
        client.search_youtube("evening news", analyze=True, purpose="explain")
    assert req.call_args.kwargs["json_body"] == {"analyze": True, "query": "evening news", "purpose": "explain"}


@pytest.mark.parametrize("analyze", [{}, {"analyze": False}])
def test_purpose_without_analyze_is_refused(client, analyze):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match=r"^purpose needs analyze=True$"):
            client.search_youtube("evening news", purpose="explain", **analyze)
    req.assert_not_called()


@pytest.mark.parametrize("analyze", [False, True])
def test_each_mode_needs_a_query_or_a_cursor(client, analyze):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match="Pass query, or the cursor of a previous call"):
            client.search_youtube(analyze=analyze)
    req.assert_not_called()


@pytest.mark.parametrize("name, value", [
    ("use_enhanced_search", True),
    ("start_year", 2024),
    ("end_year", 2025),
    ("duration", 300),
])
@pytest.mark.parametrize("analyze", [False, True])
def test_the_parameters_removed_in_5_0_are_not_taken(client, name, value, analyze):
    """start_year / end_year became upload_date, duration became length."""
    with patch.object(client, "_request") as req:
        with pytest.raises(TypeError, match=name):
            client.search_youtube("evening news", analyze=analyze, **{name: value})
    req.assert_not_called()


# ---------------------------------------------------------------------------
# Partial results (402: credits ran out mid-analysis)
# ---------------------------------------------------------------------------

def test_only_the_search_with_analysis_returns_partial_results(client):
    with patch.object(client, "_request", side_effect=PaymentRequiredError(
            "Credits ran out", status_code=402, payload=partial_youtube_search())):
        resp = client.search_youtube("q", analyze=True)
        with pytest.raises(PaymentRequiredError):
            client.search_youtube("q")
    assert isinstance(resp, YouTubeSearchAnalyzedResponse)
    assert resp.status == "partial" and resp.error_code == "insufficient_credits_video_search"
    assert resp.message.startswith("Credits ran out") and resp.data.next_cursor == "c2"
    analysed, not_yet = resp.data.results
    assert analysed.relevance_score == 0.9 and analysed.people == ["Jane Doe"]
    # A video found but not analysed yet: its listed fields only.
    assert not_yet.id == "b2" and not_yet.title == "R2"
    assert not_yet.relevance_score is None and not_yet.likes is None and not_yet.people is None


# ---------------------------------------------------------------------------
# Models and types
# ---------------------------------------------------------------------------

def test_the_names_before_5_0_are_removed():
    """No aliases: each old name has its 5.0 model."""
    renamed = {
        "VideoSearchResponse": "YouTubeSearchAnalyzedResponse",
        "VideoSearchData": "YouTubeSearchAnalyzedData",
        "VideoSearchResult": "YouTubeAnalyzedVideo",
    }
    for old, new in renamed.items():
        assert not hasattr(models, old) and hasattr(models, new), (old, new)


def test_a_listed_video_without_an_age_has_no_published_at():
    """A live broadcast has no published_text, so no published_at either."""
    video = YouTubeListedVideo(id="l1", url="https://www.youtube.com/watch?v=l1", is_live=True, live_viewers=12)
    assert video.published_text is None and video.published_at is None


@pytest.mark.skipif(sys.version_info < (3, 11), reason="typing.get_overloads is new in Python 3.11")
@pytest.mark.parametrize("cls", [VidNavigatorClient, AsyncVidNavigatorClient])
def test_type_checkers_know_the_return_type_of_each_mode(cls):
    import vidnavigator.async_client as async_module
    import vidnavigator.client as sync_module

    module = sync_module if cls is VidNavigatorClient else async_module
    hints = [typing.get_type_hints(o, vars(module)) for o in typing.get_overloads(cls.search_youtube)]
    returns = {str(h["analyze"]): h["return"] for h in hints}
    assert returns == {
        str(typing.Literal[False]): YouTubeSearchListResponse,
        str(typing.Literal[True]): YouTubeSearchAnalyzedResponse,
        str(bool): typing.Union[YouTubeSearchListResponse, YouTubeSearchAnalyzedResponse],
    }
    # Only the search with analysis takes purpose.
    with_purpose = {str(h["analyze"]) for h in hints if "purpose" in h}
    assert with_purpose == {str(typing.Literal[True]), str(bool)}


# ---------------------------------------------------------------------------
# Async client
# ---------------------------------------------------------------------------

def _async_run(api, call):
    async def go():
        http = httpx.AsyncClient(transport=httpx.MockTransport(api))
        async with AsyncVidNavigatorClient(api_key="test_key", base_url=BASE, http_client=http) as client:
            return await call(client)

    return asyncio.run(go())


def test_async_search_youtube_sends_the_same_parameters_both_ways_and_returns_each_type():
    sent = []

    def api(request):
        sent.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json=AI_RAW if json.loads(request.content)["analyze"] else LIST_RAW)

    async def calls(client):
        return (await client.search_youtube("evening news", country="ca", upload_date="week"),
                await client.search_youtube("evening news", analyze=True, country="ca", upload_date="week",
                                            purpose="explain"))

    listed, analysed = _async_run(api, calls)
    assert isinstance(listed, YouTubeSearchListResponse) and listed.data.next_cursor == "c2"
    assert isinstance(analysed, YouTubeSearchAnalyzedResponse) and analysed.data.explanation == "top match"
    assert analysed.data.results[0].published_date == "2026-12-17" and analysed.data.next_cursor == "c2"
    assert sent == [
        ("/v1/youtube/search", {"analyze": False, "query": "evening news", "country": "ca", "upload_date": "week"}),
        ("/v1/youtube/search", {"analyze": True, "query": "evening news", "country": "ca", "upload_date": "week",
                                "purpose": "explain"}),
    ]


def test_async_search_youtube_refuses_before_sending():
    def api(request):
        raise AssertionError("no request expected")

    async def calls(client):
        with pytest.raises(ValueError, match="purpose needs analyze=True"):
            await client.search_youtube("q", purpose="support")
        with pytest.raises(ValueError, match="query"):
            await client.search_youtube(analyze=True)
        with pytest.raises(TypeError, match="start_year"):
            await client.search_youtube("q", analyze=True, start_year=2024)

    _async_run(api, calls)
