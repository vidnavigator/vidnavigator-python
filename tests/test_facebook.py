"""Unit tests for the four Facebook routes (/facebook/*), sync and async clients (mocked HTTP).

The answers have the shape of the API's; names, ids and numbers are made up.
"""

import asyncio
import json
from datetime import date, datetime, timedelta, timezone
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
from vidnavigator.models import (
    FacebookCommentsResponse,
    FacebookPostResponse,
    FacebookPostsResponse,
    FacebookSearchResponse,
)

BASE = "https://api.test/v1"
PAGE_URL = "https://www.facebook.com/example.page"
POST_URL = "https://www.facebook.com/example.page/posts/123456789012345"

AUTHOR = {"id": "100000000000001", "name": "Example Page", "url": PAGE_URL,
          "avatar_url": "https://example.com/avatar.jpg"}
PHOTO = {"type": "photo", "id": "234567890123456", "url": "https://www.facebook.com/photo/?fbid=234567890123456",
         "image_url": "https://example.com/photo.jpg", "video_url": None, "duration": None,
         "description": "May be an image of a street"}
VIDEO = {"type": "video", "id": "234567890123457", "url": "https://www.facebook.com/reel/234567890123457/",
         "image_url": "https://example.com/picture.jpg", "video_url": "https://example.com/video.mp4",
         "duration": 22.5, "description": None}
LINK = {"type": "link", "id": None, "url": "https://example.com/article", "image_url": None, "video_url": None,
        "duration": None, "description": "Title of an example article"}
POST = {
    "id": "123456789012345",
    "url": POST_URL,
    "text": "Example text of a post.",
    "published_at": "2026-12-26T18:30:00Z",
    "author": AUTHOR,
    "group": {"id": "345678901234567", "name": "Example Group",
              "url": "https://www.facebook.com/groups/345678901234567/"},
    "reactions_count": 134,
    "reactions": {"like": 120, "love": 14},
    "comments_count": 42,
    "shares_count": 9,
    "views_count": 5120,
    "attachments": [PHOTO, VIDEO, LINK],
    "shared_post": {
        "id": "123456789012340", "url": "https://www.facebook.com/example.user/posts/123456789012340",
        "text": "Example text of a shared post.", "published_at": "2026-12-25T09:00:00Z",
        "author": {"id": "100000000000002", "name": "Example User", "url": None, "avatar_url": None},
        "attachments": [LINK],
    },
}
# A post of which Facebook gives nothing but its ID: the other fields are null, never left out.
BARE_POST = {
    "id": "123456789012346", "url": None, "text": "", "published_at": None, "author": None, "group": None,
    "reactions_count": None, "reactions": {}, "comments_count": None, "shares_count": None, "views_count": None,
    "attachments": [], "shared_post": None,
}
COMMENT = {
    "id": "456789012345678", "url": f"{POST_URL}?comment_id=456789012345678", "text": "Example text of a comment.",
    "published_at": "2026-12-26T19:05:00Z", "language": "en",
    "author": {"id": "pfbid0ExampleExampleExample", "name": "Example User", "url": None, "avatar_url": None},
    "reactions_count": 3, "reactions": {"like": 2, "haha": 1}, "replies_count": 1, "depth": 0, "parent_id": None,
    "attachments": [],
}
REPLY = {
    "id": "456789012345679", "url": None, "text": "", "published_at": "2026-12-26T19:10:00Z", "language": None,
    "author": None, "reactions_count": 0, "reactions": {}, "replies_count": 0, "depth": 1,
    "parent_id": "456789012345678", "attachments": [PHOTO],
}
USAGE = {"charges": [{"service_type": "residential_request", "quantity": 1.0, "credits": 0.005}],
         "total_credits": 0.005}


def ok(data, usage=False):
    body = {"status": "success", "data": data}
    if usage:
        body["usage"] = USAGE
    return body


SEARCH = ok({"query": "example words", "sort": "latest", "match": "broad", "country": "FR",
             "posts": [POST, BARE_POST], "total_found": 2, "next_cursor": "CUR2"}, usage=True)
POSTS = ok({"source": {"type": "page", "id": "100000000000001", "name": "Example Page", "url": PAGE_URL},
            "posts": [POST], "total_found": 1, "next_cursor": None})
ONE_POST = ok({"post": POST})
COMMENTS = ok({"post": {"id": "123456789012345", "url": POST_URL, "comments_count": 42}, "sort": "top",
               "comments": [COMMENT, REPLY], "total_found": 2, "next_cursor": "CUR2"})

# (method, kwargs, path, body sent, answer, model)
CASES = [
    ("search_facebook", {"query": "example words"}, "/facebook/search", {"query": "example words"}, SEARCH,
     FacebookSearchResponse),
    ("search_facebook",
     {"query": "example words", "sort": "top", "match": "all_words", "max_results": 50,
      "after_datetime": "2026-12-26T08:00:00Z", "before_datetime": "2026-12-27", "country": "ca",
      "location_id": "123456789012345"},
     "/facebook/search",
     {"query": "example words", "sort": "top", "match": "all_words", "max_results": 50,
      "after_datetime": "2026-12-26T08:00:00Z", "before_datetime": "2026-12-27", "country": "ca",
      "location_id": "123456789012345"},
     SEARCH, FacebookSearchResponse),
    ("search_facebook", {"cursor": "CUR1"}, "/facebook/search", {"cursor": "CUR1"}, SEARCH, FacebookSearchResponse),
    ("list_facebook_posts", {"url": PAGE_URL}, "/facebook/posts", {"url": PAGE_URL}, POSTS, FacebookPostsResponse),
    ("list_facebook_posts",
     {"url": "example.page", "max_results": 20, "after_datetime": "2026-12-01", "before_datetime": "2026-12-27"},
     "/facebook/posts",
     {"url": "example.page", "max_results": 20, "after_datetime": "2026-12-01", "before_datetime": "2026-12-27"},
     POSTS, FacebookPostsResponse),
    ("list_facebook_posts", {"cursor": "CUR1", "max_results": 100}, "/facebook/posts",
     {"cursor": "CUR1", "max_results": 100}, POSTS, FacebookPostsResponse),
    ("get_facebook_post", {"url": POST_URL}, "/facebook/post", {"url": POST_URL}, ONE_POST, FacebookPostResponse),
    ("list_facebook_comments", {"url": POST_URL}, "/facebook/comments", {"url": POST_URL}, COMMENTS,
     FacebookCommentsResponse),
    ("list_facebook_comments", {"url": POST_URL, "sort": "latest", "include_replies": False, "max_results": 200},
     "/facebook/comments", {"url": POST_URL, "sort": "latest", "include_replies": False, "max_results": 200},
     COMMENTS, FacebookCommentsResponse),
    ("list_facebook_comments", {"cursor": "CUR1"}, "/facebook/comments", {"cursor": "CUR1"}, COMMENTS,
     FacebookCommentsResponse),
]
IDS = [f"{c[0]}-{i}" for i, c in enumerate(CASES)]
LISTS = ["search_facebook", "list_facebook_posts", "list_facebook_comments"]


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
def test_sends_only_the_given_fields(client, method, kwargs, path, body, answer, model):
    with patch.object(client, "_request", return_value=answer) as req:
        result = getattr(client, method)(**kwargs)
        getattr(client, method)(**kwargs, include_usage=True)
    first, second = req.call_args_list
    assert first.args == ("POST", path) and second.args == ("POST", path)
    assert first.kwargs == {"json_body": body, "min_timeout": 120.0}
    assert second.kwargs["json_body"] == {**body, "include_usage": True}
    assert isinstance(result, model)


@pytest.mark.parametrize("method, first", [
    ("search_facebook", {"query": "example words"}), ("list_facebook_posts", {"url": PAGE_URL}),
])
def test_dates_can_be_python_objects(client, method, first):
    after = datetime(2026, 12, 26, 8, 0, tzinfo=timezone(timedelta(hours=1)))
    with patch.object(client, "_request", return_value=SEARCH if method == "search_facebook" else POSTS) as req:
        getattr(client, method)(**first, after_datetime=after, before_datetime=date(2026, 12, 27))
    # A date is sent as a day alone, which the API includes whole.
    assert req.call_args.kwargs["json_body"] == {
        **first, "after_datetime": "2026-12-26T08:00:00+01:00", "before_datetime": "2026-12-27"}


@pytest.mark.parametrize("method", LISTS)
def test_a_list_needs_its_subject_or_a_cursor(client, method):
    with patch.object(client, "_request") as req:
        with pytest.raises(ValueError, match="cursor"):
            getattr(client, method)()
        with pytest.raises(ValueError, match="cursor"):
            getattr(client, method)(max_results=5)
    req.assert_not_called()


def test_a_post_needs_its_url(client):
    with pytest.raises(TypeError):
        client.get_facebook_post()


@pytest.mark.parametrize("method", LISTS + ["get_facebook_post"])
def test_the_inputs_are_keyword_only(client, method):
    with pytest.raises(TypeError):
        getattr(client, method)(POST_URL)


@pytest.mark.parametrize("own, expected", [(30, 120.0), (300, 300)])
def test_the_client_waits_two_minutes_or_its_own_longer_timeout(own, expected):
    client = VidNavigatorClient(api_key="test_key", timeout=own)
    with patch.object(client.session, "request", return_value=_response(200, SEARCH)) as req:
        client.search_facebook(query="example words")
    assert req.call_args.kwargs["timeout"] == expected


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------

def _check_the_whole_post(post):
    assert post.id == "123456789012345" and post.url == POST_URL and post.text == "Example text of a post."
    assert post.published_at == datetime(2026, 12, 26, 18, 30, tzinfo=timezone.utc)
    assert post.author.id == "100000000000001" and post.author.name == "Example Page"
    assert post.author.url == PAGE_URL and post.author.avatar_url == "https://example.com/avatar.jpg"
    assert post.group.id == "345678901234567" and post.group.name == "Example Group" and post.group.url
    assert (post.reactions_count, post.comments_count, post.shares_count, post.views_count) == (134, 42, 9, 5120)
    # The types Facebook does not detail are None.
    assert post.reactions.like == 120 and post.reactions.love == 14 and post.reactions.angry is None
    photo, video, link = post.attachments
    assert photo.type == "photo" and photo.image_url and photo.video_url is None and photo.duration is None
    assert photo.description == "May be an image of a street"
    assert video.type == "video" and video.duration == 22.5 and video.video_url == "https://example.com/video.mp4"
    assert link.type == "link" and link.id is None and link.description == "Title of an example article"
    shared = post.shared_post
    assert shared.id == "123456789012340" and shared.text == "Example text of a shared post."
    assert shared.published_at == datetime(2026, 12, 25, 9, 0, tzinfo=timezone.utc)
    assert shared.author.name == "Example User" and shared.author.url is None
    assert shared.attachments[0].url == "https://example.com/article"


def test_parses_a_whole_post(client):
    with patch.object(client, "_request", return_value=ONE_POST):
        resp = client.get_facebook_post(url=POST_URL)
    _check_the_whole_post(resp.data.post)
    assert resp.usage is None


def test_parses_a_search_and_a_post_with_null_fields(client):
    with patch.object(client, "_request", return_value=SEARCH):
        resp = client.search_facebook(query="example words", include_usage=True)
    data = resp.data
    assert (data.query, data.sort, data.match, data.country) == ("example words", "latest", "broad", "FR")
    assert data.total_found == 2 and data.next_cursor == "CUR2" and resp.usage.total_credits == 0.005
    whole, bare = data.posts
    _check_the_whole_post(whole)
    assert bare.id == "123456789012346" and bare.text == "" and bare.attachments == []
    assert bare.reactions.like is None
    for name in ("url", "published_at", "author", "group", "reactions_count", "comments_count", "shares_count",
                 "views_count", "shared_post"):
        assert getattr(bare, name) is None, name


@pytest.mark.parametrize("source", [
    {"type": "page", "id": "100000000000001", "name": "Example Page", "url": PAGE_URL},
    {"type": "group", "id": "345678901234567", "name": None,
     "url": "https://www.facebook.com/groups/345678901234567/"},
])
def test_parses_the_posts_of_a_source(client, source):
    raw = ok({**POSTS["data"], "source": source})
    with patch.object(client, "_request", return_value=raw):
        data = client.list_facebook_posts(url=source["url"]).data
    assert (data.source.type, data.source.id, data.source.name, data.source.url) == tuple(source.values())
    assert data.posts[0].id == "123456789012345" and data.total_found == 1 and data.next_cursor is None


def test_parses_a_comment_and_its_reply(client):
    with patch.object(client, "_request", return_value=COMMENTS):
        data = client.list_facebook_comments(url=POST_URL).data
    assert data.post.id == "123456789012345" and data.post.url == POST_URL and data.post.comments_count == 42
    assert data.sort == "top" and data.total_found == 2 and data.next_cursor == "CUR2"
    comment, reply = data.comments
    assert comment.depth == 0 and comment.parent_id is None and comment.replies_count == 1
    assert comment.published_at == datetime(2026, 12, 26, 19, 5, tzinfo=timezone.utc) and comment.language == "en"
    assert comment.author.id.startswith("pfbid") and comment.author.url is None
    assert comment.reactions_count == 3 and comment.reactions.haha == 1
    assert reply.depth == 1 and reply.parent_id == comment.id
    assert reply.text == "" and reply.url is None and reply.language is None and reply.author is None
    assert reply.reactions_count == 0 and reply.reactions.like is None and reply.attachments[0].type == "photo"


def test_the_post_of_a_comments_list_can_have_no_url_and_no_count(client):
    raw = ok({"post": {"id": "123456789012345", "url": None, "comments_count": None}, "sort": "latest",
              "comments": [], "total_found": 0, "next_cursor": None})
    with patch.object(client, "_request", return_value=raw):
        data = client.list_facebook_comments(url=POST_URL, sort="latest").data
    assert data.post.url is None and data.post.comments_count is None and data.comments == []


def test_an_empty_page_can_have_a_next_one(client):
    empty = ok({**SEARCH["data"], "posts": [], "total_found": 0, "next_cursor": "CUR2"})
    last = ok({**SEARCH["data"], "posts": [POST], "total_found": 1, "next_cursor": None})
    with patch.object(client, "_request", side_effect=[empty, last]) as req:
        page = client.search_facebook(query="example words", match="all_words")
        posts = list(page.data.posts)
        while page.data.next_cursor:
            page = client.search_facebook(cursor=page.data.next_cursor)
            posts.extend(page.data.posts)
    assert [post.id for post in posts] == ["123456789012345"]
    assert [c.kwargs["json_body"] for c in req.call_args_list] == [
        {"query": "example words", "match": "all_words"}, {"cursor": "CUR2"}]


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

ERRORS = [
    ("search_facebook", {"query": "example words"}, 400, "missing_parameter", BadRequestError),
    ("search_facebook", {"query": "example words", "sort": "oldest"}, 400, "invalid_parameter", BadRequestError),
    ("search_facebook", {"cursor": "altered"}, 400, "invalid_cursor", BadRequestError),
    ("search_facebook", {"query": "example words"}, 402, "insufficient_credits", InsufficientCreditsError),
    ("search_facebook", {"query": "example words"}, 502, "facebook_unavailable", ServerError),
    ("list_facebook_posts", {"url": PAGE_URL}, 404, "source_not_found", NotFoundError),
    ("list_facebook_posts", {"url": PAGE_URL}, 404, "source_not_public", NotFoundError),
    ("list_facebook_posts", {"url": POST_URL}, 400, "invalid_url", BadRequestError),
    ("list_facebook_posts", {"url": PAGE_URL}, 502, "facebook_unavailable", ServerError),
    ("get_facebook_post", {"url": POST_URL}, 404, "post_not_found", NotFoundError),
    ("get_facebook_post", {"url": "https://example.com"}, 400, "invalid_url", BadRequestError),
    ("get_facebook_post", {"url": POST_URL}, 502, "facebook_unavailable", ServerError),
    ("list_facebook_comments", {"url": POST_URL}, 404, "post_not_found", NotFoundError),
    ("list_facebook_comments", {"cursor": "altered"}, 400, "invalid_cursor", BadRequestError),
    ("list_facebook_comments", {"url": POST_URL}, 502, "facebook_unavailable", ServerError),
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
        return [
            await getattr(client, method)(**kwargs) for method, kwargs, *_ in CASES
        ]

    results = _async_run(api, calls)
    assert [type(r) for r in results] == [c[5] for c in CASES]
    assert sent == [("/v1" + c[2], c[3]) for c in CASES]
    assert set(timeouts) == {120.0}
    _check_the_whole_post(results[0].data.posts[0])
    assert results[0].data.posts[1].author is None
    assert results[-1].data.comments[1].parent_id == results[-1].data.comments[0].id


def test_async_dates_and_include_usage():
    sent = []

    def api(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=SEARCH)

    found = _async_run(api, lambda client: client.search_facebook(
        query="example words", before_datetime=date(2026, 12, 27), include_usage=True))
    assert found.usage.total_credits == 0.005
    assert sent == [{"query": "example words", "before_datetime": "2026-12-27", "include_usage": True}]


@pytest.mark.parametrize("method", LISTS)
def test_async_a_list_needs_its_subject_or_a_cursor(method):
    sent = []

    def api(request):
        sent.append(request)
        return httpx.Response(200, json=SEARCH)

    with pytest.raises(ValueError, match="cursor"):
        _async_run(api, lambda client: getattr(client, method)())
    assert sent == []


@pytest.mark.parametrize("method, kwargs, status, code, exc_cls", ERRORS)
def test_async_errors_map_to_the_sdk_exceptions(method, kwargs, status, code, exc_cls):
    with pytest.raises(exc_cls) as exc_info:
        _async_run(lambda request: httpx.Response(status, json=_error(code)),
                   lambda client: getattr(client, method)(**kwargs))
    assert type(exc_info.value) is exc_cls
    assert exc_info.value.status_code == status and exc_info.value.error_code == code
