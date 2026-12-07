"""Unit tests for search_youtube since 4.0: YouTube's own results without AI by default,
the AI search with analyze=True, sync and async clients (mocked HTTP)."""

import asyncio
import json
import sys
import typing
from unittest.mock import patch

import httpx
import pytest

from vidnavigator import AsyncVidNavigatorClient, PaymentRequiredError, VidNavigatorClient
from vidnavigator.models import VideoSearchResponse, YouTubeSearchListResponse

from .helpers import partial_youtube_search

BASE = "https://api.test/v1"

LIST_RAW = {
    "status": "success",
    "data": {
        "results": [{"id": "a1", "url": "https://www.youtube.com/watch?v=a1", "title": "Evening news",
                     "is_short": False, "is_live": False, "is_upcoming": False}],
        "query": "evening news",
        "total_found": 1,
        "next_cursor": "c2",
    },
}
AI_RAW = {
    "status": "success",
    "data": {
        "results": [{"title": "R1", "url": "https://www.youtube.com/watch?v=a1", "relevance_score": 0.9}],
        "query": "evening news",
        "total_found": 1,
        "explanation": "top match",
    },
}
# What 3.x sent for search_youtube(query=...): the AI search, now with `analyze` sent explicitly.
AI_BODY = {"analyze": True, "query": "evening news", "use_enhanced_search": False, "focus": "relevance",
           "include_usage": False}


@pytest.fixture
def client():
    return VidNavigatorClient(api_key="test_key")


# ---------------------------------------------------------------------------
# Without AI: the default
# ---------------------------------------------------------------------------

def test_search_youtube_without_analyze_sends_analyze_false_and_returns_the_list(client):
    with patch.object(client, "_request", return_value=LIST_RAW) as req:
        resp = client.search_youtube("evening news")
    args, kw = req.call_args
    assert args == ("POST", "/youtube/search")
    assert kw["json_body"] == {"analyze": False, "query": "evening news"}
    assert isinstance(resp, YouTubeSearchListResponse)
    assert resp.data.results[0].id == "a1" and resp.data.next_cursor == "c2"


@pytest.mark.parametrize("kwargs", [
    {"query": "evening news"},
    {"query": "evening news", "analyze": False},
    {"cursor": "c2"},
    {"query": "street food", "max_results": 100, "upload_date": "week", "focus": "popularity",
     "include_shorts": False, "type": "videos", "length": "long", "features": ("hd", "subtitles"),
     "country": "ca", "include_usage": True},
])
def test_search_youtube_without_ai_is_list_youtube_search(client, kwargs):
    """The same request as list_youtube_search, its longer timeout included."""
    listed = {k: v for k, v in kwargs.items() if k != "analyze"}
    with patch.object(client, "_request", return_value=LIST_RAW) as req:
        client.search_youtube(**kwargs)
        client.list_youtube_search(**listed)
    searched, listed_call = req.call_args_list
    assert searched == listed_call
    assert searched.kwargs["json_body"]["analyze"] is False
    assert searched.kwargs["min_timeout"] == 60.0


@pytest.mark.parametrize("focus", ["relevance", "popularity"])
def test_both_modes_take_the_focus_they_share(client, focus):
    with patch.object(client, "_request", side_effect=[LIST_RAW, AI_RAW]) as req:
        client.search_youtube("evening news", focus=focus)
        client.search_youtube("evening news", analyze=True, focus=focus)
    assert [c.kwargs["json_body"]["focus"] for c in req.call_args_list] == [focus, focus]


# ---------------------------------------------------------------------------
# With AI: analyze=True
# ---------------------------------------------------------------------------

def test_search_youtube_with_analyze_sends_analyze_true_and_returns_the_ai_result(client):
    with patch.object(client, "_request", return_value=AI_RAW) as req:
        resp = client.search_youtube("evening news", analyze=True)
    args, kw = req.call_args
    assert args == ("POST", "/youtube/search")
    assert kw == {"json_body": AI_BODY}     # the client's own timeout, as in 3.x
    assert isinstance(resp, VideoSearchResponse)
    assert resp.data.results[0].relevance_score == 0.9 and resp.data.explanation == "top match"


def test_search_youtube_with_analyze_sends_every_ai_parameter(client):
    with patch.object(client, "_request", return_value=AI_RAW) as req:
        client.search_youtube(
            query="evening news", analyze=True, use_enhanced_search=True, start_year=2024, end_year=2025,
            focus="brevity", duration=300, max_results=5, include_usage=True,
        )
    assert req.call_args.kwargs["json_body"] == {
        "analyze": True, "query": "evening news", "use_enhanced_search": True, "focus": "brevity",
        "include_usage": True, "start_year": 2024, "end_year": 2025, "duration": 300, "max_results": 5,
    }


def test_search_videos_is_still_the_ai_search(client):
    with patch.object(client, "_request", return_value=AI_RAW) as req:
        with pytest.warns(DeprecationWarning):
            resp = client.search_videos(query="evening news", start_year=2024)
    assert isinstance(resp, VideoSearchResponse)
    assert req.call_args.kwargs["json_body"] == {**AI_BODY, "start_year": 2024}


def test_only_the_ai_search_returns_partial_results(client):
    with patch.object(client, "_request", side_effect=PaymentRequiredError(
            "Credits ran out", status_code=402, payload=partial_youtube_search())):
        assert client.search_youtube("q", analyze=True).status == "partial"
        with pytest.raises(PaymentRequiredError):
            client.search_youtube("q")


# ---------------------------------------------------------------------------
# A parameter of the other mode: refused before anything is sent
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name, value", [
    ("use_enhanced_search", True),
    ("use_enhanced_search", False),
    ("start_year", 2024),
    ("end_year", 2025),
    ("duration", 300),
])
@pytest.mark.parametrize("analyze", [{}, {"analyze": False}])
def test_an_ai_parameter_without_analyze_is_refused(client, name, value, analyze):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match=rf"^{name} needs analyze=True \(the AI search\)$"):
            client.search_youtube("evening news", **analyze, **{name: value})
    req.assert_not_called()


@pytest.mark.parametrize("focus", ["recency", "brevity"])
def test_an_ai_focus_without_analyze_is_refused(client, focus):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match=rf'focus="{focus}" needs analyze=True'):
            client.search_youtube("evening news", focus=focus)
    req.assert_not_called()


@pytest.mark.parametrize("name, value", [
    ("upload_date", "week"),
    ("include_shorts", False),
    ("type", "shorts"),
    ("length", "long"),
    ("features", ["hd"]),
    ("country", "ca"),
    ("cursor", "c2"),
])
def test_a_parameter_without_ai_is_refused_with_analyze(client, name, value):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match=rf"^{name} needs analyze=False \(the search without AI\)$"):
            client.search_youtube("evening news", analyze=True, **{name: value})
    req.assert_not_called()


def test_every_parameter_of_the_other_mode_is_named(client):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match=r"^start_year, duration need analyze=True"):
            client.search_youtube("q", start_year=2024, duration=60)
        with pytest.raises(ValueError, match=r"^country, cursor need analyze=False"):
            client.search_youtube("q", analyze=True, country="ca", cursor="c2")
    req.assert_not_called()


def test_each_mode_needs_its_query(client):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match=r"query.*analyze=True"):
            client.search_youtube(analyze=True)
        with pytest.raises(ValueError, match="query"):
            client.search_youtube()
    req.assert_not_called()


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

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
        str(typing.Literal[True]): VideoSearchResponse,
        str(bool): typing.Union[YouTubeSearchListResponse, VideoSearchResponse],
    }


# ---------------------------------------------------------------------------
# Async client
# ---------------------------------------------------------------------------

def _async_run(api, call):
    async def go():
        http = httpx.AsyncClient(transport=httpx.MockTransport(api))
        async with AsyncVidNavigatorClient(api_key="test_key", base_url=BASE, http_client=http) as client:
            return await call(client)

    return asyncio.run(go())


def test_async_search_youtube_sends_analyze_both_ways_and_returns_each_type():
    sent = []

    def api(request):
        sent.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json=AI_RAW if json.loads(request.content)["analyze"] else LIST_RAW)

    async def calls(client):
        return (await client.search_youtube("evening news", country="ca"),
                await client.search_youtube("evening news", analyze=True, start_year=2024))

    listed, analysed = _async_run(api, calls)
    assert isinstance(listed, YouTubeSearchListResponse) and listed.data.next_cursor == "c2"
    assert isinstance(analysed, VideoSearchResponse) and analysed.data.explanation == "top match"
    assert sent == [
        ("/v1/youtube/search", {"analyze": False, "query": "evening news", "country": "ca"}),
        ("/v1/youtube/search", {**AI_BODY, "start_year": 2024}),
    ]


def test_async_search_youtube_refuses_the_other_mode_before_sending():
    def api(request):
        raise AssertionError("no request expected")

    async def calls(client):
        with pytest.raises(ValueError, match="start_year needs analyze=True"):
            await client.search_youtube("q", start_year=2024)
        with pytest.raises(ValueError, match='focus="recency" needs analyze=True'):
            await client.search_youtube("q", focus="recency")
        with pytest.raises(ValueError, match="cursor needs analyze=False"):
            await client.search_youtube("q", analyze=True, cursor="c2")
        with pytest.raises(ValueError, match="query"):
            await client.search_youtube(analyze=True)

    _async_run(api, calls)
