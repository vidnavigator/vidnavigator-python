"""Integration tests that hit the real VidNavigator API.

Require VIDNAVIGATOR_API_KEY environment variable. Skipped automatically
when the key is not set, so ``pytest tests/`` remains safe to run offline.
Set VIDNAVIGATOR_BASE_URL to test a local or staging API.

Run only integration tests:
    pytest tests/test_integration.py -v
"""

import json
import os
import time
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import pytest

from vidnavigator import (
    Job,
    TaskTimeoutError,
    AuthenticationError,
    BadRequestError,
    NotFoundError,
    VidNavigatorClient,
    VidNavigatorError,
)


def _dump(obj):
    return obj.model_dump() if hasattr(obj, "model_dump") else obj.dict()


_api_key = os.getenv("VIDNAVIGATOR_API_KEY")
_base_url = os.getenv("VIDNAVIGATOR_BASE_URL")
pytestmark = pytest.mark.skipif(not _api_key, reason="VIDNAVIGATOR_API_KEY not set")

TEST_VIDEO_URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
TEST_TIKTOK_PROFILE_URL = os.getenv("VIDNAVIGATOR_TIKTOK_PROFILE_URL")
TEST_TWEET_ID = os.getenv("VIDNAVIGATOR_TWEET_ID")
# A non-YouTube video that speech-to-text can process (e.g. a TikTok or Instagram reel).
TEST_TRANSCRIBE_URL = os.getenv("VIDNAVIGATOR_TRANSCRIBE_URL")
TEST_WATCH_URL = os.getenv("VIDNAVIGATOR_WATCH_URL")
# TikTok LIVE transcription is opt-in: it transcribes a real LIVE and uses credits.
# The room is VIDNAVIGATOR_LIVE_TRANSCRIBE_ROOM_ID when set, else one found by LIVE search.
LIVE_TRANSCRIBE_TESTS = os.getenv("VIDNAVIGATOR_LIVE_TRANSCRIBE_TESTS")
LIVE_TRANSCRIBE_ROOM_ID = os.getenv("VIDNAVIGATOR_LIVE_TRANSCRIBE_ROOM_ID")
TIKTOK_TIMEOUT_SECONDS = int(os.getenv("VIDNAVIGATOR_TIKTOK_TIMEOUT_SECONDS", "180"))
ASYNC_JOB_TIMEOUT_SECONDS = int(os.getenv("VIDNAVIGATOR_ASYNC_TIMEOUT_SECONDS", "300"))
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
TEST_VIDEO_FILE = FIXTURES_DIR / "video-test.mp4"


@pytest.fixture(scope="module")
def client():
    kwargs = {"api_key": _api_key, "timeout": 120}
    if _base_url:
        kwargs["base_url"] = _base_url
    return VidNavigatorClient(**kwargs)


# -- System ----------------------------------------------------------------

def test_health_check(client):
    health = client.health_check()
    assert health.status == "success"


def test_invalid_api_key_raises_authentication_error():
    kwargs = {"api_key": "vna_invalid_sdk_test_key"}
    if _base_url:
        kwargs["base_url"] = _base_url
    with VidNavigatorClient(**kwargs) as bad_client:
        with pytest.raises(AuthenticationError) as exc_info:
            bad_client.get_files(limit=1)
    assert exc_info.value.status_code == 401


def test_usage(client):
    resp = client.get_usage()
    d = resp.data
    assert d.credits is not None or d.storage is not None
    if d.credits:
        assert d.credits.monthly_total is not None
    if d.usage:
        dump = _dump(d.usage)
        assert isinstance(dump, dict)
    if d.channels_indexed:
        assert d.channels_indexed.used >= 0


# -- Transcript ------------------------------------------------------------

def test_transcript_segments(client):
    resp = client.get_transcript(video_url=TEST_VIDEO_URL)
    assert resp.status == "success"
    assert resp.data.video_info.title
    transcript = resp.data.transcript
    assert isinstance(transcript, list)
    assert len(transcript) > 0
    assert transcript[0].text


def test_transcript_plain_text_with_usage(client):
    resp = client.get_transcript(
        video_url=TEST_VIDEO_URL,
        transcript_text=True,
        include_usage=True,
    )
    assert isinstance(resp.data.transcript, str)
    assert len(resp.data.transcript) > 0
    if resp.usage:
        assert resp.usage.charges is not None


# -- Extraction from plain words --------------------------------------------

def test_extract_video_data_from_what_to_extract_alone(client):
    resp = client.extract_video_data(
        video_url=TEST_VIDEO_URL,
        what_to_extract="A three-sentence summary and the answer to: what is the main message of this song?",
        include_usage=True,
        timeout=ASYNC_JOB_TIMEOUT_SECONDS,
    )
    assert resp.status == "success"
    assert resp.data
    # The schema written from the request comes back, to send as `schema` next time.
    assert resp.extraction_schema and resp.extraction_schema.get("properties")


# -- Search ----------------------------------------------------------------

def test_search_youtube(client):
    resp = client.search_youtube(query="never gonna give you up", analyze=True, max_results=2)
    assert resp.status == "success"
    assert isinstance(resp.data.results, list)
    assert len(resp.data.results) > 0
    first = resp.data.results[0]
    assert first.title


def _published_years(results):
    """Publication years of the results that carry a full date (not "3 weeks ago")."""
    years = [str(r.published_date or "")[:4] for r in results]
    return [int(y) for y in years if y.isdigit()]


def test_search_youtube_duration_and_years(client):
    """`duration` is a maximum length and the years bound the publication date."""
    resp = client.search_youtube(
        query="how transformers work",
        analyze=True,
        use_enhanced_search=False,
        duration=300,
        start_year=2021,
        end_year=2023,
        max_results=4,
    )
    assert resp.status == "success"
    results = resp.data.results
    assert len(results) > 0
    assert all(r.duration <= 300 for r in results if r.duration)
    years = _published_years(results)
    assert years and all(2021 <= year <= 2023 for year in years)


def test_search_youtube_recency(client):
    """`focus="recency"` returns recent videos: published this year or the last."""
    resp = client.search_youtube(
        query="how transformers work",
        analyze=True,
        use_enhanced_search=False,
        focus="recency",
        max_results=4,
    )
    assert resp.status == "success"
    years = _published_years(resp.data.results)
    assert years and min(years) >= datetime.now().year - 1


# -- Namespaces (create -> rename -> delete) --------------------------------

def test_namespace_lifecycle(client):
    listed = client.get_namespaces()
    assert isinstance(listed.data, list)

    created = client.create_namespace(name="SDK Integration Test")
    ns_id = created.data.id
    assert ns_id

    renamed = client.update_namespace(ns_id, name="SDK Renamed")
    assert renamed.status == "success"

    deleted = client.delete_namespace(ns_id)
    assert deleted.status == "success"


# -- Extraction: video -----------------------------------------------------

def test_extract_video_data_basic(client):
    resp = client.extract_video_data(
        video_url=TEST_VIDEO_URL,
        schema={
            "type": "object",
            "properties": {
                "one_word_mood": {
                    "type": "string",
                    "description": "Single word describing the overall mood"
                },
                "has_lyrics": {
                    "type": "boolean",
                    "description": "Whether the video has spoken or sung lyrics"
                }
            }
        },
        what_to_extract="Infer mood from the lyrics/topic only.",
    )
    assert resp.status == "success"
    assert isinstance(resp.data, dict)


def test_extract_video_data_with_usage(client):
    resp = client.extract_video_data(
        video_url=TEST_VIDEO_URL,
        schema={
            "type": "object",
            "properties": {
                "single_label": {
                    "type": "string",
                    "description": "One short label for the video"
                }
            }
        },
        include_usage=True,
    )
    assert resp.status == "success"
    if resp.usage:
        assert resp.usage.charges is not None
        assert resp.usage.total_credits is not None
        tokens = resp.usage.analysis_tokens
        if tokens:
            assert tokens.total_tokens > 0


def test_extract_video_data_with_transcribe_option(client):
    resp = client.extract_video_data(
        video_url=TEST_VIDEO_URL,
        schema={
            "type": "object",
            "properties": {
                "short_summary": {
                    "type": "string",
                    "description": "A short summary of the video"
                }
            }
        },
        transcribe=False,
    )
    assert resp.status == "success"
    assert isinstance(resp.data, dict)


# -- TikTok profile scrape --------------------------------------------------

@pytest.mark.skipif(
    not TEST_TIKTOK_PROFILE_URL,
    reason="VIDNAVIGATOR_TIKTOK_PROFILE_URL not set",
)
def test_tiktok_profile_scrape_lifecycle(client):
    result = client.scrape_tiktok_profile(
        profile_url=TEST_TIKTOK_PROFILE_URL,
        max_posts=2,
        limit=5,
        timeout=TIKTOK_TIMEOUT_SECONDS,
    )
    assert result.status == "success"
    assert result.data.task_status == "completed"
    assert result.data.videos is not None
    assert result.data.pagination is not None

    if result.data.videos:
        first_video = result.data.videos[0]
        assert first_video.url
        if first_video.published_at:
            assert isinstance(first_video.published_at, datetime)
        for metric in (first_video.views, first_video.likes, first_video.reposts, first_video.comments):
            if metric is not None:
                assert isinstance(metric, int)

    if result.data.download_url:
        with urlopen(result.data.download_url) as response:
            downloaded = json.load(response)
        assert isinstance(downloaded, dict)
        assert isinstance(downloaded.get("videos", []), list)


def test_tiktok_search_lifecycle(client):
    task = client.submit_tiktok_search(
        query="ai tools",
        max_results=2,
        parallel_search_slices=1,
        sort_by="most_liked",
        published_within="this_month",
        webhook_url="",
    )
    assert isinstance(task, Job)
    assert task.task_id
    assert task.data.query == "ai tools"
    assert task.webhook_url is None

    result = task.result(limit=5, include_usage=True, timeout=TIKTOK_TIMEOUT_SECONDS)
    assert result.status == "success"
    assert result.data.task_status == "completed"
    assert result.data.is_completed
    assert result.data.error is None
    if result.data.stats:
        assert result.data.stats.sort_by in (None, "most_liked")
        assert result.data.stats.published_within in (None, "this_month")
    assert result.data.results is not None
    assert result.data.pagination is not None

    if result.data.results:
        first_result = result.data.results[0]
        assert first_result.url
        if first_result.published_at:
            assert isinstance(first_result.published_at, datetime)
        if first_result.stats:
            for metric in (
                first_result.stats.views,
                first_result.stats.likes,
                first_result.stats.comments,
                first_result.stats.shares,
                first_result.stats.collects,
            ):
                if metric is not None:
                    assert isinstance(metric, int)

    if result.data.download_url:
        with urlopen(result.data.download_url) as response:
            downloaded = json.load(response)
        assert isinstance(downloaded, dict)
        assert isinstance(downloaded.get("results", []), list)


def test_tiktok_search_rejects_private_webhook_url(client):
    with pytest.raises(BadRequestError):
        client.submit_tiktok_search(query="ai tools", webhook_url="https://127.0.0.1/hook")


def test_tiktok_search_country(client):
    result = client.search_tiktok(
        query="football", country="fr", max_results=2, webhook_url="",
        include_usage=True, timeout=TIKTOK_TIMEOUT_SECONDS,
    )
    assert result.data.task_status == "completed"
    assert result.data.country == "fr"
    assert result.data.stats.country == "fr"
    assert result.data.stats.videos_fetched is not None and result.data.stats.videos_fetched >= 1
    # No webhook was configured for this task.
    assert result.data.webhook is None
    if result.usage:
        assert result.usage.charge_for("residential_request") is not None


def test_tiktok_search_rejects_us_country(client):
    with pytest.raises(BadRequestError) as exc_info:
        client.submit_tiktok_search(query="football", country="us")
    # Keyword search reports every bad parameter as invalid_parameter.
    assert exc_info.value.error_code == "invalid_parameter"
    assert "log in" in str(exc_info.value)


def test_tiktok_live_search_lifecycle(client):
    task = client.submit_tiktok_live_search(query="gaming", max_results=5, webhook_url="")
    assert isinstance(task, Job)
    assert task.job_type == "tiktok_live_search"
    assert task.data.country == "us"
    assert task.data.include_stream_urls is True

    result = task.result(limit=5, include_usage=True, timeout=TIKTOK_TIMEOUT_SECONDS)
    assert result.data.task_status == "completed"
    assert result.data.error is None
    assert result.data.webhook is None
    stats = result.data.stats
    assert stats.country == "us" and stats.rooms_fetched is not None
    assert "transport" not in _dump(stats)
    assert result.usage is not None and result.usage.charge_for("residential_request") is not None

    rooms = result.data.results or []
    # "gaming" had 6 to 44 rooms broadcasting from the US in every test run.
    assert rooms, "no LIVE room for 'gaming' in the US"
    for room in rooms:
        assert room.id and room.url and room.url.endswith("/live")
        assert room.author and room.author.unique_id
        assert room.stats and isinstance(room.stats.viewers, int)
        assert isinstance(room.hashtags, list)
        if room.started_at:
            assert isinstance(room.started_at, datetime)
        urls = room.stream_urls
        assert urls is not None, "stream URLs are returned by default"
        assert urls.flv and urls.default_quality in urls.flv
        assert all(u.startswith("https://") for u in list(urls.flv.values()) + list(urls.hls.values()))

    if result.data.download_url:
        with urlopen(result.data.download_url) as response:
            downloaded = json.load(response)
        assert isinstance(downloaded.get("results", []), list)
        assert "transport" not in (downloaded.get("stats") or {})


def test_tiktok_live_search_without_stream_urls(client):
    result = client.search_tiktok_live(
        query="music", country="gb", max_results=3, include_stream_urls=False,
        webhook_url="", timeout=TIKTOK_TIMEOUT_SECONDS,
    )
    assert result.data.task_status == "completed"
    assert result.data.country == "gb"
    for room in result.data.results or []:
        assert room.stream_urls is None


def test_operation_object_returns_every_room(client):
    result = client.tiktok_live_search(query="gaming", max_results=5, webhook_url="",
                                       timeout=TIKTOK_TIMEOUT_SECONDS)
    assert result.data.task_status == "completed"
    assert len(result.data.results or []) == result.data.stats.results_count
    assert result.data.pagination.has_next is False
    resumed = client.tiktok_live_search.resume(result.data.task_id).result(limit=1)
    assert len(resumed.data.results or []) <= 1


def test_tiktok_live_search_rejects_unsupported_country(client):
    with pytest.raises(BadRequestError) as exc_info:
        client.submit_tiktok_live_search(query="gaming", country="cn")
    assert exc_info.value.error_code == "invalid_country"


def test_tiktok_live_room_by_id_with_comments(client):
    rooms = client.search_tiktok_live(query="gaming", max_results=5, webhook_url="",
                                      timeout=TIKTOK_TIMEOUT_SECONDS).data.results or []
    assert rooms, "no LIVE room for 'gaming' in the US"
    busiest = max(rooms, key=lambda r: (r.stats.viewers or 0))

    plain = client.get_tiktok_live_room(room_id=busiest.id, include_usage=True)
    room = plain.data.room
    assert room.id == busiest.id and room.status in ("live", "ended")
    assert plain.data.comments is None
    assert plain.usage.charge_for("residential_request").quantity == 1.0

    chat = client.get_tiktok_live_room(room_id=busiest.id, include_comments=True, comments_limit=10,
                                       include_usage=True)
    assert isinstance(chat.data.comments, list) and len(chat.data.comments) <= 10
    for comment in chat.data.comments:
        assert comment.text and comment.author and comment.author.unique_id
    expected = 2.0 if chat.data.room.is_live else 1.0
    assert chat.usage.charge_for("residential_request").quantity == expected


def test_tiktok_live_room_unknown_is_not_found(client):
    with pytest.raises(NotFoundError) as exc_info:
        client.get_tiktok_live_room(room_id="123")
    assert exc_info.value.error_code == "live_not_found"


# -- TikTok LIVE transcription (opt-in) ------------------------------------

live_transcription = pytest.mark.skipif(
    not LIVE_TRANSCRIBE_TESTS,
    reason="set VIDNAVIGATOR_LIVE_TRANSCRIBE_TESTS=1 (uses credits) to run the LIVE transcription tests",
)


def _live_room_on_air(client):
    if LIVE_TRANSCRIBE_ROOM_ID:
        return LIVE_TRANSCRIBE_ROOM_ID
    rooms = client.search_tiktok_live(query="gaming", max_results=5, include_stream_urls=False, webhook_url="",
                                      timeout=TIKTOK_TIMEOUT_SECONDS).data.results or []
    assert rooms, "no LIVE room for 'gaming' in the US"
    return max(rooms, key=lambda r: (r.stats.viewers or 0)).id


@live_transcription
def test_tiktok_live_transcription_lifecycle(client):
    room_id = _live_room_on_air(client)
    started = client.start_tiktok_live_transcription(room_id=room_id, include_partials=True, max_duration_minutes=5)
    session = started.data.session
    try:
        assert session.id and session.is_active and session.room.id == room_id
        assert session.include_partials is True and session.max_duration_minutes == 5
        assert isinstance(session.created_at, datetime)
        assert started.data.events_url.endswith(f"/tiktok/live/transcribe/events?session_id={session.id}")
        assert started.data.check_status_url.endswith(f"/tiktok/live/transcribe/{session.id}")

        # One session per room: starting it again returns the running one.
        assert client.start_tiktok_live_transcription(room_id=room_id).data.session.id == session.id
        assert session.id in [s.id for s in client.list_tiktok_live_transcriptions().data.sessions]

        # The stream of the session from its first event: `started` comes first (or `ended` if it failed).
        events = client.stream_tiktok_live_transcription_events(session.id, after=0)
        first = next(events)
        events.close()
        assert first.event in ("started", "ended") and first.session_id == session.id and first.id > 0

        page = client.get_tiktok_live_transcription(session.id, limit=5)
        assert page.data.session.id == session.id and page.data.pagination.after_seq == 0
        for segment in page.data.segments:  # a LIVE can be silent: no sentence is not a failure
            assert segment.seq >= 1 and segment.text and segment.end >= segment.start
    finally:
        stopped = client.stop_tiktok_live_transcription(session.id).data.session
    assert stopped.stop_requested or stopped.is_finished

    deadline = time.time() + 60
    state = client.get_tiktok_live_transcription(session.id, limit=1).data.session
    while not state.is_finished:
        assert time.time() < deadline, "the session did not end within a minute of the stop"
        time.sleep(1)
        state = client.get_tiktok_live_transcription(session.id, limit=1).data.session
    assert state.status in ("ended", "failed") and isinstance(state.ended_at, datetime)
    if state.status == "ended":
        assert state.end_reason in ("stopped", "live_ended")

    # Read again from its first event, the stream of a session that is over ends by itself.
    replay = list(client.stream_tiktok_live_transcription_events(session.id, after=0))
    assert replay[-1].event == "ended" and replay[-1].data["status"] == state.status
    finals = [e.segment.seq for e in replay if e.event == "final"]
    assert finals == list(range(1, len(finals) + 1))
    assert [s.seq for s in client.iter_tiktok_live_transcription_segments(session.id)] == finals


@live_transcription
def test_tiktok_live_transcription_unknown_session_is_not_found(client):
    unknown = "00000000-0000-4000-8000-000000000000"
    for call in (lambda: client.get_tiktok_live_transcription(unknown),
                 lambda: client.stop_tiktok_live_transcription(unknown),
                 lambda: next(client.stream_tiktok_live_transcription_events(unknown))):
        with pytest.raises(NotFoundError) as exc_info:
            call()
        assert exc_info.value.error_code == "session_not_found"


# -- Background jobs -------------------------------------------------------

def test_extract_video_data_blocking_runs_as_job(client):
    resp = client.extract_video_data(
        video_url=TEST_VIDEO_URL,
        schema={"type": "object", "properties": {"mood": {"type": "string", "description": "One word describing the mood"}}},
        transcribe=False,
        include_usage=True,
        timeout=ASYNC_JOB_TIMEOUT_SECONDS,
    )
    assert resp.status == "success"
    assert "mood" in resp.data
    assert resp.video_info is not None and resp.video_info.title
    if resp.usage:
        assert resp.usage.charge_for("analysis_request") is not None


def test_extract_video_job_handle_lifecycle(client):
    handle = client.submit_extract_video_data(
        video_url=TEST_VIDEO_URL,
        schema={"type": "object", "properties": {"mood": {"type": "string", "description": "One word describing the mood"}}},
        transcribe=False,
        webhook_url="",
    )
    assert isinstance(handle, Job)
    assert handle.job_type == "extract_video"
    assert handle.check_status_url.endswith(handle.task_id)
    assert handle.webhook_url is None
    assert handle.status() in ("processing", "completed")

    done = handle.wait(timeout=ASYNC_JOB_TIMEOUT_SECONDS)
    assert done.data.is_completed
    assert done.data.request["video_url"] == TEST_VIDEO_URL
    assert done.data.completed_at

    # Reading a finished job does not consume it; a fresh handle from the id sees it too.
    resumed = client.resume_job("extract_video", handle.task_id)
    assert resumed.done()
    assert resumed.result().data == done.data.result


def test_extract_invalid_schema_rejected_at_submit(client):
    with pytest.raises(BadRequestError) as exc_info:
        client.submit_extract_video_data(
            video_url=TEST_VIDEO_URL,
            schema={"mood": {"type": "NotAType", "description": "x"}},
        )
    assert exc_info.value.error_code == "invalid_schema"


def test_submit_rejects_private_webhook_url(client):
    with pytest.raises(BadRequestError):
        client.submit_transcribe_video(
            video_url="https://www.tiktok.com/@tiktok/video/1",
            webhook_url="https://127.0.0.1/hook",
        )


def test_failed_job_raises_from_error_object(client):
    """YouTube is not supported by /transcribe, so the job fails deterministically (charges reverted)."""
    handle = client.submit_transcribe_video(video_url=TEST_VIDEO_URL)

    failed = handle.wait(raise_on_failure=False, timeout=ASYNC_JOB_TIMEOUT_SECONDS)
    assert failed.data.is_failed
    assert failed.data.error.error == "unsupported_platform"
    assert failed.data.error.http_status == 400
    assert failed.usage is None

    with pytest.raises(BadRequestError) as exc_info:
        handle.result()
    assert exc_info.value.error_code == "unsupported_platform"
    assert exc_info.value.status_code == 400


def test_blocking_timeout_keeps_task_id_and_resumes(client):
    handle = client.submit_extract_video_data(
        video_url=TEST_VIDEO_URL,
        schema={"type": "object", "properties": {"mood": {"type": "string", "description": "One word describing the mood"}}},
        transcribe=False,
    )
    try:
        handle.wait(timeout=0)
    except TaskTimeoutError as exc:
        assert exc.task_id == handle.task_id
        resumed = exc.job
    else:  # finished before the first poll returned
        resumed = client.resume_job("extract_video", handle.task_id)
    assert "mood" in resumed.result(timeout=ASYNC_JOB_TIMEOUT_SECONDS).data


@pytest.mark.skipif(not TEST_TRANSCRIBE_URL, reason="VIDNAVIGATOR_TRANSCRIBE_URL not set")
def test_transcribe_video_blocking(client):
    resp = client.transcribe_video(
        video_url=TEST_TRANSCRIBE_URL,
        transcript_text=True,
        include_usage=True,
        timeout=ASYNC_JOB_TIMEOUT_SECONDS,
    )
    assert resp.data.video_info is not None
    assert isinstance(resp.data.transcript, str)
    if resp.usage:
        assert resp.usage.total_credits is not None


@pytest.mark.skipif(not TEST_WATCH_URL, reason="VIDNAVIGATOR_WATCH_URL not set")
def test_watch_video_blocking(client):
    resp = client.watch_video(
        video_url=TEST_WATCH_URL,
        include_usage=True,
        timeout=ASYNC_JOB_TIMEOUT_SECONDS,
    )
    assert resp.data.video_info is not None
    assert resp.data.scenes, "a watched video has at least one scene"
    for scene in resp.data.scenes:
        assert scene.end >= scene.start >= 0
        assert scene.description
        assert isinstance(scene.on_screen_text, str)
    assert resp.data.frames_analyzed and resp.data.frames_analyzed > 0
    # The transcript is there by default: segments, or empty with the reason.
    assert isinstance(resp.data.transcript, list)
    if not resp.data.transcript:
        assert resp.data.transcript_error is not None
    assert resp.usage is not None


@pytest.mark.skipif(not TEST_WATCH_URL, reason="VIDNAVIGATOR_WATCH_URL not set")
def test_watch_scenes_only_through_a_handle(client):
    handle = client.watch.submit(video_url=TEST_WATCH_URL, include_transcript=False)
    assert handle.job_type == "watch" and handle.task_id
    resumed = client.watch.resume(handle.task_id)
    resp = resumed.result(timeout=ASYNC_JOB_TIMEOUT_SECONDS)
    assert resp.data.scenes
    assert resp.data.transcript is None
    done = resumed.last_response
    assert done.data.is_completed and done.data.request["video_url"] == TEST_WATCH_URL


@pytest.mark.parametrize(
    "job_type",
    ["transcribe", "watch", "extract_video", "tweet_statement", "tiktok_live_search"],
)
def test_unknown_task_raises_not_found(client, job_type):
    with pytest.raises(NotFoundError) as exc_info:
        client.resume_job(job_type, "00000000-0000-0000-0000-000000000000").status()
    assert exc_info.value.error_code == "task_not_found"


# -- Tweet analysis ---------------------------------------------------------

@pytest.mark.skipif(not TEST_TWEET_ID, reason="VIDNAVIGATOR_TWEET_ID not set")
def test_tweet_statement(client):
    resp = client.get_tweet_statement(tweet_id=TEST_TWEET_ID, timeout=ASYNC_JOB_TIMEOUT_SECONDS)
    assert resp.status == "success"
    assert resp.data.final_statement
    assert resp.data.detailed_analysis
    assert resp.data.topics


# -- File upload + extract lifecycle ----------------------------------------

def test_file_upload_and_extract(client):
    """Upload tests/fixtures/video-test.mp4, wait for processing, extract, clean up."""
    if not TEST_VIDEO_FILE.exists():
        pytest.skip(f"Test fixture not found: {TEST_VIDEO_FILE}")

    file_id = None
    try:
        try:
            result = client.upload_file(
                str(TEST_VIDEO_FILE), wait_for_completion=True,
            )
        except VidNavigatorError as exc:
            pytest.skip(f"Upload rejected by API: {exc}")

        file_id = result.get("file_id")
        assert file_id, f"Upload did not return file_id: {result}"

        if result.get("file_status") != "completed":
            for _ in range(60):
                time.sleep(3)
                file_resp = client.get_file(file_id)
                if file_resp.data.file_info.status == "completed":
                    break
            else:
                pytest.skip("File processing did not complete in time")

        ext = client.extract_file_data(
            file_id=file_id,
            schema={
                "type": "object",
                "properties": {
                    "gist": {
                        "type": "string",
                        "description": "One sentence summary of the file content"
                    }
                }
            },
            what_to_extract="Summarize the main point only.",
        )
        assert ext.status == "success"
        assert isinstance(ext.data, dict)

    finally:
        if file_id:
            try:
                client.delete_file(file_id)
            except VidNavigatorError:
                pass


# -- Files list ------------------------------------------------------------

def test_list_files(client):
    resp = client.get_files(limit=5)
    assert resp.status == "success"
    assert resp.data.total_count >= 0
