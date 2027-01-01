"""Unit tests for `translate_to` on captions and transcriptions, sync and async clients (mocked HTTP)."""

import asyncio
import json
from unittest.mock import patch

import httpx
import pytest
import requests

from vidnavigator import AsyncVidNavigatorClient, BadRequestError, VidNavigatorClient
from vidnavigator.models import (
    TranscribeAllVideosResponse,
    TranscriptResponse,
    TranscriptTranslation,
    TranslationError,
)

from .helpers import accepted, job
from .test_speakers import transcribe_async, transcribe_sync

BASE = "https://api.test/v1"
VIDEO_URL = "https://example.com/v"

VIDEO_INFO = {"title": "Interview", "duration": 6.0}
ENGLISH = [{"text": "Who is with us?", "start": 0.0, "end": 1.5, "speaker": "A"},
           {"text": "Hi.", "start": 1.6, "end": 2.0, "speaker": "B"}]
FRENCH = [{**ENGLISH[0], "text": "Qui est avec nous ?"}, {**ENGLISH[1], "text": "Salut."}]
TRANSLATION = {"language": "fr", "source_language": "en", "transcript": FRENCH}
TRANSLATION_ERROR = {
    "error": "translation_not_available",
    "message": "The transcript could not be translated this time. It is returned in its own language.",
}


def captions_sync(answer, status=200, **params):
    """One `get_transcript` with the sync client: the body as it leaves, and the response or the error."""
    client = VidNavigatorClient(api_key="test_key", base_url=BASE)
    sent = []

    def send(request, **_):
        assert (request.method, request.url) == ("POST", f"{BASE}/transcript")
        sent.append(json.loads(request.body))
        response = requests.Response()
        response.status_code = status
        response._content = json.dumps(answer).encode()
        return response

    with patch.object(client.session, "send", side_effect=send):
        try:
            return sent[0] if sent else None, client.get_transcript(video_url=VIDEO_URL, **params), sent
        except BadRequestError as exc:
            return None, exc, sent


def captions_async(answer, status=200, **params):
    """The same with the async client."""
    sent = []

    def api(request):
        assert (request.method, str(request.url)) == ("POST", f"{BASE}/transcript")
        sent.append(json.loads(request.content))
        return httpx.Response(status, json=answer)

    async def go():
        http = httpx.AsyncClient(transport=httpx.MockTransport(api))
        async with AsyncVidNavigatorClient(api_key="test_key", base_url=BASE, http_client=http) as client:
            try:
                return await client.get_transcript(video_url=VIDEO_URL, **params)
            except BadRequestError as exc:
                return exc

    return None, asyncio.run(go()), sent


def found(**data):
    return {"status": "success", "data": {"video_info": VIDEO_INFO, "transcript": ENGLISH, **data}}


both_captions = pytest.mark.parametrize("captions", [captions_sync, captions_async], ids=["sync", "async"])
both_clients = pytest.mark.parametrize("transcribe", [transcribe_sync, transcribe_async], ids=["sync", "async"])
both_methods = pytest.mark.parametrize("method", ["transcribe_video", "submit_transcribe_video"])
not_asked = pytest.mark.parametrize("params", [{}, {"translate_to": None}], ids=["left out", "None"])


# ---------------------------------------------------------------------------
# What is sent
# ---------------------------------------------------------------------------

@both_captions
def test_captions_send_the_language_asked(captions):
    _, _, sent = captions(found(translation=TRANSLATION), translate_to="fr", language="en")
    assert sent == [{
        "video_url": VIDEO_URL, "metadata_only": False, "fallback_to_metadata": False, "transcript_text": False,
        "include_usage": False, "language": "en", "translate_to": "fr",
    }]


@both_captions
@not_asked
def test_captions_send_nothing_more_otherwise(captions, params):
    _, _, sent = captions(found(), **params)
    assert sent == [{
        "video_url": VIDEO_URL, "metadata_only": False, "fallback_to_metadata": False, "transcript_text": False,
        "include_usage": False,
    }]


@both_clients
@both_methods
def test_a_transcription_sends_the_language_asked(transcribe, method):
    body, _ = transcribe(found(translation=TRANSLATION)["data"], method, translate_to="fr", include_speakers=True)
    assert body == {"video_url": VIDEO_URL, "transcript_text": False, "all_videos": False, "include_speakers": True,
                    "translate_to": "fr"}


@both_clients
@both_methods
@not_asked
def test_a_transcription_sends_nothing_more_otherwise(transcribe, method, params):
    body, _ = transcribe(found()["data"], method, **params)
    assert body == {"video_url": VIDEO_URL, "transcript_text": False, "all_videos": False}


def test_the_operation_object_takes_it():
    client = VidNavigatorClient(api_key="test_key")
    responses = [accepted("transcribe"), job("transcribe", "completed", result=found(translation=TRANSLATION)["data"])]
    with patch.object(client, "_request", side_effect=responses) as req:
        resp = client.transcribe(video_url=VIDEO_URL, translate_to="fr")
    assert req.call_args_list[0][1]["json_body"]["translate_to"] == "fr"
    assert resp.data.translation.language == "fr"


# ---------------------------------------------------------------------------
# What is received
# ---------------------------------------------------------------------------

def translated_ways(data, **params):
    """The same answer through the four ways to ask for it."""
    yield captions_sync({"status": "success", "data": data}, **params)[1]
    yield captions_async({"status": "success", "data": data}, **params)[1]
    yield transcribe_sync(data, **params)[1]
    yield transcribe_async(data, **params)[1]


def test_the_translation_comes_beside_the_transcript():
    for resp in translated_ways(found(translation=TRANSLATION)["data"], translate_to="fr"):
        assert isinstance(resp, TranscriptResponse) and isinstance(resp.data.translation, TranscriptTranslation)
        assert [s.text for s in resp.data.transcript] == ["Who is with us?", "Hi."]
        assert [(s.start, s.end, s.speaker, s.text) for s in resp.data.translation.transcript] == [
            (0.0, 1.5, "A", "Qui est avec nous ?"), (1.6, 2.0, "B", "Salut.")]
        assert (resp.data.translation.language, resp.data.translation.source_language) == ("fr", "en")
        assert resp.data.translation_error is None


def test_plain_text_is_translated_as_plain_text():
    data = {"video_info": VIDEO_INFO, "transcript": "Hi.",
            "translation": {"language": "fr", "source_language": None, "transcript": "Salut."}}
    for resp in translated_ways(data, translate_to="fr", transcript_text=True):
        assert (resp.data.transcript, resp.data.translation.transcript) == ("Hi.", "Salut.")
        assert resp.data.translation.source_language is None


def test_a_translation_that_failed_leaves_the_transcript():
    for resp in translated_ways(found(translation_error=TRANSLATION_ERROR)["data"], translate_to="fr"):
        assert resp.data.translation is None and isinstance(resp.data.translation_error, TranslationError)
        assert resp.data.translation_error.error == "translation_not_available"
        assert resp.data.translation_error.message == TRANSLATION_ERROR["message"]
        assert len(resp.data.transcript) == 2


def test_without_the_option_the_result_is_what_it_was():
    for resp in translated_ways(found()["data"]):
        assert resp.data.translation is None and resp.data.translation_error is None
        assert [s.text for s in resp.data.transcript] == ["Who is with us?", "Hi."]


@both_clients
def test_each_video_of_a_carousel_has_its_own(transcribe):
    result = {"carousel_info": {"video_count": 2}, "videos": [
        {"index": 1, "status": "success", "transcript": ENGLISH, "translation": TRANSLATION},
        {"index": 2, "status": "success", "transcript": ENGLISH, "translation_error": TRANSLATION_ERROR}]}
    body, resp = transcribe(result, all_videos=True, translate_to="fr")
    assert body["all_videos"] is True and body["translate_to"] == "fr"
    assert isinstance(resp, TranscribeAllVideosResponse)
    first, second = resp.data.videos
    assert first.translation.transcript[1].text == "Salut." and first.translation_error is None
    assert second.translation is None and second.translation_error.error == "translation_not_available"


@both_captions
def test_a_language_not_offered_is_a_bad_request(captions):
    refusal = {"status": "error", "error": "invalid_translate_to", "message": "translate_to must be one of ..."}
    _, exc, _ = captions(refusal, status=400, translate_to="zz")
    assert isinstance(exc, BadRequestError)
    assert exc.status_code == 400 and exc.error_code == "invalid_translate_to"
