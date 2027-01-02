"""Unit tests for `upload_file(source_url=...)`, the link of a file in place of the file, sync and async clients
(mocked HTTP)."""

import asyncio
import json
from unittest.mock import patch

import httpx
import pytest
import requests

from vidnavigator import (
    AsyncVidNavigatorClient,
    BadRequestError,
    StorageQuotaExceededError,
    TooManyActiveJobsError,
    VidNavigatorClient,
)
from vidnavigator._core import UPLOAD_WAIT_TIMEOUT

from .test_speakers import uploaded_fields

BASE = "https://api.test/v1"
LINK = "https://example.com/recordings/meeting.mp4"
FILE_INFO = {"id": "f1", "name": "meeting.mp4", "status": "processing", "source_url": LINK}
ACCEPTED = {"status": "success", "file_id": "f1", "file_name": "meeting.mp4", "file_status": "processing",
            "message": "File link accepted successfully. Processing in progress...",
            "data": {"file_info": FILE_INFO}}


def call_sync(method, *args, answer=ACCEPTED, status=201, **params):
    """One call with the sync client: the (request, timeout) pairs as they leave, and the answer or the error."""
    client = VidNavigatorClient(api_key="test_key", base_url=BASE)
    sent = []

    def send(request, **options):
        sent.append((request, options["timeout"]))
        response = requests.Response()
        response.status_code = status
        response._content = json.dumps(answer).encode()
        return response

    with patch.object(client.session, "send", side_effect=send):
        try:
            return sent, getattr(client, method)(*args, **params)
        except Exception as exc:
            return sent, exc


def call_async(method, *args, answer=ACCEPTED, status=201, **params):
    """The same with the async client."""
    sent = []

    def api(request):
        sent.append((request, request.extensions["timeout"]["read"]))
        return httpx.Response(status, json=answer)

    async def go():
        http = httpx.AsyncClient(transport=httpx.MockTransport(api))
        async with AsyncVidNavigatorClient(api_key="test_key", base_url=BASE, http_client=http) as client:
            try:
                return await getattr(client, method)(*args, **params)
            except Exception as exc:
                return exc

    return sent, asyncio.run(go())


def sent_json(request):
    assert request.headers["Content-Type"].split(";")[0] == "application/json"
    return json.loads(request.body if isinstance(request, requests.PreparedRequest) else request.content)


both_clients = pytest.mark.parametrize("call", [call_sync, call_async], ids=["sync", "async"])


@pytest.fixture
def media(tmp_path):
    path = tmp_path / "meeting.mp4"
    path.write_bytes(b"fakevideo")
    return str(path)


# ---------------------------------------------------------------------------
# What is sent
# ---------------------------------------------------------------------------

@both_clients
def test_a_link_is_sent_as_source_url_without_a_file(call):
    ((request, _),), resp = call("upload_file", source_url=LINK)
    assert request.method == "POST" and str(request.url) == f"{BASE}/upload/file"
    assert sent_json(request) == {"source_url": LINK, "wait_for_completion": False}
    assert resp == ACCEPTED


@both_clients
def test_a_link_takes_every_other_option(call):
    ((request, _),), _ = call("upload_file", source_url=LINK, wait_for_completion=True, namespace_ids=["ns1", "ns2"],
                              include_scenes=True, include_speakers=True)
    assert sent_json(request) == {
        "source_url": LINK, "wait_for_completion": True, "namespace_ids": ["ns1", "ns2"],
        "include_scenes": True, "include_speakers": True,
    }


@both_clients
def test_waiting_for_a_link_outlasts_the_default_timeout(call):
    (waiting,), _ = call("upload_file", source_url=LINK, wait_for_completion=True)
    (at_once,), _ = call("upload_file", source_url=LINK)
    assert waiting[1] == UPLOAD_WAIT_TIMEOUT and at_once[1] < UPLOAD_WAIT_TIMEOUT


@both_clients
def test_a_file_is_sent_as_before(call, media):
    ((request, _),), _ = call("upload_file", media, namespace_ids=["ns1"], include_scenes=True)
    assert request.headers["Content-Type"].startswith("multipart/form-data")
    assert uploaded_fields(request) == {
        "wait_for_completion": "false", "namespace_ids": '["ns1"]', "include_scenes": "true",
    }


# ---------------------------------------------------------------------------
# Refused before anything is sent
# ---------------------------------------------------------------------------

@both_clients
def test_a_file_and_a_link_together_are_refused(call, media):
    sent, exc = call("upload_file", media, source_url=LINK)
    assert isinstance(exc, ValueError) and str(exc) == "Pass exactly one of file_path or source_url"
    assert sent == []


@both_clients
@pytest.mark.parametrize("params", [{}, {"source_url": None}, {"source_url": ""}, {"file_path": ""}])
def test_neither_a_file_nor_a_link_is_refused(call, params):
    sent, exc = call("upload_file", include_speakers=True, **params)
    assert isinstance(exc, ValueError) and str(exc) == "Pass exactly one of file_path or source_url"
    assert sent == []


# ---------------------------------------------------------------------------
# What the API refuses
# ---------------------------------------------------------------------------

@both_clients
@pytest.mark.parametrize("code", [
    "invalid_url", "unsupported_url", "source_url_unavailable", "invalid_file_type", "file_too_large",
])
def test_a_link_that_gives_no_file_is_a_bad_request(call, code):
    refusal = {"status": "error", "error": code, "error_code": code, "message": "Why the link is refused."}
    sent, exc = call("upload_file", source_url=LINK, answer=refusal, status=400)
    assert len(sent) == 1
    assert type(exc) is BadRequestError
    assert (exc.status_code, exc.error_code, str(exc)) == (400, code, "Why the link is refused.")


@both_clients
@pytest.mark.parametrize("method, params", [
    ("upload_file", {"source_url": LINK}), ("retry_file_processing", {"file_id": "f1"}),
])
def test_too_many_links_at_once(call, method, params):
    refusal = {"status": "error", "error": "too_many_active_jobs", "error_code": "too_many_active_jobs",
               "message": "Wait for one to finish before sending another."}
    _, exc = call(method, answer=refusal, status=429, **params)
    assert type(exc) is TooManyActiveJobsError
    assert exc.status_code == 429 and exc.error_code == "too_many_active_jobs"


@both_clients
def test_a_link_to_a_file_that_does_not_fit(call):
    refusal = {"status": "error", "error": "storage_quota_exceeded", "error_code": "storage_quota_exceeded",
               "message": "Storage quota exceeded."}
    _, exc = call("upload_file", source_url=LINK, answer=refusal, status=402)
    assert type(exc) is StorageQuotaExceededError and exc.status_code == 402


# ---------------------------------------------------------------------------
# The file, afterwards
# ---------------------------------------------------------------------------

@both_clients
def test_a_file_keeps_the_link_it_was_given_as(call):
    failed = {**FILE_INFO, "status": "failed", "error_message": "Why the file did not arrive."}
    _, resp = call("get_file", "f1", answer={"status": "success", "data": {"file_info": failed}}, status=200)
    info = resp.data.file_info
    assert (info.status, info.source_url, info.error_message) == ("failed", LINK, "Why the file did not arrive.")


@both_clients
def test_an_uploaded_file_has_no_link(call):
    uploaded = {"id": "f2", "name": "meeting.mp4", "status": "completed"}
    _, resp = call("get_file", "f2", answer={"status": "success", "data": {"file_info": uploaded}}, status=200)
    assert resp.data.file_info.source_url is None
