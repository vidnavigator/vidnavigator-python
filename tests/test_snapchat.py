"""Unit tests for the seven Snapchat routes (/snapchat/*), sync and async clients (mocked HTTP).

The answers have the shape of the API's; names, ids and numbers are made up.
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
    NotFoundError,
    ServerError,
    VidNavigatorClient,
)
from vidnavigator.models import (
    SnapchatHashtagResponse,
    SnapchatPlaceResponse,
    SnapchatProfileResponse,
    SnapchatSearchResponse,
    SnapchatTopicResponse,
    SnapchatTrendingResponse,
    SnapchatVideoResponse,
)

BASE = "https://api.test/v1"

VIDEO = {
    "id": "W7_EDlXWTBiXAEEniNoMPwAAYZXhhbXBsZQGaAAAAAAGaAAAAAAAAAAAAAQ",
    "url": "https://www.snapchat.com/@example_user/spotlight/W7_EDlXWTBiXAEEniNoMPwAAYZXhhbXBsZQGaAAAAAAGaAAAAAAAAAAAAAQ",
    "title": "Players copy a celebratory run",
    "description": "Football players run in a line.",
    "caption": "what a run #football",
    "thumbnail": "https://example.com/t.jpg",
    "video_url": "https://example.com/v.mp4",
    "duration": 9,
    "published_at": "2026-08-29T11:24:58.205Z",
    "views": 635649,
    "likes": 61370,
    "comments": 212,
    "shares": 3479,
    "creator": "example_user",
    "creator_name": "Example User",
    "creator_url": "https://www.snapchat.com/@example_user",
    "hashtags": ["football"],
    "keywords": ["football", "real madrid"],
    "blocked_countries": ["CN"],
    "transcript_url": "https://example.com/t.vtt",
    "width": 540,
    "height": 960,
}
PLACE = {"id": "7b4cd632-bdc8-11e8-a7a8-d3166d151928", "name": "London", "category": "City",
         "address": "London, England", "locality": "London", "region": "England", "country": "UK",
         "latitude": 51.5005, "longitude": -0.1094,
         "url": "https://www.snapchat.com/place/london/7b4cd632-bdc8-11e8-a7a8-d3166d151928"}
USAGE = {"charges": [{"service_type": "residential_request", "quantity": 1.0, "credits": 0.005}],
         "total_credits": 0.005}


def ok(data, usage=False):
    body = {"status": "success", "data": data}
    if usage:
        body["usage"] = USAGE
    return body


SEARCH = ok({
    "query": "football", "country": "FR", "videos": [VIDEO],
    "profiles": [{"username": "example_user", "display_name": "Example User", "description": "Edits",
                  "url": "https://www.snapchat.com/@example_user", "subscriber_count": 60828,
                  "is_official": False, "has_story": True}],
    "places": [{"id": PLACE["id"], "name": "London", "address": "London, England", "url": PLACE["url"]}],
    "related_hashtags": ["soccer"], "total_found": 1,
}, usage=True)
HASHTAG = ok({"hashtag": "football", "videos": [VIDEO], "related_topics": ["real-madrid"], "total_found": 1})
TOPIC = ok({"topic": "real-madrid", "videos": [VIDEO], "related_topics": ["la-liga"], "total_found": 1})
TRENDING = ok({"country": "US", "videos": [{"id": "a", "url": "https://www.snapchat.com/spotlight/a"}],
               "total_found": 1, "next_cursor": "CUR2"})
GEO = ok({
    "place": PLACE,
    "snaps": [{"id": "s1", "is_spotlight": True, "url": "https://www.snapchat.com/spotlight/s1",
               "video_url": "https://example.com/s1.mp4", "published_at": "2026-12-11T20:02:06.160Z",
               "creator": "someone"},
              {"id": "s2", "is_spotlight": False}],
    "other_places": [{"id": "p2", "name": "London Bridge"}], "total_found": 2,
})
PROFILE = ok({
    "profile": {"username": "example_user", "display_name": "Example User", "bio": "hi", "badge": "star",
                "subscriber_count": 624100, "url": "https://www.snapchat.com/@example_user",
                "has_story": True,
                "related_accounts": [{"username": "other", "display_name": "Other",
                                      "url": "https://www.snapchat.com/@other"}]},
    "spotlights": [VIDEO],
    "story": {"id": "st", "snap_count": 2, "snaps": [
        {"id": "n1", "type": "video", "media_url": "https://example.com/n1.mp4"},
        {"id": "n2", "type": "image", "media_url": "https://example.com/n2.jpg", "duration_ms": 6000}]},
    "highlights": [{"id": "h1", "title": "Trip", "snap_count": 39}],
})
NO_STORY = ok({"profile": {"username": "u", "url": "https://www.snapchat.com/@u"}, "spotlights": [],
               "story": None, "highlights": []})
VIDEO_RAW = ok({"video": VIDEO})

# (method, kwargs, path, body sent, answer, model)
CASES = [
    ("search_snapchat", {"query": "football"}, "/snapchat/search", {"query": "football"}, SEARCH,
     SnapchatSearchResponse),
    ("search_snapchat", {"query": "football", "country": "us"}, "/snapchat/search",
     {"query": "football", "country": "us"}, SEARCH, SnapchatSearchResponse),
    ("get_snapchat_hashtag_videos", {"hashtag": "football"}, "/snapchat/hashtag", {"hashtag": "football"},
     HASHTAG, SnapchatHashtagResponse),
    ("get_snapchat_topic_videos", {"topic": "real madrid"}, "/snapchat/topic", {"topic": "real madrid"},
     TOPIC, SnapchatTopicResponse),
    ("get_snapchat_trending_videos", {}, "/snapchat/trending", {}, TRENDING, SnapchatTrendingResponse),
    ("get_snapchat_trending_videos", {"country": "GB", "max_results": 50, "cursor": "CUR1"},
     "/snapchat/trending", {"country": "GB", "max_results": 50, "cursor": "CUR1"}, TRENDING,
     SnapchatTrendingResponse),
    ("get_snapchat_place_snaps", {"place": "London"}, "/snapchat/geo/search", {"place": "London"}, GEO,
     SnapchatPlaceResponse),
    ("get_snapchat_profile", {"username": "example_user"}, "/snapchat/profile", {"username": "example_user"},
     PROFILE, SnapchatProfileResponse),
    ("get_snapchat_profile", {"username": "@example_user", "include_snaps": True}, "/snapchat/profile",
     {"username": "@example_user", "include_snaps": True}, PROFILE, SnapchatProfileResponse),
    ("get_snapchat_video", {"url": VIDEO["url"]}, "/snapchat/video", {"url": VIDEO["url"]}, VIDEO_RAW,
     SnapchatVideoResponse),
]
IDS = [f"{c[0]}-{i}" for i, c in enumerate(CASES)]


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

@pytest.mark.parametrize("method, kwargs, path, body, answer, model", CASES, ids=IDS)
def test_sends_only_the_given_fields(client, method, kwargs, path, body, answer, model):
    with patch.object(client, "_request", return_value=answer) as req:
        result = getattr(client, method)(**kwargs)
        getattr(client, method)(**kwargs, include_usage=True)
    first, second = req.call_args_list
    assert first.args == ("POST", path) and second.args == ("POST", path)
    assert first.kwargs["json_body"] == body
    assert second.kwargs["json_body"] == {**body, "include_usage": True}
    assert isinstance(result, model)


def test_include_snaps_false_is_not_sent(client):
    with patch.object(client, "_request", return_value=PROFILE) as req:
        client.get_snapchat_profile(username="example_user", include_snaps=False)
    assert req.call_args.kwargs["json_body"] == {"username": "example_user"}


@pytest.mark.parametrize("method, args", [
    ("search_snapchat", ("football",)),
    ("get_snapchat_hashtag_videos", ("football",)),
    ("get_snapchat_topic_videos", ("football",)),
    ("get_snapchat_place_snaps", ("London",)),
    ("get_snapchat_profile", ("someone",)),
    ("get_snapchat_video", ("https://www.snapchat.com/spotlight/a",)),
])
def test_the_inputs_are_keyword_only(client, method, args):
    with pytest.raises(TypeError):
        getattr(client, method)(*args)


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------

def test_parses_a_search(client):
    with patch.object(client, "_request", return_value=SEARCH):
        resp = client.search_snapchat(query="football")
    data = resp.data
    assert data.query == "football" and data.country == "FR" and data.total_found == 1
    video = data.videos[0]
    assert video.id == VIDEO["id"] and video.views == 635649 and video.duration == 9
    assert video.published_at == datetime(2026, 8, 29, 11, 24, 58, 205000, tzinfo=timezone.utc)
    assert video.hashtags == ["football"] and video.blocked_countries == ["CN"]
    assert video.creator_name == "Example User" and video.transcript_url == "https://example.com/t.vtt"
    profile = data.profiles[0]
    assert profile.username == "example_user" and profile.subscriber_count == 60828 and profile.has_story is True
    assert data.places[0].name == "London" and data.places[0].latitude is None
    assert data.related_hashtags == ["soccer"]
    assert resp.usage.total_credits == 0.005


def test_a_video_with_only_id_and_url_has_empty_fields(client):
    with patch.object(client, "_request", return_value=TRENDING):
        resp = client.get_snapchat_trending_videos()
    video = resp.data.videos[0]
    assert video.id == "a" and video.title is None and video.views is None and video.published_at is None
    assert video.hashtags == [] and video.keywords == [] and video.blocked_countries == []
    assert resp.data.next_cursor == "CUR2" and resp.usage is None


def test_the_end_of_the_feed_has_no_cursor(client):
    raw = ok({"country": "US", "videos": [], "total_found": 0, "next_cursor": None})
    with patch.object(client, "_request", return_value=raw):
        assert client.get_snapchat_trending_videos(cursor="CUR2").data.next_cursor is None


def test_parses_hashtag_and_topic(client):
    with patch.object(client, "_request", side_effect=[HASHTAG, TOPIC]):
        hashtag = client.get_snapchat_hashtag_videos(hashtag="football")
        topic = client.get_snapchat_topic_videos(topic="real madrid")
    assert hashtag.data.hashtag == "football" and hashtag.data.related_topics == ["real-madrid"]
    assert topic.data.topic == "real-madrid" and topic.data.videos[0].caption == "what a run #football"


def test_parses_the_snaps_of_a_place(client):
    with patch.object(client, "_request", return_value=GEO):
        resp = client.get_snapchat_place_snaps(place="London")
    assert resp.data.place.country == "UK" and resp.data.place.longitude == -0.1094
    spotlight, plain = resp.data.snaps
    assert spotlight.is_spotlight and spotlight.url and spotlight.creator == "someone"
    assert plain.is_spotlight is False and plain.url is None
    assert resp.data.other_places[0].id == "p2" and resp.data.total_found == 2


def test_parses_a_profile_with_its_snaps(client):
    with patch.object(client, "_request", return_value=PROFILE):
        resp = client.get_snapchat_profile(username="example_user", include_snaps=True)
    data = resp.data
    assert data.profile.badge == "star" and data.profile.related_accounts[0].username == "other"
    assert data.spotlights[0].id == VIDEO["id"]
    assert [s.type for s in data.story.snaps] == ["video", "image"] and data.story.snaps[1].duration_ms == 6000
    assert data.highlights[0].title == "Trip" and data.highlights[0].snaps is None


def test_a_profile_without_a_story():
    resp = SnapchatProfileResponse.model_validate(NO_STORY) if hasattr(SnapchatProfileResponse, "model_validate") \
        else SnapchatProfileResponse.parse_obj(NO_STORY)
    assert resp.data.story is None and resp.data.highlights == [] and resp.data.profile.related_accounts == []


def test_numbers_sent_as_strings_are_read_as_integers():
    raw = ok({"video": {**VIDEO, "views": "1200", "likes": "30", "duration": "9"}})
    parse = getattr(SnapchatVideoResponse, "model_validate", None) or SnapchatVideoResponse.parse_obj
    video = parse(raw).data.video
    assert (video.views, video.likes, video.duration) == (1200, 30, 9)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("method, kwargs, status, code, exc_cls", [
    ("get_snapchat_hashtag_videos", {"hashtag": "nohashtag"}, 404, "hashtag_not_found", NotFoundError),
    ("get_snapchat_topic_videos", {"topic": "nothing"}, 404, "topic_not_found", NotFoundError),
    ("get_snapchat_place_snaps", {"place": "nowhere"}, 404, "place_not_found", NotFoundError),
    ("get_snapchat_profile", {"username": "nobody"}, 404, "profile_not_found", NotFoundError),
    ("get_snapchat_video", {"url": "https://www.snapchat.com/spotlight/x"}, 404, "video_not_found", NotFoundError),
    ("get_snapchat_video", {"url": "https://example.com"}, 400, "invalid_url", BadRequestError),
    ("search_snapchat", {"query": "football"}, 502, "snapchat_unavailable", ServerError),
    ("get_snapchat_trending_videos", {}, 502, "snapchat_unavailable", ServerError),
])
def test_errors_map_to_the_sdk_exceptions(client, method, kwargs, status, code, exc_cls):
    with patch.object(client.session, "request", return_value=_response(status, _error(code))):
        with pytest.raises(exc_cls) as exc_info:
            getattr(client, method)(**kwargs)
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
    answers = {c[2]: c[4] for c in CASES}

    def api(request):
        sent.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json=answers[request.url.path[len("/v1"):]])

    async def calls(client):
        return [
            await getattr(client, method)(**kwargs) for method, kwargs, *_ in CASES
        ]

    results = _async_run(api, calls)
    assert [type(r) for r in results] == [c[5] for c in CASES]
    assert sent == [("/v1" + c[2], c[3]) for c in CASES]
    assert results[0].data.videos[0].views == 635649 and results[-1].data.video.creator == "example_user"


def test_async_include_usage_and_errors():
    answers = [(200, SEARCH), (404, _error("profile_not_found")), (502, _error("snapchat_unavailable"))]
    sent = []

    def api(request):
        sent.append(json.loads(request.content))
        status, body = answers.pop(0)
        return httpx.Response(status, json=body)

    async def calls(client):
        found = await client.search_snapchat(query="football", country="FR", include_usage=True)
        errors = []
        for fn in (lambda: client.get_snapchat_profile(username="nobody"),
                   lambda: client.get_snapchat_video(url="https://www.snapchat.com/spotlight/x")):
            try:
                await fn()
            except (NotFoundError, ServerError) as exc:
                errors.append(exc)
        return found, errors

    found, (not_found, unavailable) = _async_run(api, calls)
    assert found.usage.total_credits == 0.005
    assert sent[0] == {"query": "football", "country": "FR", "include_usage": True}
    assert type(not_found) is NotFoundError and not_found.error_code == "profile_not_found"
    assert type(unavailable) is ServerError and unavailable.error_code == "snapchat_unavailable"
