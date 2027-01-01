"""Unit tests for the six Instagram routes (/instagram/*), sync and async clients (mocked HTTP).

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
    AccessDeniedError,
    AsyncVidNavigatorClient,
    BadRequestError,
    InsufficientCreditsError,
    NotFoundError,
    ServerError,
    VidNavigatorClient,
)
from vidnavigator.models import (
    InstagramCommentsResponse,
    InstagramPostResponse,
    InstagramPostsResponse,
    InstagramProfileResponse,
    InstagramReelsResponse,
    InstagramSearchResponse,
)

BASE = "https://api.test/v1"
USER = "example_user"
USER_URL = "https://www.instagram.com/example_user/"
REEL_URL = "https://www.instagram.com/reel/DExample123/"
POST_URL = "https://www.instagram.com/p/DExample456/"

PROFILE = {
    "id": "1234567890", "username": USER, "url": USER_URL, "display_name": "Example User", "bio": "Example bio",
    "links": [{"title": "My website", "url": "https://www.example.com"}, {"url": "https://www.example.com/shop"}],
    "followers": 48200, "following": 310, "verified": True, "private": False,
    "profile_picture": "https://example.com/picture.jpg",
    "highlights": [{"id": "17900000000000000", "title": "Matches",
                    "url": "https://www.instagram.com/stories/highlights/17900000000000000/",
                    "thumbnail": "https://example.com/highlight.jpg"}],
}
# A field Instagram does not give is left out of the answer, never null.
PRIVATE_PROFILE = {"username": USER, "url": USER_URL, "private": True}

POPULAR = {
    "id": "3123456789012345678", "shortcode": "DExample123", "url": REEL_URL, "type": "reel",
    "caption": "what a run #football", "hashtags": ["football"], "thumbnail": "https://example.com/cover.jpg",
    "published_at": "2026-11-20T18:30:00Z", "views": 48200, "likes": 1530, "comments": 42,
    "creator": USER, "creator_url": USER_URL,
}
LISTED = {
    "id": "3123456789012345679", "shortcode": "DExample456", "url": POST_URL, "type": "carousel",
    "caption": "two pictures", "media_count": 2, "published_at_estimated": "2026-12-20T08:00:00Z",
    "creator": USER, "creator_url": USER_URL,
}
LISTED_REEL = {
    "id": "3123456789012345678", "shortcode": "DExample123", "url": REEL_URL, "type": "reel",
    "views": 48200, "likes": 1530, "comments": 42, "published_at_estimated": "2026-11-20T18:25:00Z",
}
CAROUSEL = {
    "id": "3123456789012345679", "shortcode": "DExample456", "url": POST_URL, "type": "carousel",
    "caption": "two pictures", "hashtags": [], "media_count": 2, "published_at": "2026-12-20T08:04:00Z",
    "likes": 77, "comments": 3, "creator": USER, "creator_name": "Example User", "creator_url": USER_URL,
    "creator_verified": True, "width": 1080, "height": 1350, "thumbnail": "https://example.com/1.jpg",
    "media": [
        {"type": "photo", "thumbnail": "https://example.com/1.jpg", "width": 1080, "height": 1350},
        {"type": "video", "thumbnail": "https://example.com/2.jpg", "video_url": "https://example.com/2.mp4",
         "duration": 12, "width": 1080, "height": 1350},
    ],
}
COMMENT = {
    "id": "18000000000000001", "text": "Great run", "published_at": "2026-11-20T19:05:00Z", "likes": 3,
    "author": "example_fan", "author_url": "https://www.instagram.com/example_fan/", "author_verified": False,
}
GIF_COMMENT = {"id": "18000000000000002", "text": "", "gif_url": "https://example.com/run.gif"}
USAGE = {"charges": [{"service_type": "standard_request", "quantity": 1.0, "credits": 0.0001}],
         "total_credits": 0.0001}


def ok(data, usage=False):
    body = {"status": "success", "data": data}
    if usage:
        body["usage"] = USAGE
    return body


SEARCH = ok({"query": "football", "mode": "popular", "posts": [POPULAR], "total_found": 1, "next_cursor": "CUR2"},
            usage=True)
ONE_PROFILE = ok({"profile": PROFILE})
POSTS = ok({"username": USER, "posts": [LISTED], "total_found": 1, "next_cursor": "CUR2"})
REELS = ok({"username": USER, "reels": [LISTED_REEL], "total_found": 1, "next_cursor": None})
ONE_POST = ok({"post": CAROUSEL})
COMMENTS = ok({"post": {"id": "3123456789012345678", "shortcode": "DExample123", "url": REEL_URL},
               "comments": [COMMENT, GIF_COMMENT], "total_found": 2, "next_cursor": None})

# (method, kwargs, path, body sent, answer, model)
CASES = [
    ("search_instagram", {"query": "football"}, "/instagram/search", {"query": "football", "mode": "popular"},
     SEARCH, InstagramSearchResponse),
    ("search_instagram", {"query": "football", "mode": "search"}, "/instagram/search",
     {"query": "football", "mode": "search"}, SEARCH, InstagramSearchResponse),
    ("search_instagram", {"cursor": "CUR1"}, "/instagram/search", {"cursor": "CUR1"}, SEARCH,
     InstagramSearchResponse),
    ("get_instagram_profile", {"username": USER}, "/instagram/profile", {"username": USER}, ONE_PROFILE,
     InstagramProfileResponse),
    ("list_instagram_posts", {"username": "@example_user"}, "/instagram/posts", {"username": "@example_user"},
     POSTS, InstagramPostsResponse),
    ("list_instagram_posts", {"cursor": "CUR1"}, "/instagram/posts", {"cursor": "CUR1"}, POSTS,
     InstagramPostsResponse),
    ("list_instagram_reels", {"username": USER_URL}, "/instagram/reels", {"username": USER_URL}, REELS,
     InstagramReelsResponse),
    ("list_instagram_reels", {"cursor": "CUR1"}, "/instagram/reels", {"cursor": "CUR1"}, REELS,
     InstagramReelsResponse),
    ("get_instagram_post", {"url": POST_URL}, "/instagram/post", {"url": POST_URL}, ONE_POST,
     InstagramPostResponse),
    ("list_instagram_comments", {"url": REEL_URL}, "/instagram/comments", {"url": REEL_URL}, COMMENTS,
     InstagramCommentsResponse),
    ("list_instagram_comments", {"cursor": "CUR1"}, "/instagram/comments", {"cursor": "CUR1"}, COMMENTS,
     InstagramCommentsResponse),
]
IDS = [f"{c[0]}-{i}" for i, c in enumerate(CASES)]
LISTS = [("search_instagram", "query"), ("list_instagram_posts", "username"),
         ("list_instagram_reels", "username"), ("list_instagram_comments", "url")]
NAMES = sorted({c[0] for c in CASES})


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
    return {"status": "error", "error": code, "error_code": code, "message": message}


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("method, kwargs, path, body, answer, model", CASES, ids=IDS)
def test_sends_the_given_fields(client, method, kwargs, path, body, answer, model):
    with patch.object(client, "_request", return_value=answer) as req:
        result = getattr(client, method)(**kwargs)
        getattr(client, method)(**kwargs, include_usage=True)
    first, second = req.call_args_list
    assert first.args == ("POST", path) and second.args == ("POST", path)
    assert first.kwargs == {"json_body": body, "min_timeout": 90.0}
    assert second.kwargs["json_body"] == {**body, "include_usage": True}
    assert isinstance(result, model)


@pytest.mark.parametrize("method, subject", LISTS)
def test_a_list_needs_its_subject_or_a_cursor(client, method, subject):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match=f"Pass {subject}, or the cursor of a previous call"):
            getattr(client, method)()
        with pytest.raises(ValueError, match="cursor"):
            getattr(client, method)(**{subject: ""}, include_usage=True)
    req.assert_not_called()


@pytest.mark.parametrize("method", ["get_instagram_profile", "get_instagram_post"])
def test_a_single_object_needs_its_subject(client, method):
    with pytest.raises(TypeError):
        getattr(client, method)()


@pytest.mark.parametrize("method", NAMES)
def test_the_inputs_are_keyword_only(client, method):
    with pytest.raises(TypeError):
        getattr(client, method)("example")


@pytest.mark.parametrize("own, expected", [(30, 90.0), (300, 300)])
def test_the_client_waits_90_seconds_or_its_own_longer_timeout(own, expected):
    client = VidNavigatorClient(api_key="test_key", timeout=own)
    with patch.object(client.session, "request", return_value=_response(200, SEARCH)) as req:
        client.search_instagram(query="football")
    assert req.call_args.kwargs["timeout"] == expected


def test_reads_every_page(client):
    last = ok({**SEARCH["data"], "posts": [], "total_found": 0, "next_cursor": None})
    with patch.object(client, "_request", side_effect=[SEARCH, last]) as req:
        page = client.search_instagram(query="football")
        posts = list(page.data.posts)
        while page.data.next_cursor:
            page = client.search_instagram(cursor=page.data.next_cursor)
            posts.extend(page.data.posts)
    assert [post.shortcode for post in posts] == ["DExample123"]
    assert [c.kwargs["json_body"] for c in req.call_args_list] == [
        {"query": "football", "mode": "popular"}, {"cursor": "CUR2"}]


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------

def test_parses_a_profile(client):
    with patch.object(client, "_request", return_value=ONE_PROFILE):
        resp = client.get_instagram_profile(username=USER)
    profile = resp.data.profile
    assert (profile.id, profile.username, profile.url) == ("1234567890", USER, USER_URL)
    assert profile.display_name == "Example User" and profile.bio == "Example bio"
    assert [(link.title, link.url) for link in profile.links] == [
        ("My website", "https://www.example.com"), (None, "https://www.example.com/shop")]
    assert (profile.followers, profile.following) == (48200, 310)
    assert profile.verified is True and profile.private is False
    assert profile.profile_picture == "https://example.com/picture.jpg"
    assert profile.highlights[0].title == "Matches" and profile.highlights[0].id == "17900000000000000"
    assert profile.highlights[0].url and profile.highlights[0].thumbnail
    assert resp.usage is None


def test_parses_a_private_profile(client):
    with patch.object(client, "_request", return_value=ok({"profile": PRIVATE_PROFILE})):
        profile = client.get_instagram_profile(username=USER).data.profile
    assert profile.private is True and profile.links == [] and profile.highlights == []
    for name in ("id", "display_name", "bio", "followers", "following", "verified", "profile_picture"):
        assert getattr(profile, name) is None, name


def test_parses_a_search(client):
    with patch.object(client, "_request", return_value=SEARCH):
        resp = client.search_instagram(query="football", include_usage=True)
    data = resp.data
    assert (data.query, data.mode, data.total_found, data.next_cursor) == ("football", "popular", 1, "CUR2")
    assert resp.usage.total_credits == 0.0001
    reel = data.posts[0]
    assert (reel.id, reel.shortcode, reel.url, reel.type) == (
        "3123456789012345678", "DExample123", REEL_URL, "reel")
    assert reel.caption == "what a run #football" and reel.hashtags == ["football"]
    assert reel.published_at == datetime(2026, 11, 20, 18, 30, tzinfo=timezone.utc)
    assert (reel.views, reel.likes, reel.comments) == (48200, 1530, 42)
    assert reel.creator == USER and reel.creator_url == USER_URL
    # What this list does not hold.
    assert reel.media == []
    for name in ("video_url", "duration", "media_count", "published_at_estimated", "shares", "creator_name",
                 "creator_verified", "width", "height"):
        assert getattr(reel, name) is None, name


def test_parses_the_posts_and_the_reels_of_a_profile(client):
    with patch.object(client, "_request", side_effect=[POSTS, REELS]):
        posts = client.list_instagram_posts(username=USER).data
        reels = client.list_instagram_reels(username=USER).data
    assert posts.username == USER and posts.total_found == 1 and posts.next_cursor == "CUR2"
    post = posts.posts[0]
    assert post.type == "carousel" and post.media_count == 2 and post.caption == "two pictures"
    assert post.published_at is None
    assert post.published_at_estimated == datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc)
    assert reels.username == USER and reels.total_found == 1 and reels.next_cursor is None
    reel = reels.reels[0]
    assert (reel.views, reel.likes, reel.comments) == (48200, 1530, 42)
    assert reel.caption is None and reel.hashtags == [] and reel.creator is None


def test_parses_a_carousel(client):
    with patch.object(client, "_request", return_value=ONE_POST):
        post = client.get_instagram_post(url=POST_URL).data.post
    assert post.published_at == datetime(2026, 12, 20, 8, 4, tzinfo=timezone.utc)
    assert (post.likes, post.comments, post.views) == (77, 3, None)
    assert post.creator_name == "Example User" and post.creator_verified is True
    assert (post.width, post.height) == (1080, 1350)
    photo, video = post.media
    assert photo.type == "photo" and photo.thumbnail and photo.video_url is None and photo.duration is None
    assert video.type == "video" and video.video_url == "https://example.com/2.mp4" and video.duration == 12


def test_parses_the_comments(client):
    with patch.object(client, "_request", return_value=COMMENTS):
        data = client.list_instagram_comments(url=REEL_URL).data
    assert (data.post.id, data.post.shortcode, data.post.url) == ("3123456789012345678", "DExample123", REEL_URL)
    assert data.total_found == 2 and data.next_cursor is None
    comment, gif = data.comments
    assert comment.text == "Great run" and comment.likes == 3
    assert comment.published_at == datetime(2026, 11, 20, 19, 5, tzinfo=timezone.utc)
    assert comment.author == "example_fan" and comment.author_url and comment.author_verified is False
    assert gif.text == "" and gif.gif_url == "https://example.com/run.gif"
    assert gif.likes is None and gif.author is None and gif.published_at is None


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

ERRORS = [
    ("search_instagram", {"query": "football", "mode": "latest"}, 400, "invalid_parameter", BadRequestError),
    ("search_instagram", {"cursor": "altered"}, 400, "invalid_cursor", BadRequestError),
    ("search_instagram", {"query": "football"}, 402, "insufficient_credits", InsufficientCreditsError),
    ("search_instagram", {"query": "football"}, 502, "instagram_unavailable", ServerError),
    ("get_instagram_profile", {"username": USER}, 404, "profile_not_found", NotFoundError),
    ("get_instagram_profile", {"username": "not a name"}, 400, "invalid_parameter", BadRequestError),
    ("get_instagram_profile", {"username": USER}, 502, "instagram_unavailable", ServerError),
    ("list_instagram_posts", {"username": USER}, 403, "profile_private", AccessDeniedError),
    ("list_instagram_posts", {"username": USER}, 404, "profile_not_found", NotFoundError),
    ("list_instagram_reels", {"username": USER}, 403, "profile_private", AccessDeniedError),
    ("list_instagram_reels", {"cursor": "altered"}, 400, "invalid_cursor", BadRequestError),
    ("get_instagram_post", {"url": USER_URL}, 400, "invalid_url", BadRequestError),
    ("get_instagram_post", {"url": POST_URL}, 404, "post_not_found", NotFoundError),
    ("list_instagram_comments", {"url": POST_URL}, 404, "post_not_found", NotFoundError),
    ("list_instagram_comments", {"url": POST_URL}, 502, "instagram_unavailable", ServerError),
]


@pytest.mark.parametrize("method, kwargs, status, code, exc_cls", ERRORS)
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
    sent, timeouts = [], []
    answers = {c[2]: c[4] for c in CASES}

    def api(request):
        sent.append((request.url.path, json.loads(request.content)))
        timeouts.append(request.extensions["timeout"]["read"])
        return httpx.Response(200, json=answers[request.url.path[len("/v1"):]])

    async def calls(client):
        plain = [await getattr(client, method)(**kwargs) for method, kwargs, *_ in CASES]
        for method, kwargs, *_ in CASES:
            await getattr(client, method)(**kwargs, include_usage=True)
        return plain

    results = _async_run(api, calls)
    assert [type(r) for r in results] == [c[5] for c in CASES]
    assert sent == [("/v1" + c[2], c[3]) for c in CASES] + [
        ("/v1" + c[2], {**c[3], "include_usage": True}) for c in CASES]
    assert set(timeouts) == {90.0}
    assert results[0].data.posts[0].views == 48200 and results[0].usage.total_credits == 0.0001
    assert results[-1].data.comments[0].author == "example_fan"


@pytest.mark.parametrize("method, subject", LISTS)
def test_async_a_list_needs_its_subject_or_a_cursor(method, subject):
    sent = []

    def api(request):
        sent.append(request)
        return httpx.Response(200, json=SEARCH)

    with pytest.raises(ValueError, match=f"Pass {subject}"):
        _async_run(api, lambda client: getattr(client, method)())
    assert sent == []


@pytest.mark.parametrize("method, kwargs, status, code, exc_cls", ERRORS)
def test_async_errors_map_to_the_sdk_exceptions(method, kwargs, status, code, exc_cls):
    with pytest.raises(exc_cls) as exc_info:
        _async_run(lambda request: httpx.Response(status, json=_error(code)),
                   lambda client: getattr(client, method)(**kwargs))
    assert type(exc_info.value) is exc_cls
    assert exc_info.value.status_code == status and exc_info.value.error_code == code
