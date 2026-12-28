"""Unit tests for all client methods (mocked HTTP, no API key needed)."""

import copy
from datetime import date, datetime, timezone
from unittest.mock import patch

import pytest

from vidnavigator import Job, VidNavigatorClient
from vidnavigator.models import (
    TranscriptResponse,
    TranscribeAllVideosResponse,
    FilesListResponse,
    FileResponse,
    YouTubeSearchAnalyzedResponse,
    FileSearchResponse,
    FileNamespacesResponse,
    NamespaceListResponse,
    NamespaceResponse,
    MessageResponse,
    UsageResponse,
    HealthResponse,
    TikTokProfileSubmitResponse,
    TikTokProfileResponse,
    TikTokSearchSubmitResponse,
    TikTokSearchResponse,
    TweetStatementResponse,
)

from .helpers import accepted, job


@pytest.fixture
def client():
    return VidNavigatorClient(api_key="test_key")


# ---------------------------------------------------------------------------
# Transcript endpoints
# ---------------------------------------------------------------------------

TRANSCRIPT_RAW = {
    "status": "success",
    "data": {
        "video_info": {"title": "Test", "duration": 60},
        "transcript": [{"text": "hi", "start": 0.0, "end": 1.0}],
    },
}

TRANSCRIPT_TEXT_RAW = {
    "status": "success",
    "data": {
        "video_info": {"title": "Test"},
        "transcript": "hello world full text",
    },
}


def test_get_transcript_basic(client):
    with patch.object(client, "_request", return_value=TRANSCRIPT_RAW) as req:
        resp = client.get_transcript(video_url="https://example.com/v")
    assert isinstance(resp, TranscriptResponse)
    assert resp.data.video_info.title == "Test"
    assert len(resp.data.transcript) == 1
    req.assert_called_once()


def test_get_transcript_with_all_params(client):
    with patch.object(client, "_request", return_value=TRANSCRIPT_RAW) as req:
        client.get_transcript(
            video_url="https://example.com/v",
            language="en",
            metadata_only=True,
            fallback_to_metadata=True,
            transcript_text=True,
        )
    _, kw = req.call_args
    body = kw["json_body"]
    assert body["language"] == "en"
    assert body["metadata_only"] is True
    assert body["fallback_to_metadata"] is True
    assert body["transcript_text"] is True


def test_get_transcript_routes_to_transcript(client):
    with patch.object(client, "_request", return_value=TRANSCRIPT_RAW) as req:
        resp = client.get_transcript(video_url="https://youtube.com/watch?v=x")
    assert isinstance(resp, TranscriptResponse)
    args, _ = req.call_args
    assert args[1] == "/transcript"


def test_the_deprecated_names_are_removed_in_4_0():
    import vidnavigator
    from vidnavigator import AsyncVidNavigatorClient, models

    removed = {
        "get_youtube_transcript": "get_transcript",
        "search_videos": "search_youtube",
        "analyze_file_scenes": "watch_file",
    }
    for cls in (VidNavigatorClient, AsyncVidNavigatorClient):
        for name, replacement in removed.items():
            assert not hasattr(cls, name) and hasattr(cls, replacement), (cls, name)
    for name in ("RateLimitExceeded", "JobTimeoutError"):
        assert not hasattr(vidnavigator, name)
    assert not hasattr(models, "ExtractionTokenUsage") and hasattr(models, "UsageBlock")
    fields = getattr(models.UsageDetails, "model_fields", None) or models.UsageDetails.__fields__
    for name in ("video_transcripts", "youtube_transcripts", "video_searches", "video_analyses",
                 "video_scene_analyses", "video_uploads"):
        assert name not in fields
    for task in (models.TikTokProfileTask, models.TikTokSearchTask, models.TikTokLiveSearchTask):
        task_fields = getattr(task, "model_fields", None) or task.__fields__
        assert "error_message" not in task_fields and "error" in task_fields


def test_transcript_text_returns_string(client):
    with patch.object(client, "_request", return_value=TRANSCRIPT_TEXT_RAW):
        resp = client.get_transcript(
            video_url="https://youtube.com/watch?v=x",
            transcript_text=True,
        )
    assert isinstance(resp.data.transcript, str)


def test_transcribe_video_single(client, no_sleep):
    responses = [accepted("transcribe"), job("transcribe", "completed", result=TRANSCRIPT_RAW["data"])]
    with patch.object(client, "_request", side_effect=responses) as req:
        resp = client.transcribe_video(video_url="https://example.com/v")
    assert isinstance(resp, TranscriptResponse)
    assert resp.data.video_info.title == "Test"
    assert req.call_args_list[0][0] == ("POST", "/transcribe/async")


def test_transcribe_video_all_videos(client, no_sleep):
    result = {
        "carousel_info": {"total_items": 3, "video_count": 2, "image_count": 1},
        "videos": [
            {
                "index": 1,
                "status": "success",
                "video_info": {"title": "V1"},
                "transcript": [{"text": "a", "start": 0, "end": 1}],
            },
        ],
    }
    responses = [accepted("transcribe"), job("transcribe", "completed", result=result)]
    with patch.object(client, "_request", side_effect=responses):
        resp = client.transcribe_video(
            video_url="https://example.com/carousel",
            all_videos=True,
        )
    assert isinstance(resp, TranscribeAllVideosResponse)
    assert resp.data.carousel_info.video_count == 2
    assert len(resp.data.videos) == 1


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------

FILES_LIST_RAW = {
    "status": "success",
    "data": {
        "files": [
            {
                "id": "f1",
                "name": "test.mp4",
                "status": "completed",
                "namespace_ids": ["ns1"],
                "namespaces": [{"id": "ns1", "name": "default"}],
            },
        ],
        "total_count": 1,
        "limit": 50,
        "offset": 0,
        "has_more": False,
    },
}

FILE_RAW = {
    "status": "success",
    "data": {
        "file_info": {
            "id": "f1",
            "name": "test.mp4",
            "has_transcript": True,
            "namespace_ids": ["ns1", "ns2"],
            "namespaces": [
                {"id": "ns1", "name": "default"},
                {"id": "ns2", "name": "Calls"},
            ],
        },
        "transcript": [{"text": "hi", "start": 0, "end": 1}],
    },
}


def test_get_files(client):
    with patch.object(client, "_request", return_value=FILES_LIST_RAW) as req:
        resp = client.get_files(limit=10, offset=0, status="completed")
    assert isinstance(resp, FilesListResponse)
    assert resp.data.total_count == 1
    f = resp.data.files[0]
    assert f.namespace_ids == ["ns1"]
    assert f.namespaces[0].name == "default"
    _, kw = req.call_args
    assert "namespace_id" not in kw["params"]


def test_get_files_with_namespace_filter(client):
    with patch.object(client, "_request", return_value=FILES_LIST_RAW) as req:
        client.get_files(namespace_id="ns1")
    _, kw = req.call_args
    assert kw["params"]["namespace_id"] == "ns1"


def test_get_file_with_transcript_text(client):
    with patch.object(client, "_request", return_value=FILE_RAW) as req:
        resp = client.get_file("f1", transcript_text=True)
    assert isinstance(resp, FileResponse)
    fi = resp.data.file_info
    assert fi.namespace_ids == ["ns1", "ns2"]
    assert len(fi.namespaces) == 2
    assert fi.namespaces[1].name == "Calls"
    _, kw = req.call_args
    assert kw["params"] == {"transcript_text": "true"}


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

SEARCH_VIDEO_RAW = {
    "status": "success",
    "data": {
        "results": [{"id": "a1", "url": "https://www.youtube.com/watch?v=a1", "title": "R1",
                     "is_short": False, "is_live": False, "is_upcoming": False, "relevance_score": 0.95}],
        "query": "test",
        "total_found": 1,
        "next_cursor": "c2",
        "explanation": "top match",
    },
    "usage": {
        "charges": [
            {
                "service_type": "residential_request",
                "quantity": 2,
                "credits": 2,
            },
            {
                "service_type": "analysis_request",
                "quantity": 1,
                "credits": 1,
                "tokens": {
                    "prompt_tokens": 900,
                    "completion_tokens": 100,
                    "total_tokens": 1000,
                },
            },
        ],
        "total_credits": 3,
    },
}

SEARCH_FILE_RAW = {
    "status": "success",
    "data": {
        "results": [
            {
                "id": "f1",
                "name": "a.mp4",
                "timestamps": [10.5, 22.0],
                "namespace_ids": ["ns1"],
                "namespaces": [{"id": "ns1", "name": "default"}],
            },
        ],
        "query": "test",
        "total_found": 1,
    },
}


def test_search_youtube(client):
    with patch.object(client, "_request", return_value=SEARCH_VIDEO_RAW) as req:
        resp = client.search_youtube(
            query="test",
            analyze=True,
            upload_date="year",
            focus="popularity",
            max_results=3,
            include_usage=True,
        )
    assert isinstance(resp, YouTubeSearchAnalyzedResponse)
    assert resp.data.total_found == 1 and resp.data.next_cursor == "c2"
    assert resp.data.results[0].id == "a1" and resp.data.results[0].relevance_score == 0.95
    args, kw = req.call_args
    assert args == ("POST", "/youtube/search")
    body = kw["json_body"]
    assert body["analyze"] is True
    assert body["upload_date"] == "year"
    assert body["focus"] == "popularity"
    assert body["max_results"] == 3
    assert body["include_usage"] is True
    assert resp.usage.total_credits == 3
    assert resp.usage.analysis_tokens.total_tokens == 1000
    assert resp.usage.charge_for("residential_request").quantity == 2


def test_search_youtube_sends_every_filter(client):
    """With analyze=True, each filter of the search without AI reaches the API as given."""
    with patch.object(client, "_request", return_value=SEARCH_VIDEO_RAW) as req:
        client.search_youtube(
            query="test",
            analyze=True,
            upload_date="month",
            type="videos",
            length="short",
            features=["subtitles"],
            include_shorts=False,
            country="gb",
        )
    body = req.call_args.kwargs["json_body"]
    assert body["upload_date"] == "month"
    assert body["type"] == "videos"
    assert body["length"] == "short"
    assert body["features"] == ["subtitles"]
    assert body["include_shorts"] is False
    assert body["country"] == "gb"


def test_search_youtube_leaves_unset_filters_out(client):
    """Without filters, only `analyze` and the query are sent: the API applies its defaults."""
    with patch.object(client, "_request", return_value=SEARCH_VIDEO_RAW) as req:
        client.search_youtube(query="test", analyze=True)
    assert req.call_args.kwargs["json_body"] == {"analyze": True, "query": "test"}


def test_search_files_with_namespace_ids(client):
    with patch.object(client, "_request", return_value=SEARCH_FILE_RAW) as req:
        resp = client.search_files(query="pricing", namespace_ids=["ns1", "ns2"])
    assert isinstance(resp, FileSearchResponse)
    r = resp.data.results[0]
    assert r.timestamps == [10.5, 22.0]
    assert r.namespace_ids == ["ns1"]
    assert r.namespaces[0].name == "default"
    _, kw = req.call_args
    assert kw["json_body"]["include_usage"] is False
    _, kw = req.call_args
    assert kw["json_body"]["namespace_ids"] == ["ns1", "ns2"]


# ---------------------------------------------------------------------------
# Namespaces
# ---------------------------------------------------------------------------

NS_LIST_RAW = {
    "status": "success",
    "data": [
        {"id": "ns1", "name": "default", "user_id": "u1"},
        {"id": "ns2", "name": "Client Calls", "user_id": "u1"},
    ],
}

NS_CREATE_RAW = {
    "status": "success",
    "data": {"id": "ns3", "name": "New NS", "user_id": "u1"},
}

MSG_RAW = {"status": "success", "message": "Done"}


def test_get_namespaces(client):
    with patch.object(client, "_request", return_value=NS_LIST_RAW):
        resp = client.get_namespaces()
    assert isinstance(resp, NamespaceListResponse)
    assert len(resp.data) == 2
    assert resp.data[0].name == "default"


def test_create_namespace(client):
    with patch.object(client, "_request", return_value=NS_CREATE_RAW) as req:
        resp = client.create_namespace(name="New NS")
    assert isinstance(resp, NamespaceResponse)
    assert resp.data.id == "ns3"
    _, kw = req.call_args
    assert kw["json_body"]["name"] == "New NS"


def test_update_namespace(client):
    with patch.object(client, "_request", return_value=MSG_RAW) as req:
        resp = client.update_namespace("ns3", name="Renamed")
    assert isinstance(resp, MessageResponse)
    args, kw = req.call_args
    assert args[0] == "PUT"
    assert "/namespaces/ns3" in args[1]


def test_delete_namespace(client):
    with patch.object(client, "_request", return_value=MSG_RAW) as req:
        resp = client.delete_namespace("ns3")
    assert isinstance(resp, MessageResponse)
    args, _ = req.call_args
    assert args[0] == "DELETE"


FILE_NS_UPDATE_RAW = {
    "status": "success",
    "message": "File namespaces updated",
    "data": {
        "namespace_ids": ["ns1", "ns2"],
        "namespaces": [
            {"id": "ns1", "name": "default"},
            {"id": "ns2", "name": "Calls"},
        ],
    },
}


def test_update_file_namespaces(client):
    with patch.object(client, "_request", return_value=FILE_NS_UPDATE_RAW) as req:
        resp = client.update_file_namespaces("f1", namespace_ids=["ns1", "ns2"])
    assert isinstance(resp, FileNamespacesResponse)
    assert resp.data.namespace_ids == ["ns1", "ns2"]
    assert resp.data.namespaces[1].name == "Calls"
    _, kw = req.call_args
    assert kw["json_body"]["namespace_ids"] == ["ns1", "ns2"]


# ---------------------------------------------------------------------------
# Usage
# ---------------------------------------------------------------------------

USAGE_RAW = {
    "status": "success",
    "data": {
        "credits": {"monthly_total": 500, "monthly_remaining": 480, "purchased": 0},
        "usage": {
            "standard_request": {"used": 3},
            "residential_request": {"used": 7},
            "search_request": {"used": 2},
            "analysis_request": {"used": 1},
            "transcription_hour": {"used": 0.5, "unit": "hours"},
        },
        "channels_indexed": {"used": 1, "limit": 5, "remaining": 4, "percentage": 20.0},
        "storage": {
            "used_bytes": 1024,
            "used_formatted": "1 KB",
            "limit_bytes": 1073741824,
            "limit_formatted": "1 GB",
            "remaining_bytes": 1073740800,
            "remaining_formatted": "1 GB",
            "percentage": 0.0,
        },
    },
}


def test_get_usage(client):
    with patch.object(client, "_request", return_value=USAGE_RAW):
        resp = client.get_usage()
    assert isinstance(resp, UsageResponse)
    d = resp.data
    assert d.credits.monthly_total == 500
    assert d.credits.purchased == 0
    assert d.usage.standard_request.used == 3
    assert d.usage.residential_request.used == 7
    assert d.usage.search_request.used == 2
    assert d.usage.analysis_request.used == 1
    assert d.usage.transcription_hour.unit == "hours"
    assert d.channels_indexed.used == 1
    assert d.channels_indexed.percentage == 20.0
    assert d.storage.used_formatted == "1 KB"


def test_get_usage_reads_every_meter(client):
    """Every counter /usage sends is kept: watch hours, the former frames, scene analysis and LIVE transcription hours."""
    raw = copy.deepcopy(USAGE_RAW)
    raw["data"]["usage_period"] = {"start": "2026-11-01T00:00:00Z", "end": "2026-12-01T00:00:00Z"}
    raw["data"]["billing_period"] = {"start": "2026-11-01T00:00:00Z", "end": "2026-12-01T00:00:00Z",
                                     "interval": "month"}
    raw["data"]["usage"]["watch_hour"] = {"used": 1.25, "unit": "hours"}
    raw["data"]["usage"]["frame_analysis"] = {"used": 120, "unit": "frames"}
    raw["data"]["usage"]["scene_analysis_hour"] = {"used": 0.25, "unit": "hours"}
    raw["data"]["usage"]["live_transcription_hour"] = {"used": 2.5, "unit": "hours"}
    raw["data"]["usage"]["live_watch_hour"] = {"used": 0.75, "unit": "hours"}
    with patch.object(client, "_request", return_value=raw):
        d = client.get_usage().data
    assert d.usage.watch_hour.used == 1.25 and d.usage.watch_hour.unit == "hours"
    assert d.usage.frame_analysis.used == 120 and d.usage.frame_analysis.unit == "frames"
    assert d.usage.scene_analysis_hour.used == 0.25 and d.usage.scene_analysis_hour.unit == "hours"
    assert d.usage.live_transcription_hour.used == 2.5 and d.usage.live_transcription_hour.unit == "hours"
    assert d.usage.live_watch_hour.used == 0.75 and d.usage.live_watch_hour.unit == "hours"
    assert d.usage_period.start == "2026-11-01T00:00:00Z" and d.billing_period.interval == "month"


def test_get_usage_without_a_subscription_period(client):
    """An account with no subscription period gets nulls for the dates; parsing must not fail."""
    raw = copy.deepcopy(USAGE_RAW)
    raw["data"]["usage_period"] = {"start": None, "end": None}
    raw["data"]["billing_period"] = {"start": None, "end": None, "interval": None}
    raw["data"]["subscription"] = {"plan_id": "free", "plan_name": "Explorer", "interval": None,
                                   "status": None, "cancel_at_period_end": None}
    with patch.object(client, "_request", return_value=raw):
        d = client.get_usage().data
    assert d.usage_period.start is None and d.usage_period.end is None
    assert d.billing_period.start is None and d.billing_period.end is None
    assert d.billing_period.interval is None
    assert d.subscription.plan_name == "Explorer"


def test_usage_block_credits_remaining_after(client):
    """Credits left after the request; absent for plans without a credit limit."""
    raw = copy.deepcopy(SEARCH_VIDEO_RAW)
    raw["usage"]["credits_remaining_after"] = 497.5
    with patch.object(client, "_request", return_value=raw):
        resp = client.search_youtube(query="test", analyze=True, include_usage=True)
    assert resp.usage.credits_remaining_after == 497.5
    with patch.object(client, "_request", return_value=SEARCH_VIDEO_RAW):
        resp = client.search_youtube(query="test", analyze=True, include_usage=True)
    assert resp.usage.credits_remaining_after is None


# ---------------------------------------------------------------------------
# TikTok
# ---------------------------------------------------------------------------

def test_submit_tiktok_profile_scrape(client):
    raw = {
        "status": "success",
        "data": {
            "task_id": "task_123",
            "task_status": "processing",
            "profile_url": "https://www.tiktok.com/@tiktok",
            "expires_at": "2026-04-26T12:00:00Z",
            "check_status_url": "/v1/tiktok/profile/task_123",
            "message": "Task accepted",
        },
    }
    with patch.object(client, "_request", return_value=raw) as req:
        handle = client.submit_tiktok_profile_scrape(
            profile_url="https://www.tiktok.com/@tiktok",
            max_posts=100,
            after_datetime=date(2024, 1, 1),
            before_datetime=datetime(2024, 12, 31, 10, 30, tzinfo=timezone.utc),
            min_likes=1000,
        )
    assert isinstance(handle, Job)
    assert isinstance(handle.submit_response, TikTokProfileSubmitResponse)
    assert handle.task_id == "task_123"
    assert handle.data.task_id == "task_123"
    req.assert_called_once_with(
        "POST",
        "/tiktok/profile",
        json_body={
            "profile_url": "https://www.tiktok.com/@tiktok",
            "max_posts": 100,
            "after_datetime": "2024-01-01",
            "before_datetime": "2024-12-31T10:30:00+00:00",
            "min_likes": 1000,
        },
    )


def test_get_tiktok_profile_scrape(client):
    raw = {
        "status": "success",
        "data": {
            "task_id": "task_123",
            "task_status": "completed",
            "profile_url": "https://www.tiktok.com/@tiktok",
            "profile": {"uploader": "tiktok"},
            "filters": {"max_posts": "10", "after_datetime": "2024-01-01"},
            "stats": {"videos_scanned": "10", "videos_matched": "1", "pages_consumed": "1"},
            "videos": [
                {
                    "id": "v1",
                    "title": "Demo",
                    "timestamp": "1776892618",
                    "published_at": "2026-04-22T21:16:58+00:00",
                    "views": "1,234",
                    "likes": "123",
                    "reposts": "4",
                    "comments": "5",
                    "url": "https://www.tiktok.com/@tiktok/video/1",
                }
            ],
            "pagination": {"limit": "50", "offset": "0", "total_items": "1", "has_next": False, "has_prev": False},
            "download_url": "https://storage.googleapis.com/bucket/task.json",
        },
    }
    with patch.object(client, "_request", return_value=raw) as req:
        resp = client.get_tiktok_profile_scrape("task_123", cursor="abc", limit=25)
    assert isinstance(resp, TikTokProfileResponse)
    assert resp.data.filters.max_posts == 10
    assert resp.data.stats.videos_scanned == 10
    assert resp.data.videos[0].views == 1234
    assert resp.data.videos[0].likes == 123
    assert resp.data.videos[0].published_at.isoformat() == "2026-04-22T21:16:58+00:00"
    assert resp.data.pagination.total_items == 1
    req.assert_called_once_with(
        "GET",
        "/tiktok/profile/task_123",
        params={"limit": 25, "cursor": "abc"},
    )


def test_submit_tiktok_search(client):
    raw = {
        "status": "success",
        "data": {
            "task_id": "search_123",
            "task_status": "processing",
            "query": "ai tools",
            "max_results": "100",
            "parallel_search_slices": "2",
            "filters": {"after_datetime": "2024-01-01", "min_views": "1000"},
            "expires_at": "2026-05-15T12:00:00Z",
            "check_status_url": "/v1/tiktok/search/search_123",
            "message": "Task accepted",
        },
    }
    with patch.object(client, "_request", return_value=raw) as req:
        handle = client.submit_tiktok_search(
            query="ai tools",
            max_results=100,
            parallel_search_slices=2,
            after_datetime=date(2024, 1, 1),
            min_views=1000,
        )
    assert isinstance(handle.submit_response, TikTokSearchSubmitResponse)
    assert handle.task_id == "search_123"
    assert handle.data.max_results == 100
    assert handle.data.filters.min_views == 1000
    req.assert_called_once_with(
        "POST",
        "/tiktok/search",
        json_body={
            "query": "ai tools",
            "max_results": 100,
            "parallel_search_slices": 2,
            "after_datetime": "2024-01-01",
            "min_views": 1000,
        },
    )


def test_get_tiktok_search(client):
    raw = {
        "status": "success",
        "data": {
            "task_id": "search_123",
            "task_status": "completed",
            "query": "ai tools",
            "parallel_search_slices": "2",
            "filters": {"max_likes": "5000"},
            "stats": {"pages_fetched": "4", "results_count": "42", "next_search_cursor": "120"},
            "results": [
                {
                    "id": "v1",
                    "item_type": "1",
                    "description": "Demo",
                    "timestamp": "1776892618",
                    "published_at": "2026-04-22T21:16:58+00:00",
                    "author": {"unique_id": "creator"},
                    "stats": {"views": "1,234", "likes": "123", "comments": "4", "shares": "5"},
                    "music": {"title": "Sound", "duration": "30"},
                    "duration": "15",
                    "hashtags": ["ai"],
                    "url": "https://www.tiktok.com/@creator/video/1",
                }
            ],
            "pagination": {"limit": "25", "offset": "0", "total_items": "42", "has_next": True, "has_prev": False},
            "download_url": "https://storage.googleapis.com/bucket/search.json",
        },
    }
    with patch.object(client, "_request", return_value=raw) as req:
        resp = client.get_tiktok_search("search_123", cursor="abc", limit=25)
    assert isinstance(resp, TikTokSearchResponse)
    assert resp.data.parallel_search_slices == 2
    assert resp.data.stats.pages_fetched == 4
    assert resp.data.results[0].stats.views == 1234
    assert resp.data.results[0].music.duration == 30
    assert resp.data.results[0].published_at.isoformat() == "2026-04-22T21:16:58+00:00"
    req.assert_called_once_with(
        "GET",
        "/tiktok/search/search_123",
        params={"limit": 25, "cursor": "abc"},
    )


# ---------------------------------------------------------------------------
# Tweet analysis
# ---------------------------------------------------------------------------

def test_get_tweet_statement(client, no_sleep):
    raw = {
        "status": "success",
        "data": {
            "final_statement": "The author claims something nuanced.",
            "statement_query": "nuanced claim",
            "detailed_analysis": "A short analysis.",
            "topics": ["media"],
            "entities": ["Example"],
            "claim_type": "factual_claim",
            "intent": "inform",
            "tone": "serious",
            "emotion": "curiosity",
            "authority": "data_driven",
            "tweet_text": "Example tweet",
        },
    }
    responses = [accepted("tweet_statement"), job("tweet_statement", "completed", result=raw["data"])]
    with patch.object(client, "_request", side_effect=responses) as req:
        resp = client.get_tweet_statement(tweet_id="1234567890")
    assert isinstance(resp, TweetStatementResponse)
    assert resp.data.final_statement.startswith("The author")
    assert req.call_args_list[0] == (
        ("POST", "/tweet/statement/async"),
        {"json_body": {"tweet_id": "1234567890"}},
    )
    assert resp.data.frames_analyzed is None and resp.data.scenes_error is None


def test_get_tweet_statement_with_scenes(client, no_sleep):
    data = {
        "final_statement": "The author claims the rocket landed.",
        "tweet_text": "It landed!",
        "tweet_media_summary": "A rocket lands on a pad; the caption reads LANDING CONFIRMED.",
        "frames_analyzed": 23,
    }
    responses = [accepted("tweet_statement"), job("tweet_statement", "completed", result=data)]
    with patch.object(client, "_request", side_effect=responses) as req:
        resp = client.get_tweet_statement(tweet_id="1234567890", include_scenes=True)
    assert req.call_args_list[0] == (
        ("POST", "/tweet/statement/async"),
        {"json_body": {"tweet_id": "1234567890", "include_scenes": True}},
    )
    assert isinstance(resp, TweetStatementResponse)
    assert resp.data.frames_analyzed == 23 and resp.data.scenes_error is None


def test_submit_tweet_statement_include_scenes_sent_only_when_true(client):
    with patch.object(client, "_request", return_value=accepted("tweet_statement")) as req:
        handle = client.submit_tweet_statement(tweet_id="1", include_scenes=True, webhook_url="https://h.example/x")
        client.submit_tweet_statement(tweet_id="2", include_scenes=False)
        client.submit_tweet_statement(tweet_id="3")
    assert isinstance(handle, Job) and handle.job_type == "tweet_statement"
    bodies = [call[1]["json_body"] for call in req.call_args_list]
    assert bodies == [
        {"tweet_id": "1", "include_scenes": True, "webhook_url": "https://h.example/x"},
        {"tweet_id": "2"},
        {"tweet_id": "3"},
    ]


def test_tweet_statement_scenes_error(client, no_sleep):
    data = {
        "final_statement": "The author shares a clip.",
        "frames_analyzed": 0,
        "scenes_error": {"error": "frames_not_available", "message": "The video's picture could not be read."},
    }
    responses = [accepted("tweet_statement"), job("tweet_statement", "completed", result=data)]
    with patch.object(client, "_request", side_effect=responses):
        resp = client.tweet_statement(tweet_id="1234567890", include_scenes=True)
    assert resp.data.frames_analyzed == 0
    assert resp.data.scenes_error.error == "frames_not_available"
    assert resp.data.scenes_error.message.startswith("The video's picture")


# ---------------------------------------------------------------------------
# Error mapping
# ---------------------------------------------------------------------------

def test_health_check(client):
    raw = {
        "status": "success",
        "message": "OK",
        "version": "1.0.0",
        "endpoints": [{"path": "/health", "method": "GET", "auth_required": False}],
    }
    with patch.object(client, "_request", return_value=raw):
        resp = client.health_check()
    assert isinstance(resp, HealthResponse)
    assert resp.status == "success"
    assert resp.endpoints[0].path == "/health"


# ---------------------------------------------------------------------------
# TikTok LIVE room (synchronous)
# ---------------------------------------------------------------------------

LIVE_ROOM_RAW = {
    "status": "success",
    "data": {
        "room": {
            "id": "7705498471838665494",
            "title": "Night stream #fr",
            "url": "https://www.tiktok.com/@streamer/live",
            "status": "live",
            "ended_at": None,
            "share_url": "https://m.tiktok.com/share/live/7705498471838665494",
            "started_at": "2026-11-07T16:00:00Z",
            "author": {"unique_id": "streamer", "followers": "18867", "bio": "Live every night", "following": "9011"},
            "stats": {"viewers": 936, "total_viewers": "4005", "new_followers": 12},
            "hashtags": ["fr"],
            "age_restricted": False,
            "subscribers_only": False,
            "chat_enabled": True,
            "products": 2,
        },
        "comments": [{
            "id": "3", "text": "hello", "language": "fr", "created_at": "2026-11-07T16:46:42.500Z",
            "author": {"unique_id": "bob", "followers": 5},
            "author_is_follower": True, "author_is_moderator": False, "author_is_subscriber": False,
        }],
        "pinned_comment": None,
        "intro": "Welcome",
        "top_viewers": [{"rank": 1, "score": 300, "user": {"unique_id": "bob"}}],
    },
    "usage": {"charges": [{"service_type": "residential_request", "quantity": 1.0, "credits": 0.005}],
              "total_credits": 0.005},
}


def test_get_tiktok_live_room_with_comments(client):
    from vidnavigator.models import TikTokLiveRoomResponse

    with patch.object(client, "_request", return_value=LIVE_ROOM_RAW) as req:
        resp = client.get_tiktok_live_room(room_id=7705498471838665494, include_comments=True,
                                           comments_limit=10, include_usage=True)
    assert isinstance(resp, TikTokLiveRoomResponse)
    room = resp.data.room
    assert room.is_live and room.ended_at is None
    assert (room.stats.viewers, room.stats.total_viewers, room.stats.new_followers) == (936, 4005, 12)
    assert (room.author.bio, room.author.following, room.author.followers) == ("Live every night", 9011, 18867)
    assert (room.chat_enabled, room.subscribers_only, room.products) == (True, False, 2)
    comment = resp.data.comments[0]
    assert comment.created_at == datetime(2026, 11, 7, 16, 46, 42, 500000, tzinfo=timezone.utc)
    assert comment.author.unique_id == "bob" and comment.author_is_follower is True
    assert resp.data.top_viewers[0].user.unique_id == "bob"
    # The comments cost nothing more: 1 residential_request, as without them.
    assert resp.usage.charge_for("residential_request").quantity == 1.0
    args, kw = req.call_args
    assert args == ("POST", "/tiktok/live/room")
    # The room id goes as a string: it has more digits than a JavaScript number holds.
    assert kw["json_body"] == {"room_id": "7705498471838665494", "include_comments": True,
                               "comments_limit": 10, "include_usage": True}
    assert kw["min_timeout"] == 120.0


def test_get_tiktok_live_room_by_username_without_comments(client):
    raw = {"status": "success", "data": {"room": {**LIVE_ROOM_RAW["data"]["room"], "status": "ended",
                                                  "ended_at": "2026-11-07T18:51:31Z"}}}
    with patch.object(client, "_request", return_value=raw) as req:
        resp = client.get_tiktok_live_room(username="@streamer", include_stream_urls=False)
    assert not resp.data.room.is_live
    assert resp.data.room.ended_at == datetime(2026, 11, 7, 18, 51, 31, tzinfo=timezone.utc)
    assert resp.data.comments is None and resp.data.top_viewers is None
    assert req.call_args[1]["json_body"] == {"username": "@streamer", "include_stream_urls": False}


def test_get_tiktok_live_room_needs_exactly_one_target(client):
    with patch.object(client, "_request") as req:
        for kwargs in ({}, {"room_id": "1", "username": "a"}, {"username": "a", "url": "https://www.tiktok.com/@a/live"}):
            with pytest.raises(ValueError):
                client.get_tiktok_live_room(**kwargs)
    req.assert_not_called()


@pytest.mark.parametrize("configured, expected", [(30, 120.0), (300, 300)])
def test_live_room_raises_the_timeout_never_lowers_it(configured, expected):
    client = VidNavigatorClient(api_key="test_key", timeout=configured)

    class Ok:
        ok, status_code, reason = True, 200, "OK"

        def __init__(self, payload):
            self.payload = payload

        def json(self):
            return self.payload

    with patch.object(client.session, "request", side_effect=[Ok(LIVE_ROOM_RAW), Ok(TRANSCRIPT_RAW)]) as send:
        client.get_tiktok_live_room(url="https://www.tiktok.com/@streamer/live")
        client.get_transcript(video_url="https://example.com/v")
    assert send.call_args_list[0][1]["timeout"] == expected
    assert send.call_args_list[1][1]["timeout"] == configured
