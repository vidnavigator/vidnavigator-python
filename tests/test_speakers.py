"""Unit tests for `include_speakers` on transcriptions and watched videos, sync and async clients (mocked HTTP)."""

import asyncio
import json
from unittest.mock import patch

import httpx
import pytest

from vidnavigator import AsyncVidNavigatorClient, VidNavigatorClient
from vidnavigator.models import (
    FileResponse,
    SpeakersError,
    TranscribeAllVideosResponse,
    TranscriptResponse,
    WatchResponse,
)

from .helpers import accepted, job

BASE = "https://api.test/v1"
VIDEO_URL = "https://example.com/v"

VIDEO_INFO = {"title": "Interview", "duration": 6.0}
PLAIN = [{"text": "Who is with us?", "start": 0.0, "end": 1.5}, {"text": "Hi.", "start": 1.6, "end": 2.0}]
LABELLED = [{**PLAIN[0], "speaker": "A"}, {**PLAIN[1], "speaker": "B"}]
SPEAKERS_ERROR = {
    "error": "speakers_not_available",
    "message": "The speakers of this video could not be told apart. The transcript is returned without speaker labels.",
}
SCENES = [{"start": 0.0, "end": 6.0, "description": "Two people talk in a studio.", "on_screen_text": "INTERVIEW"}]


def run_sync(operation, result, method, params):
    """One job with the sync client: the body it submitted and the response."""
    client = VidNavigatorClient(api_key="test_key")
    responses = [accepted(operation), job(operation, "completed", result=result)]
    with patch.object(client, "_request", side_effect=responses) as req:
        returned = getattr(client, method)(video_url=VIDEO_URL, **params)
        resp = returned.result() if method.startswith("submit_") else returned
    assert req.call_args_list[0][0] == ("POST", f"/{operation}/async")
    return req.call_args_list[0][1]["json_body"], resp


def run_async(operation, result, method, params):
    """The same with the async client."""
    submitted = []

    def api(request):
        if request.method == "POST":
            assert request.url.path == f"/v1/{operation}/async"
            submitted.append(json.loads(request.content))
            return httpx.Response(202, json=accepted(operation))
        return httpx.Response(200, json=job(operation, "completed", result=result))

    async def go():
        http = httpx.AsyncClient(transport=httpx.MockTransport(api))
        async with AsyncVidNavigatorClient(api_key="test_key", base_url=BASE, http_client=http) as client:
            returned = await getattr(client, method)(video_url=VIDEO_URL, **params)
            return await returned.result() if method.startswith("submit_") else returned

    resp = asyncio.run(go())
    return submitted[0], resp


def transcribe_sync(result, method="transcribe_video", **params):
    return run_sync("transcribe", result, method, params)


def transcribe_async(result, method="transcribe_video", **params):
    return run_async("transcribe", result, method, params)


def watch_sync(result, method="watch_video", **params):
    return run_sync("watch", result, method, params)


def watch_async(result, method="watch_video", **params):
    return run_async("watch", result, method, params)


both_clients = pytest.mark.parametrize("transcribe", [transcribe_sync, transcribe_async], ids=["sync", "async"])
both_methods = pytest.mark.parametrize("method", ["transcribe_video", "submit_transcribe_video"])
both_watch_clients = pytest.mark.parametrize("watch", [watch_sync, watch_async], ids=["sync", "async"])
both_watch_methods = pytest.mark.parametrize("method", ["watch_video", "submit_watch_video"])


# ---------------------------------------------------------------------------
# What is sent
# ---------------------------------------------------------------------------

@both_clients
@both_methods
@pytest.mark.parametrize("value", [True, False])
def test_include_speakers_is_sent_when_given(transcribe, method, value):
    body, _ = transcribe({"video_info": VIDEO_INFO, "transcript": LABELLED}, method, include_speakers=value)
    assert body == {
        "video_url": VIDEO_URL, "transcript_text": False, "all_videos": False, "include_speakers": value,
    }


@both_clients
@both_methods
@pytest.mark.parametrize("params", [{}, {"include_speakers": None}], ids=["left out", "None"])
def test_include_speakers_is_not_sent_otherwise(transcribe, method, params):
    body, _ = transcribe({"video_info": VIDEO_INFO, "transcript": PLAIN}, method, **params)
    assert body == {"video_url": VIDEO_URL, "transcript_text": False, "all_videos": False}


def test_operation_object_takes_include_speakers():
    client = VidNavigatorClient(api_key="test_key")
    with patch.object(client, "_request", return_value=accepted("transcribe")) as req:
        client.transcribe.submit(video_url=VIDEO_URL, include_speakers=True)
    assert req.call_args[1]["json_body"]["include_speakers"] is True

    responses = [accepted("transcribe"),
                 job("transcribe", "completed", result={"video_info": VIDEO_INFO, "transcript": LABELLED})]
    with patch.object(client, "_request", side_effect=responses) as req:
        resp = client.transcribe(video_url=VIDEO_URL, include_speakers=True)
    assert req.call_args_list[0][1]["json_body"]["include_speakers"] is True
    assert resp.data.transcript[1].speaker == "B"


# ---------------------------------------------------------------------------
# What is received
# ---------------------------------------------------------------------------

@both_clients
def test_segments_carry_their_speaker(transcribe):
    _, resp = transcribe({"video_info": VIDEO_INFO, "transcript": LABELLED}, include_speakers=True)
    assert isinstance(resp, TranscriptResponse)
    assert [(s.speaker, s.text) for s in resp.data.transcript] == [("A", "Who is with us?"), ("B", "Hi.")]
    assert resp.data.speakers_error is None and resp.data.transcript_error is None


@both_clients
def test_plain_text_keeps_one_line_per_turn(transcribe):
    text = "A: Who is with us?\nB: Hi."
    body, resp = transcribe(
        {"video_info": VIDEO_INFO, "transcript": text}, include_speakers=True, transcript_text=True)
    assert body["transcript_text"] is True and body["include_speakers"] is True
    assert resp.data.transcript == text


@both_clients
def test_speakers_error(transcribe):
    result = {"video_info": VIDEO_INFO, "transcript": PLAIN, "speakers_error": SPEAKERS_ERROR}
    _, resp = transcribe(result, include_speakers=True)
    assert resp.status == "success"
    assert isinstance(resp.data.speakers_error, SpeakersError)
    assert resp.data.speakers_error.error == "speakers_not_available"
    assert resp.data.speakers_error.message == SPEAKERS_ERROR["message"]
    assert [s.text for s in resp.data.transcript] == ["Who is with us?", "Hi."]
    assert all(s.speaker is None for s in resp.data.transcript)


@both_clients
def test_carousel_labels_and_error_are_per_video(transcribe):
    result = {"carousel_info": {"video_count": 2}, "videos": [
        {"index": 1, "status": "success", "transcript": LABELLED},
        {"index": 2, "status": "success", "transcript": PLAIN, "speakers_error": SPEAKERS_ERROR},
    ]}
    body, resp = transcribe(result, all_videos=True, include_speakers=True)
    assert body["all_videos"] is True and body["include_speakers"] is True
    assert isinstance(resp, TranscribeAllVideosResponse)
    first, second = resp.data.videos
    assert [s.speaker for s in first.transcript] == ["A", "B"] and first.speakers_error is None
    assert [s.speaker for s in second.transcript] == [None, None]
    assert second.speakers_error.error == "speakers_not_available"


@both_clients
def test_without_the_option_the_result_is_what_it_was(transcribe):
    _, resp = transcribe({"video_info": VIDEO_INFO, "transcript": PLAIN})
    assert [(s.text, s.start, s.end) for s in resp.data.transcript] == [
        ("Who is with us?", 0.0, 1.5), ("Hi.", 1.6, 2.0)]
    assert all(s.speaker is None for s in resp.data.transcript)
    assert resp.data.speakers_error is None and resp.data.transcript_error is None


# ---------------------------------------------------------------------------
# Watched videos
# ---------------------------------------------------------------------------

@both_watch_clients
@both_watch_methods
@pytest.mark.parametrize("value", [True, False])
def test_watch_sends_include_speakers_when_given(watch, method, value):
    body, _ = watch({"video_info": VIDEO_INFO, "transcript": LABELLED, "scenes": SCENES}, method,
                    include_speakers=value)
    assert body == {
        "video_url": VIDEO_URL, "include_transcript": True, "transcript_text": False, "include_speakers": value,
    }


@both_watch_clients
@both_watch_methods
@pytest.mark.parametrize("params", [{}, {"include_speakers": None}], ids=["left out", "None"])
def test_watch_does_not_send_include_speakers_otherwise(watch, method, params):
    body, _ = watch({"video_info": VIDEO_INFO, "transcript": PLAIN, "scenes": SCENES}, method, **params)
    assert body == {"video_url": VIDEO_URL, "include_transcript": True, "transcript_text": False}


def test_watch_operation_object_takes_include_speakers():
    client = VidNavigatorClient(api_key="test_key")
    with patch.object(client, "_request", return_value=accepted("watch")) as req:
        client.watch.submit(video_url=VIDEO_URL, include_speakers=True)
    assert req.call_args[1]["json_body"]["include_speakers"] is True

    result = {"video_info": VIDEO_INFO, "transcript": LABELLED, "scenes": SCENES}
    with patch.object(client, "_request",
                      side_effect=[accepted("watch"), job("watch", "completed", result=result)]) as req:
        resp = client.watch(video_url=VIDEO_URL, include_speakers=True)
    assert req.call_args_list[0][1]["json_body"]["include_speakers"] is True
    assert resp.data.transcript[1].speaker == "B"


@both_watch_clients
def test_watched_segments_carry_their_speaker(watch):
    _, resp = watch({"video_info": VIDEO_INFO, "transcript": LABELLED, "scenes": SCENES}, include_speakers=True)
    assert isinstance(resp, WatchResponse)
    assert [(s.speaker, s.text) for s in resp.data.transcript] == [("A", "Who is with us?"), ("B", "Hi.")]
    assert resp.data.speakers_error is None and resp.data.transcript_error is None
    assert [s.description for s in resp.data.scenes] == ["Two people talk in a studio."]


@both_watch_clients
def test_watched_plain_text_keeps_one_line_per_turn(watch):
    text = "A: Who is with us?\nB: Hi."
    body, resp = watch({"video_info": VIDEO_INFO, "transcript": text, "scenes": SCENES},
                       include_speakers=True, transcript_text=True)
    assert body["transcript_text"] is True and body["include_speakers"] is True
    assert resp.data.transcript == text


@both_watch_clients
def test_watch_speakers_error(watch):
    result = {"video_info": VIDEO_INFO, "transcript": PLAIN, "speakers_error": SPEAKERS_ERROR, "scenes": SCENES}
    _, resp = watch(result, include_speakers=True)
    assert resp.status == "success"
    assert isinstance(resp.data.speakers_error, SpeakersError)
    assert resp.data.speakers_error.error == "speakers_not_available"
    assert resp.data.speakers_error.message == SPEAKERS_ERROR["message"]
    assert [s.text for s in resp.data.transcript] == ["Who is with us?", "Hi."]
    assert all(s.speaker is None for s in resp.data.transcript)
    assert len(resp.data.scenes) == 1


@both_watch_clients
def test_watch_without_the_option_is_what_it_was(watch):
    _, resp = watch({"video_info": VIDEO_INFO, "transcript": PLAIN, "scenes": SCENES})
    assert [(s.text, s.start, s.end) for s in resp.data.transcript] == [
        ("Who is with us?", 0.0, 1.5), ("Hi.", 1.6, 2.0)]
    assert all(s.speaker is None for s in resp.data.transcript)
    assert resp.data.speakers_error is None and resp.data.transcript_error is None


def test_other_transcripts_have_no_speaker():
    watched = WatchResponse(status="success", data={"video_info": VIDEO_INFO, "transcript": PLAIN})
    stored = FileResponse(status="success", data={"file_info": {"id": "f1"}, "transcript": PLAIN})
    for transcript in (watched.data.transcript, stored.data.transcript):
        assert [s.speaker for s in transcript] == [None, None]
