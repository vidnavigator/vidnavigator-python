"""Payload builders shared by the mocked unit tests."""

import json


def accepted(job_type, task_id="task_1", webhook_url=None, **extra):
    """A 202 submit response."""
    return {
        "status": "success",
        "data": {
            "task_id": task_id,
            "task_status": "processing",
            "job_type": job_type,
            "expires_at": "2026-09-25T16:41:11.793711+00:00",
            "check_status_url": f"/v1/{job_type}/{task_id}",
            "webhook_url": webhook_url,
            "message": "Job started. Poll check_status_url for the result.",
            "docs_url": "https://docs.vidnavigator.com/guides/async-jobs",
            **extra,
        },
    }


def job(job_type, status, result=None, error=None, usage=None, webhook=None, task_id="task_1"):
    """A GET poll response for transcribe / extract_video / tweet_statement jobs."""
    raw = {
        "status": "success",
        "data": {
            "task_id": task_id,
            "task_status": status,
            "job_type": job_type,
            "request": {"video_url": "https://example.com/v"},
            "created_at": "2026-09-25T15:41:11.793000",
            "started_at": "2026-09-25T15:41:11.797000",
            "completed_at": None if status == "processing" else "2026-09-25T15:41:13.565000",
            "expires_at": "2026-09-25T16:41:13.565000",
            "check_status_url": f"/v1/{job_type}/{task_id}",
            "webhook": webhook,
        },
    }
    if result is not None:
        raw["data"]["result"] = result
    if error is not None:
        raw["data"]["error"] = error
    if usage is not None:
        raw["usage"] = usage
    return raw


def tiktok_task(status, task_id="p1", items_key="videos", **extra):
    """A GET poll response for TikTok profile (``videos``) or search (``results``) tasks."""
    return {
        "status": "success",
        "data": {"task_id": task_id, "task_status": status, items_key: [], **extra},
    }


LIVE_SESSION_ID = "3f0c1c1e-7a52-4d0e-9a3b-0d2f8c1b7e55"


def live_session(status="listening", session_id=LIVE_SESSION_ID, **extra):
    """A LIVE transcription session, as every `/tiktok/live/transcribe` answer carries it."""
    over = status in ("ended", "failed")
    return {
        "id": session_id,
        "platform": "tiktok",
        "status": status,
        "end_reason": "stopped" if status == "ended" else None,
        "error": None,
        "room": {
            "id": "7705498471838665494",
            "title": "Night stream",
            "url": "https://www.tiktok.com/@streamer/live",
            "author": {"unique_id": "streamer", "nickname": "Streamer"},
        },
        "language": None,
        "include_partials": False,
        "include_speakers": False,
        "max_duration_minutes": 60,
        "created_at": "2026-12-03T11:18:20.000Z",
        "started_at": None if status == "starting" else "2026-12-03T11:18:21.250Z",
        "ended_at": "2026-12-03T11:20:10.000Z" if over else None,
        "duration_seconds": 104.9,
        "segments_count": 57,
        "stop_requested": False,
        **extra,
    }


YOUTUBE_VIDEO_ID = "n6IyJ5RNt9I"
YOUTUBE_CHANNEL_ID = "UCx9Pa1sIDdIXNbQ0abcdefg"


def youtube_live_session(status="listening", session_id=LIVE_SESSION_ID, **extra):
    """A YouTube LIVE transcription session: the same object, its `room` the live video and its channel."""
    return live_session(status, session_id=session_id, **{
        "platform": "youtube",
        "room": {
            "id": YOUTUBE_VIDEO_ID,
            "title": "Live news",
            "url": f"https://www.youtube.com/watch?v={YOUTUBE_VIDEO_ID}",
            "author": {"unique_id": YOUTUBE_CHANNEL_ID, "nickname": "News Channel"},
        },
        **extra,
    })


def live_segment(seq, **extra):
    """A final sentence of a LIVE transcription."""
    return {
        "seq": seq,
        "start": float(seq),
        "end": seq + 0.5,
        "text": f"Sentence {seq}.",
        "language": "en",
        "timestamp": "2026-12-03T11:20:03.290Z",
        **extra,
    }


def live_page(segments, status="listening", after_seq=0, has_more=False, partial=None, session=live_session):
    """A `GET /tiktok/live/transcribe/{session_id}` answer (`session=youtube_live_session`: YouTube's)."""
    return {
        "status": "success",
        "data": {
            "session": session(status),
            "segments": segments,
            "partial": partial,
            "pagination": {
                "after_seq": after_seq,
                "next_after_seq": segments[-1]["seq"] if segments else after_seq,
                "has_more": has_more,
            },
        },
    }


def live_watch_session(platform="tiktok", status="watching", session_id=LIVE_SESSION_ID, **extra):
    """A LIVE watch session, as every `/{platform}/live/watch` answer carries it."""
    over = status in ("ended", "failed")
    room = (live_session if platform == "tiktok" else youtube_live_session)()["room"]
    return {
        "id": session_id,
        "platform": platform,
        "status": status,
        "end_reason": "stopped" if status == "ended" else None,
        "error": None,
        "room": room,
        "max_duration_minutes": 60,
        "created_at": "2026-12-28T11:18:20.000Z",
        "started_at": None if status == "starting" else "2026-12-28T11:18:24.250Z",
        "ended_at": "2026-12-28T11:20:10.000Z" if over else None,
        "duration_seconds": 104.9,
        "billed_seconds": 99.4,
        "scenes_count": 12,
        "stop_requested": False,
        **extra,
    }


def live_scene(seq, **extra):
    """A scene of a LIVE being watched."""
    return {
        "seq": seq,
        "start": seq * 6.0,
        "end": seq * 6.0 + 5.5,
        "description": f"Scene {seq}.",
        "on_screen_text": "",
        "timestamp": "2026-12-28T11:20:03.290Z",
        **extra,
    }


def live_watch_page(scenes, platform="tiktok", status="watching", after_seq=0, has_more=False):
    """A `GET /{platform}/live/watch/{session_id}` answer."""
    return {
        "status": "success",
        "data": {
            "session": live_watch_session(platform, status),
            "scenes": scenes,
            "pagination": {
                "after_seq": after_seq,
                "next_after_seq": scenes[-1]["seq"] if scenes else after_seq,
                "has_more": has_more,
            },
        },
    }


def sse(event, data, event_id=None):
    """One Server-Sent Event, as the API writes it (bytes)."""
    head = f"id: {event_id}\n" if event_id is not None else ""
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"{head}event: {event}\ndata: {payload}\n\n".encode("utf-8")


def partial_youtube_search():
    """The 402 /youtube/search with analyze=true sends when credits run out mid-analysis:
    the videos found, with their analysis when it was done."""
    listed = {"is_short": False, "is_live": False, "is_upcoming": False}
    return {
        "status": "partial",
        "error_code": "insufficient_credits_video_search",
        "message": "Credits ran out during video analysis. Returning partial results.",
        "data": {
            "results": [
                {**listed, "id": "a1", "title": "R1", "url": "https://www.youtube.com/watch?v=a1",
                 "published_date": "2026-12-17", "relevance_score": 0.9, "people": ["Jane Doe"]},
                {**listed, "id": "b2", "title": "R2", "url": "https://www.youtube.com/watch?v=b2",
                 "published_text": "2 weeks ago"},
            ],
            "query": "q",
            "total_found": 2,
            "next_cursor": "c2",
            "explanation": "Partial results — credit limit reached during analysis.",
        },
        "usage": {
            "charges": [{"service_type": "residential_request", "quantity": 1, "credits": 1}],
            "total_credits": 1,
            "credits_remaining_after": 0,
        },
    }


# The 402 /youtube/search sends when the search could not start for lack of credits.
YOUTUBE_SEARCH_NO_CREDITS = {
    "status": "error",
    "error": "insufficient_credits",
    "error_code": "insufficient_credits",
    "message": "Not enough credits.",
}
