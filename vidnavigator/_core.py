"""Transport-independent request building shared by the sync and async clients.

Each ``build_*`` function turns a method's arguments into a :class:`Request`
describing the HTTP call and how to parse its response. The clients only
send requests: :class:`~vidnavigator.VidNavigatorClient` with ``requests``,
:class:`~vidnavigator.AsyncVidNavigatorClient` with ``httpx``.
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
from datetime import date, datetime
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple, Union

from .exceptions import PaymentRequiredError, VidNavigatorError
from . import models

DEFAULT_BASE_URL = "https://api.vidnavigator.com/v1"
USER_AGENT = "vidnavigator-python/5.7.0"
API_KEY_ENV_VAR = "VIDNAVIGATOR_API_KEY"

DateLike = Union[str, date, datetime]


def parse_model(model_cls: Any, raw: Any) -> Any:
    """Parse JSON dict into a Pydantic model (v1: parse_obj, v2: model_validate)."""
    if hasattr(model_cls, "model_validate"):
        return model_cls.model_validate(raw)
    return model_cls.parse_obj(raw)


def format_datetime(value: DateLike) -> str:
    """Serialize TikTok date/datetime filters."""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def guess_schema_content_type(file_path: str) -> str:
    """Return a stable content type for uploaded JSON/YAML schema files."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext in {".yaml", ".yml"}:
        return "application/yaml"
    if ext == ".json":
        return "application/json"
    return mimetypes.guess_type(file_path)[0] or "application/octet-stream"


def resolve_api_key(api_key: Optional[str]) -> str:
    from .exceptions import AuthenticationError

    api_key = api_key or os.getenv(API_KEY_ENV_VAR)
    if not api_key:
        raise AuthenticationError(
            "API key was not provided. Pass it explicitly or set the VIDNAVIGATOR_API_KEY env var."
        )
    return api_key


def default_headers(api_key: str) -> Dict[str, str]:
    return {"X-API-Key": api_key, "User-Agent": USER_AGENT, "Accept": "application/json"}


class Upload(NamedTuple):
    """A file to send as a multipart field; the client opens it while sending."""

    field: str
    path: str
    filename: str
    content_type: str


def _identity(raw: Any) -> Any:
    return raw


class Request(NamedTuple):
    method: str
    path: str
    kwargs: Dict[str, Any]  # json_body / params / data, exactly as passed to _request
    parse: Callable[[Any], Any] = _identity
    upload: Optional[Upload] = None
    job_type: Optional[str] = None  # set for job submits


def _model(model_cls: Any) -> Callable[[Any], Any]:
    return lambda raw: parse_model(model_cls, raw)


def _json(method: str, path: str, body: Dict[str, Any], model_cls: Any) -> Request:
    return Request(method, path, {"json_body": body}, _model(model_cls))


def _bool_form(fields: Dict[str, Any]) -> Dict[str, Any]:
    return {k: ("true" if v else "false") if isinstance(v, bool) else v for k, v in fields.items()}


def _schema_upload(schema_file: str) -> Upload:
    if not os.path.isfile(schema_file):
        raise FileNotFoundError(schema_file)
    return Upload(
        "schema",
        schema_file,
        os.path.basename(schema_file),
        guess_schema_content_type(schema_file),
    )


def _check_schema_args(schema: Any, schema_file: Optional[str], what_to_extract: Optional[str]) -> None:
    """At most one of ``schema`` / ``schema_file``; neither only with ``what_to_extract``.

    The schema is a standard JSON Schema. Without one, the API writes it from
    ``what_to_extract`` and returns it (``extraction_schema`` on the response).
    """
    if schema is not None and schema_file is not None:
        raise ValueError("Pass at most one of schema or schema_file.")
    if schema is None and schema_file is None and not (what_to_extract and what_to_extract.strip()):
        raise ValueError("Pass schema, schema_file or what_to_extract.")


def _schema_request(
    path: str,
    fields: Dict[str, Any],
    schema: Optional[Dict[str, Any]],
    schema_file: Optional[str],
    model_cls: Any,
) -> Request:
    """JSON body with ``schema`` (or none), or multipart with an uploaded schema file.

    ``None`` values in *fields* are omitted.
    """
    _check_schema_args(schema, schema_file, fields.get("what_to_extract"))
    fields = {k: v for k, v in fields.items() if v is not None}
    if schema_file is not None:
        return Request("POST", path, {"data": _bool_form(fields)}, _model(model_cls),
                       upload=_schema_upload(schema_file))
    body = {**fields, "schema": schema} if schema is not None else fields
    return Request("POST", path, {"json_body": body}, _model(model_cls))


def _submit(job_type: str, request: Request) -> Request:
    return request._replace(job_type=job_type)


def _with_optional(payload: Dict[str, Any], **values: Any) -> Dict[str, Any]:
    for key, value in values.items():
        if value is not None:
            payload[key] = value
    return payload


# ---------------------------------------------------------------------------
# Transcripts
# ---------------------------------------------------------------------------

def get_transcript(
    *,
    video_url: str,
    language: Optional[str] = None,
    metadata_only: bool = False,
    fallback_to_metadata: bool = False,
    transcript_text: bool = False,
    translate_to: Optional[str] = None,
    include_usage: bool = False,
) -> Request:
    payload: Dict[str, Any] = {
        "video_url": video_url,
        "metadata_only": metadata_only,
        "fallback_to_metadata": fallback_to_metadata,
        "transcript_text": transcript_text,
        "include_usage": include_usage,
    }
    if language:
        payload["language"] = language
    return _json(
        "POST", "/transcript", _with_optional(payload, translate_to=translate_to), models.TranscriptResponse,
    )


def submit_transcribe_video(
    *,
    video_url: str,
    transcript_text: bool = False,
    all_videos: bool = False,
    include_speakers: Optional[bool] = None,
    translate_to: Optional[str] = None,
    webhook_url: Optional[str] = None,
) -> Request:
    payload = _with_optional(
        {"video_url": video_url, "transcript_text": transcript_text, "all_videos": all_videos},
        include_speakers=include_speakers,
        translate_to=translate_to,
        webhook_url=webhook_url,
    )
    return _submit("transcribe", _json("POST", "/transcribe/async", payload, models.AsyncJobSubmitResponse))


# ---------------------------------------------------------------------------
# Watch
# ---------------------------------------------------------------------------

def submit_watch_video(
    *,
    video_url: str,
    include_transcript: bool = True,
    transcript_text: bool = False,
    include_speakers: Optional[bool] = None,
    webhook_url: Optional[str] = None,
) -> Request:
    payload = _with_optional(
        {"video_url": video_url, "include_transcript": include_transcript, "transcript_text": transcript_text},
        include_speakers=include_speakers,
        webhook_url=webhook_url,
    )
    return _submit("watch", _json("POST", "/watch/async", payload, models.AsyncJobSubmitResponse))


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------

def get_files(
    *,
    limit: int = 50,
    offset: int = 0,
    status: Optional[str] = None,
    namespace_id: Optional[str] = None,
) -> Request:
    params: Dict[str, Any] = {"limit": limit, "offset": offset}
    if status:
        params["status"] = status
    if namespace_id is not None:
        params["namespace_id"] = namespace_id
    return Request("GET", "/files", {"params": params}, _model(models.FilesListResponse))


def get_file(file_id: str, *, transcript_text: bool = False) -> Request:
    params = {"transcript_text": "true"} if transcript_text else None
    return Request("GET", f"/file/{file_id}", {"params": params}, _model(models.FileResponse))


# With `wait_for_completion`, the API holds the request until the file is
# processed, up to 15 minutes, then answers 202 if it is still processing. The
# client's timeout is raised to this for that call only, so a file that takes
# longer than the default 30 s does not end in "Read timed out".
UPLOAD_WAIT_TIMEOUT = 960.0


def upload_file(
    file_path: Optional[str] = None,
    *,
    source_url: Optional[str] = None,
    wait_for_completion: bool = False,
    namespace_ids: Optional[List[str]] = None,
    include_scenes: bool = False,
    include_speakers: bool = False,
) -> Request:
    """Multipart with the file, or a JSON body with the link to it (``source_url``)."""
    _check_exactly_one(file_path=file_path, source_url=source_url)
    fields: Dict[str, Any] = {"wait_for_completion": bool(wait_for_completion)}
    if namespace_ids is not None:
        fields["namespace_ids"] = namespace_ids
    if include_scenes:
        fields["include_scenes"] = True
    if include_speakers:
        fields["include_speakers"] = True
    kwargs: Dict[str, Any] = {"min_timeout": UPLOAD_WAIT_TIMEOUT} if wait_for_completion else {}
    if source_url:
        kwargs["json_body"] = {"source_url": source_url, **fields}
        return Request("POST", "/upload/file", kwargs)

    if not os.path.isfile(file_path):
        raise FileNotFoundError(file_path)
    if namespace_ids is not None:
        fields["namespace_ids"] = json.dumps(namespace_ids)
    kwargs["data"] = _bool_form(fields)
    content_type = mimetypes.guess_type(file_path)[0] or "application/octet-stream"
    upload = Upload("file", file_path, os.path.basename(file_path), content_type)
    return Request("POST", "/upload/file", kwargs, upload=upload)


def file_action(method: str, path: str) -> Request:
    return Request(method, path, {})


def watch_file(file_id: str) -> Request:
    return _json("POST", "/watch/file", {"file_id": file_id}, models.FileScenesResponse)


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

def submit_extract_video_data(
    *,
    video_url: str,
    schema: Optional[Dict[str, Any]] = None,
    schema_file: Optional[str] = None,
    what_to_extract: Optional[str] = None,
    transcribe: bool = True,
    include_scenes: bool = False,
    include_transcript: bool = True,
    webhook_url: Optional[str] = None,
) -> Request:
    fields = {
        "video_url": video_url,
        "transcribe": transcribe,
        "what_to_extract": what_to_extract,
        # Sent only when asked for: a request that does not use the scenes is the one it always was.
        "include_scenes": True if include_scenes else None,
        "include_transcript": None if include_transcript else False,
        "webhook_url": webhook_url,
    }
    return _submit("extract_video", _schema_request(
        "/extract/async", fields, schema, schema_file, models.AsyncJobSubmitResponse,
    ))


def extract_file_data(
    *,
    file_id: str,
    schema: Optional[Dict[str, Any]] = None,
    schema_file: Optional[str] = None,
    what_to_extract: Optional[str] = None,
    include_usage: bool = False,
    include_scenes: bool = False,
    include_transcript: bool = True,
) -> Request:
    _check_schema_args(schema, schema_file, what_to_extract)
    if schema_file is not None:
        data: Dict[str, Any] = {"file_id": file_id, "include_usage": "true" if include_usage else "false"}
        if what_to_extract is not None:
            data["what_to_extract"] = what_to_extract
        if include_scenes:
            data["include_scenes"] = "true"
        if not include_transcript:
            data["include_transcript"] = "false"
        return Request("POST", "/extract/file", {"data": data}, _model(models.ExtractionApiResponse),
                       upload=_schema_upload(schema_file))
    payload: Dict[str, Any] = {"file_id": file_id, "include_usage": include_usage}
    if schema is not None:
        payload["schema"] = schema
    if what_to_extract is not None:
        payload["what_to_extract"] = what_to_extract
    if include_scenes:
        payload["include_scenes"] = True
    if not include_transcript:
        payload["include_transcript"] = False
    return _json("POST", "/extract/file", payload, models.ExtractionApiResponse)


# ---------------------------------------------------------------------------
# TikTok
# ---------------------------------------------------------------------------

def submit_tiktok_profile_scrape(
    *,
    profile_url: str,
    max_posts: Optional[int] = None,
    after_datetime: Optional[DateLike] = None,
    before_datetime: Optional[DateLike] = None,
    min_likes: Optional[int] = None,
    max_likes: Optional[int] = None,
    webhook_url: Optional[str] = None,
) -> Request:
    payload = _with_optional(
        {"profile_url": profile_url},
        max_posts=max_posts,
        after_datetime=None if after_datetime is None else format_datetime(after_datetime),
        before_datetime=None if before_datetime is None else format_datetime(before_datetime),
        min_likes=min_likes,
        max_likes=max_likes,
        webhook_url=webhook_url,
    )
    return _submit("tiktok_profile", _json("POST", "/tiktok/profile", payload, models.TikTokProfileSubmitResponse))


def submit_tiktok_search(
    *,
    query: str,
    max_results: Optional[int] = None,
    parallel_search_slices: Optional[int] = None,
    sort_by: Optional[str] = None,
    published_within: Optional[str] = None,
    after_datetime: Optional[DateLike] = None,
    before_datetime: Optional[DateLike] = None,
    min_likes: Optional[int] = None,
    max_likes: Optional[int] = None,
    min_views: Optional[int] = None,
    max_views: Optional[int] = None,
    country: Optional[str] = None,
    webhook_url: Optional[str] = None,
) -> Request:
    payload = _with_optional(
        {"query": query},
        max_results=max_results,
        parallel_search_slices=parallel_search_slices,
        sort_by=sort_by,
        published_within=published_within,
        after_datetime=None if after_datetime is None else format_datetime(after_datetime),
        before_datetime=None if before_datetime is None else format_datetime(before_datetime),
        min_likes=min_likes,
        max_likes=max_likes,
        min_views=min_views,
        max_views=max_views,
        country=country,
        webhook_url=webhook_url,
    )
    return _submit("tiktok_search", _json("POST", "/tiktok/search", payload, models.TikTokSearchSubmitResponse))


def submit_tiktok_live_search(
    *,
    query: str,
    max_results: Optional[int] = None,
    country: Optional[str] = None,
    include_stream_urls: Optional[bool] = None,
    webhook_url: Optional[str] = None,
) -> Request:
    payload = _with_optional(
        {"query": query},
        max_results=max_results,
        country=country,
        include_stream_urls=include_stream_urls,
        webhook_url=webhook_url,
    )
    return _submit("tiktok_live_search", _json(
        "POST", "/tiktok/live/search", payload, models.TikTokLiveSearchSubmitResponse,
    ))


# A room usually answers in 1-5 s, but up to ~30 s when the API has to open a
# TikTok page, and two minutes at worst: the client's timeout is raised to this
# for that call only.
LIVE_ROOM_TIMEOUT = 120.0


def _check_exactly_one(**targets: Any) -> None:
    """Exactly one of these arguments is given (an empty value counts as not given)."""
    if sum(1 for value in targets.values() if value) != 1:
        *first, last = targets
        raise ValueError(f"Pass exactly one of {', '.join(first)} or {last}")


def get_tiktok_live_room(
    *,
    room_id: Optional[str] = None,
    username: Optional[str] = None,
    url: Optional[str] = None,
    include_comments: Optional[bool] = None,
    comments_limit: Optional[int] = None,
    include_stream_urls: Optional[bool] = None,
    include_usage: bool = False,
) -> Request:
    _check_exactly_one(room_id=room_id, username=username, url=url)
    payload = _with_optional(
        {},
        # A string: room ids have 19 digits, more than a JavaScript number holds.
        room_id=None if room_id is None else str(room_id),
        username=username,
        url=url,
        include_comments=include_comments,
        comments_limit=comments_limit,
        include_stream_urls=include_stream_urls,
    )
    if include_usage:
        payload["include_usage"] = True
    return Request(
        "POST", "/tiktok/live/room", {"json_body": payload, "min_timeout": LIVE_ROOM_TIMEOUT},
        _model(models.TikTokLiveRoomResponse),
    )


def _tiktok_page(path: str, model_cls: Any, cursor: Optional[str], limit: int, include_usage: bool) -> Request:
    params: Dict[str, Any] = {"limit": limit}
    if cursor is not None:
        params["cursor"] = cursor
    if include_usage:
        params["include_usage"] = "true"
    return Request("GET", path, {"params": params}, _model(model_cls))


def get_tiktok_profile_scrape(task_id: str, *, cursor: Optional[str] = None, limit: int = 50,
                              include_usage: bool = False) -> Request:
    return _tiktok_page(f"/tiktok/profile/{task_id}", models.TikTokProfileResponse, cursor, limit, include_usage)


def get_tiktok_search(task_id: str, *, cursor: Optional[str] = None, limit: int = 50,
                      include_usage: bool = False) -> Request:
    return _tiktok_page(f"/tiktok/search/{task_id}", models.TikTokSearchResponse, cursor, limit, include_usage)


def get_tiktok_live_search(task_id: str, *, cursor: Optional[str] = None, limit: int = 50,
                           include_usage: bool = False) -> Request:
    return _tiktok_page(f"/tiktok/live/search/{task_id}", models.TikTokLiveSearchResponse, cursor, limit,
                        include_usage)


# ---------------------------------------------------------------------------
# LIVE transcription and LIVE watch: TikTok and YouTube
# ---------------------------------------------------------------------------

# Each platform has its own paths, served by the same handlers and returning the same
# objects. A session is read, stopped and followed on the paths of the platform it was
# started on; the event stream of a path carries that platform's sessions only.
TIKTOK_LIVE_TRANSCRIBE_PATH = "/tiktok/live/transcribe"
YOUTUBE_LIVE_TRANSCRIBE_PATH = "/youtube/live/transcribe"
# Watching a LIVE has the same calls on paths of its own: a LIVE can be transcribed and
# watched at the same time, in two sessions.
TIKTOK_LIVE_WATCH_PATH = "/tiktok/live/watch"
YOUTUBE_LIVE_WATCH_PATH = "/youtube/live/watch"


def _start_live_session(path: str, model_cls: Any, **fields: Any) -> Request:
    """``POST`` a start: the fields given (``None`` ones are left out)."""
    # The API looks the LIVE up before it answers: the same wait as for a LIVE room.
    return Request(
        "POST", path, {"json_body": _with_optional({}, **fields), "min_timeout": LIVE_ROOM_TIMEOUT},
        _model(model_cls),
    )


def start_tiktok_live_transcription(
    *,
    room_id: Optional[str] = None,
    username: Optional[str] = None,
    url: Optional[str] = None,
    language: Optional[str] = None,
    max_duration_minutes: Optional[int] = None,
    include_partials: Optional[bool] = None,
    include_speakers: Optional[bool] = None,
    webhook_url: Optional[str] = None,
) -> Request:
    _check_exactly_one(room_id=room_id, username=username, url=url)
    return _start_live_session(
        TIKTOK_LIVE_TRANSCRIBE_PATH, models.LiveTranscriptionStartResponse,
        # A string: room ids have 19 digits, more than a JavaScript number holds.
        room_id=None if room_id is None else str(room_id),
        username=username,
        url=url,
        language=language,
        max_duration_minutes=max_duration_minutes,
        include_partials=include_partials,
        include_speakers=include_speakers,
        webhook_url=webhook_url,
    )


def start_youtube_live_transcription(
    *,
    video_id: Optional[str] = None,
    url: Optional[str] = None,
    channel: Optional[str] = None,
    language: Optional[str] = None,
    max_duration_minutes: Optional[int] = None,
    include_partials: Optional[bool] = None,
    include_speakers: Optional[bool] = None,
    webhook_url: Optional[str] = None,
) -> Request:
    _check_exactly_one(video_id=video_id, url=url, channel=channel)
    return _start_live_session(
        YOUTUBE_LIVE_TRANSCRIBE_PATH, models.LiveTranscriptionStartResponse,
        video_id=video_id,
        url=url,
        channel=channel,
        language=language,
        max_duration_minutes=max_duration_minutes,
        include_partials=include_partials,
        include_speakers=include_speakers,
        webhook_url=webhook_url,
    )


def start_tiktok_live_watch(
    *,
    room_id: Optional[str] = None,
    username: Optional[str] = None,
    url: Optional[str] = None,
    max_duration_minutes: Optional[int] = None,
    webhook_url: Optional[str] = None,
) -> Request:
    _check_exactly_one(room_id=room_id, username=username, url=url)
    return _start_live_session(
        TIKTOK_LIVE_WATCH_PATH, models.LiveWatchStartResponse,
        # A string: room ids have 19 digits, more than a JavaScript number holds.
        room_id=None if room_id is None else str(room_id),
        username=username,
        url=url,
        max_duration_minutes=max_duration_minutes,
        webhook_url=webhook_url,
    )


def start_youtube_live_watch(
    *,
    video_id: Optional[str] = None,
    url: Optional[str] = None,
    channel: Optional[str] = None,
    max_duration_minutes: Optional[int] = None,
    webhook_url: Optional[str] = None,
) -> Request:
    _check_exactly_one(video_id=video_id, url=url, channel=channel)
    return _start_live_session(
        YOUTUBE_LIVE_WATCH_PATH, models.LiveWatchStartResponse,
        video_id=video_id,
        url=url,
        channel=channel,
        max_duration_minutes=max_duration_minutes,
        webhook_url=webhook_url,
    )


def _list_live_sessions(path: str, status: str, model_cls: Any) -> Request:
    return Request("GET", path, {"params": {"status": status}}, _model(model_cls))


def _live_session_path(path: str, session_id: str) -> str:
    if not session_id:
        raise ValueError("session_id is required")
    return f"{path}/{session_id}"


def _get_live_session(path: str, session_id: str, after_seq: int, limit: Optional[int], model_cls: Any) -> Request:
    params: Dict[str, Any] = {"after_seq": after_seq}
    if limit is not None:
        params["limit"] = limit
    return Request("GET", _live_session_path(path, session_id), {"params": params}, _model(model_cls))


def _stop_live_session(path: str, session_id: str, model_cls: Any) -> Request:
    return Request("DELETE", _live_session_path(path, session_id), {}, _model(model_cls))


def list_tiktok_live_transcriptions(status: str = "active") -> Request:
    return _list_live_sessions(TIKTOK_LIVE_TRANSCRIBE_PATH, status, models.LiveTranscriptionListResponse)


def get_tiktok_live_transcription(session_id: str, *, after_seq: int = 0, limit: Optional[int] = None) -> Request:
    return _get_live_session(TIKTOK_LIVE_TRANSCRIBE_PATH, session_id, after_seq, limit,
                             models.LiveTranscriptionResponse)


def stop_tiktok_live_transcription(session_id: str) -> Request:
    return _stop_live_session(TIKTOK_LIVE_TRANSCRIBE_PATH, session_id, models.LiveTranscriptionStopResponse)


def list_youtube_live_transcriptions(status: str = "active") -> Request:
    return _list_live_sessions(YOUTUBE_LIVE_TRANSCRIBE_PATH, status, models.LiveTranscriptionListResponse)


def get_youtube_live_transcription(session_id: str, *, after_seq: int = 0, limit: Optional[int] = None) -> Request:
    return _get_live_session(YOUTUBE_LIVE_TRANSCRIBE_PATH, session_id, after_seq, limit,
                             models.LiveTranscriptionResponse)


def stop_youtube_live_transcription(session_id: str) -> Request:
    return _stop_live_session(YOUTUBE_LIVE_TRANSCRIBE_PATH, session_id, models.LiveTranscriptionStopResponse)


def list_tiktok_live_watches(status: str = "active") -> Request:
    return _list_live_sessions(TIKTOK_LIVE_WATCH_PATH, status, models.LiveWatchListResponse)


def get_tiktok_live_watch(session_id: str, *, after_seq: int = 0, limit: Optional[int] = None) -> Request:
    return _get_live_session(TIKTOK_LIVE_WATCH_PATH, session_id, after_seq, limit, models.LiveWatchResponse)


def stop_tiktok_live_watch(session_id: str) -> Request:
    return _stop_live_session(TIKTOK_LIVE_WATCH_PATH, session_id, models.LiveWatchStopResponse)


def list_youtube_live_watches(status: str = "active") -> Request:
    return _list_live_sessions(YOUTUBE_LIVE_WATCH_PATH, status, models.LiveWatchListResponse)


def get_youtube_live_watch(session_id: str, *, after_seq: int = 0, limit: Optional[int] = None) -> Request:
    return _get_live_session(YOUTUBE_LIVE_WATCH_PATH, session_id, after_seq, limit, models.LiveWatchResponse)


def stop_youtube_live_watch(session_id: str) -> Request:
    return _stop_live_session(YOUTUBE_LIVE_WATCH_PATH, session_id, models.LiveWatchStopResponse)


# Following a session by polling: the largest page the API serves (sentences or scenes), and
# how long to wait between two calls once what came so far is read.
LIVE_ITEMS_PAGE = 500
LIVE_SEGMENTS_POLL_INTERVAL = 2.0
LIVE_SCENES_POLL_INTERVAL = 5.0


def next_live_page(response: Any, items: List[Any], after_seq: int) -> Tuple[int, bool, bool]:
    """Where a polling loop stands after one page of *items* (its sentences, or its scenes):
    ``(after_seq, has_more, finished)``.

    ``finished`` is True once the session is over and its last item was read.
    """
    pagination = response.data.pagination
    if pagination is not None and pagination.next_after_seq is not None:
        after_seq = pagination.next_after_seq
    elif items and items[-1].seq is not None:
        after_seq = items[-1].seq
    has_more = bool(pagination is not None and pagination.has_more)
    return after_seq, has_more, response.data.session.is_finished and not has_more


# --- The event stream (Server-Sent Events) ---

TIKTOK_LIVE_EVENTS_PATH = f"{TIKTOK_LIVE_TRANSCRIBE_PATH}/events"
YOUTUBE_LIVE_EVENTS_PATH = f"{YOUTUBE_LIVE_TRANSCRIBE_PATH}/events"
TIKTOK_LIVE_WATCH_EVENTS_PATH = f"{TIKTOK_LIVE_WATCH_PATH}/events"
YOUTUBE_LIVE_WATCH_EVENTS_PATH = f"{YOUTUBE_LIVE_WATCH_PATH}/events"
# The stream sends a comment line every 15 s when it has nothing else to send: a
# connection that stays silent this long is dead, and is opened again.
LIVE_EVENTS_READ_TIMEOUT = 60.0
# Seconds to wait before connecting again: this much the first time (or what the
# stream asked for with `retry:`), doubled after each failure in a row, up to the maximum.
LIVE_EVENTS_RECONNECT_DELAY = 1.0
LIVE_EVENTS_MAX_RECONNECT_DELAY = 30.0

_SSE_LINE_END = re.compile(rb"\r\n|\n|\r")
_UTF8_BOM = b"\xef\xbb\xbf"


class ServerSentEvent(NamedTuple):
    event: str
    data: str
    id: Optional[str]  # the `id:` line of this event, None when it has none


class SSEDecoder:
    """Turns the bytes of a ``text/event-stream`` response into events, however they are cut.

    Feed it the chunks as they arrive: lines end with LF, CRLF or CR, a line
    starting with ``:`` is a comment, several ``data:`` lines make one value
    joined with line breaks, and an empty line ends the event.
    """

    def __init__(self) -> None:
        self._buffer = b""
        self._started = False
        self._data: List[str] = []
        self._event = ""
        self._id: Optional[str] = None
        #: Milliseconds to wait before connecting again, when the stream said so (`retry:`).
        self.retry: Optional[int] = None
        #: The last `id:` received: what to resume after. A block made of an id alone, without
        #: data, is no event and still sets it (the stream opens with one).
        self.last_event_id: Optional[str] = None

    def feed(self, chunk: bytes) -> List[ServerSentEvent]:
        """The events these bytes complete, in order."""
        data = self._buffer + chunk
        if not self._started:
            if len(data) < len(_UTF8_BOM) and _UTF8_BOM.startswith(data):
                self._buffer = data
                return []
            self._started = True
            if data.startswith(_UTF8_BOM):
                data = data[len(_UTF8_BOM):]
        # A CR at the very end may be the first half of a CRLF cut in two: it waits for what follows.
        held = b""
        if data.endswith(b"\r"):
            data, held = data[:-1], b"\r"
        *lines, rest = _SSE_LINE_END.split(data)
        self._buffer = rest + held
        events = []
        for line in lines:
            event = self._line(line.decode("utf-8", errors="replace"))
            if event is not None:
                events.append(event)
        return events

    def _line(self, line: str) -> Optional[ServerSentEvent]:
        if not line:
            return self._dispatch()
        if line.startswith(":"):
            return None
        name, _, value = line.partition(":")
        if value.startswith(" "):
            value = value[1:]
        if name == "data":
            self._data.append(value)
        elif name == "event":
            self._event = value
        elif name == "id":
            if "\0" not in value:
                self._id = value
        elif name == "retry":
            if value.isascii() and value.isdigit():
                self.retry = int(value)
        return None

    def _dispatch(self) -> Optional[ServerSentEvent]:
        data, event, event_id = self._data, self._event, self._id
        self._data, self._event, self._id = [], "", None
        if event_id is not None:
            self.last_event_id = event_id
        if not data:
            return None
        return ServerSentEvent(event or "message", "\n".join(data), event_id)


def _event_id(raw: Optional[str]) -> Optional[int]:
    """An `id:` of the stream as the number it is, None when there is none or it is not one."""
    if raw is None or not (raw.isascii() and raw.isdigit()):
        return None
    return int(raw)


def _event_fields(sse: ServerSentEvent) -> Optional[Dict[str, Any]]:
    """What the events of both kinds of session share; None when the data is not a JSON object."""
    try:
        data = json.loads(sse.data)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    session_id = data.get("session_id")
    platform = data.get("platform")
    return {
        "event": sse.event,
        "id": _event_id(sse.id),
        "session_id": session_id if isinstance(session_id, str) else None,
        "platform": platform if isinstance(platform, str) else None,
        "data": data,
    }


def live_transcription_event(sse: ServerSentEvent) -> Optional[models.LiveTranscriptionEvent]:
    """The typed event of one Server-Sent Event of a transcription stream."""
    fields = _event_fields(sse)
    if fields is None:
        return None
    return models.LiveTranscriptionEvent(
        **fields,
        segment=parse_model(models.LiveTranscriptSegment, fields["data"]) if sse.event == "final" else None,
        partial=parse_model(models.LiveTranscriptPartial, fields["data"]) if sse.event == "partial" else None,
    )


def live_watch_event(sse: ServerSentEvent) -> Optional[models.LiveWatchEvent]:
    """The typed event of one Server-Sent Event of a watch stream."""
    fields = _event_fields(sse)
    if fields is None:
        return None
    return models.LiveWatchEvent(
        **fields, scene=parse_model(models.LiveScene, fields["data"]) if sse.event == "scene" else None)


class LiveEventStream:
    """What both clients share to follow the event stream of LIVE sessions.

    A client opens the connections and reads their bytes. This object says what
    to ask for (:meth:`request`), turns the bytes into events (:meth:`feed`,
    with *parse_event*: a transcription's events or a watch's),
    remembers the id of the last event to resume after it, and says when the
    stream is over (``finished``), whether a failure is worth another connection
    (:meth:`retries`) and how long to wait before it (:meth:`next_delay`).
    """

    def __init__(self, session_id: Optional[str] = None, *, after: Optional[int] = None,
                 reconnect: bool = True, parse_event: Callable[[ServerSentEvent], Any] = live_transcription_event) -> None:
        if after is not None and (isinstance(after, bool) or not isinstance(after, int) or after < 0):
            raise ValueError("after must be an event id: an integer, 0 or more")
        self.session_id = session_id or None
        self.reconnect = reconnect
        #: The last id received: the next connection resumes after it. It is an event's, or the
        #: one the stream opens with (the id it starts after), so that a connection cut before
        #: any event came still resumes where it should.
        self.last_event_id: Optional[int] = None
        #: True once the `ended` event of the session asked for was received.
        self.finished = False
        self._after = after
        self._parse_event = parse_event
        self._decoder = SSEDecoder()
        self._opened = False
        self._retry: Optional[int] = None
        self._failures = 0

    def request(self) -> Tuple[Dict[str, Any], Dict[str, str]]:
        """The query parameters and the headers of the next connection."""
        self._decoder = SSEDecoder()
        params: Dict[str, Any] = {}
        if self.session_id:
            params["session_id"] = self.session_id
        headers = {"Accept": "text/event-stream", "Cache-Control": "no-cache"}
        if self.last_event_id is not None:
            headers["Last-Event-ID"] = str(self.last_event_id)
        elif self._after is not None:
            params["after"] = self._after
        return params, headers

    def opened(self, status_code: int, content_type: Optional[str]) -> None:
        """A connection was accepted: check that what it carries is an event stream."""
        if content_type and "text/event-stream" not in content_type.lower():
            raise VidNavigatorError(
                f"Unexpected response ({status_code}): expected an event stream, got {content_type}",
                status_code=status_code,
            )
        self._opened = True

    def feed(self, chunk: bytes) -> List[Any]:
        """The events these bytes complete. Nothing is to be read after one that sets ``finished``."""
        if chunk:
            self._failures = 0  # the connection carries data: the next wait starts short again
        events: List[Any] = []
        for sse in self._decoder.feed(chunk):
            event = self._parse_event(sse)
            if event is None:
                continue
            events.append(event)
            if self.session_id and event.event == "ended" and event.session_id == self.session_id:
                self.finished = True
                break
        # Everything these bytes completed is handed over before the next read: the last id
        # they carried is where to resume, whether it came with an event or alone.
        received = _event_id(self._decoder.last_event_id)
        if received is not None:
            self.last_event_id = received
        if self._decoder.retry is not None:
            self._retry = self._decoder.retry
        return events

    def retries(self, error: VidNavigatorError) -> bool:
        """Whether to connect again after this failure, instead of raising it.

        The first connection raises whatever goes wrong. Once the stream has been
        open, a connection that breaks and an answer of the 5xx family (a
        deployment, a gateway) are worth another try; a 4xx answer never is.
        """
        if not self.reconnect or not self._opened:
            return False
        return error.status_code is None or error.status_code >= 500

    def next_delay(self) -> float:
        """Seconds to wait before the next connection."""
        first = LIVE_EVENTS_RECONNECT_DELAY if self._retry is None else self._retry / 1000.0
        delay = min(first * (2 ** min(self._failures, 16)), LIVE_EVENTS_MAX_RECONNECT_DELAY)
        self._failures += 1
        return delay


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

# A list of many results reads several YouTube pages, and may take up to about a
# minute: the client's timeout is raised to this for these calls only (the search
# with analysis included: it makes the same list first).
YOUTUBE_LIST_TIMEOUT = 60.0


def _youtube_list(path: str, payload: Dict[str, Any], include_usage: bool, model_cls: Any) -> Request:
    if include_usage:
        payload["include_usage"] = True
    return Request("POST", path, {"json_body": payload, "min_timeout": YOUTUBE_LIST_TIMEOUT}, _model(model_cls))


def _feature_list(features: Optional[List[str]]) -> Optional[List[str]]:
    """``features`` as a JSON list: a tuple becomes a list, a single string a list of one."""
    if features is None:
        return None
    if isinstance(features, str):
        return [features]
    return list(features)


def _youtube_search(
    analyze: bool,
    *,
    query: Optional[str],
    max_results: Optional[int],
    upload_date: Optional[str],
    focus: Optional[str],
    include_shorts: Optional[bool],
    type: Optional[str],
    length: Optional[str],
    features: Optional[List[str]],
    country: Optional[str],
    cursor: Optional[str],
    include_usage: bool,
    purpose: Optional[str] = None,
) -> Request:
    """``/youtube/search``, with or without the analysis: the same parameters either way.

    ``analyze`` is always sent: API deployments before 2026-12-20 analysed by default.
    The other fields are sent only when given.
    """
    if not query and not cursor:
        raise ValueError("Pass query, or the cursor of a previous call")
    payload = _with_optional(
        {"analyze": analyze},
        query=query,
        max_results=max_results,
        upload_date=upload_date,
        focus=focus,
        include_shorts=include_shorts,
        type=type,
        length=length,
        features=_feature_list(features),
        country=country,
        cursor=cursor,
        purpose=purpose,
    )
    model = models.YouTubeSearchAnalyzedResponse if analyze else models.YouTubeSearchListResponse
    return _youtube_list("/youtube/search", payload, include_usage, model)


def list_youtube_search(
    *,
    query: Optional[str] = None,
    max_results: Optional[int] = None,
    upload_date: Optional[str] = None,
    focus: Optional[str] = None,
    include_shorts: Optional[bool] = None,
    type: Optional[str] = None,
    length: Optional[str] = None,
    features: Optional[List[str]] = None,
    country: Optional[str] = None,
    cursor: Optional[str] = None,
    include_usage: bool = False,
) -> Request:
    """``/youtube/search`` with ``analyze: false``: YouTube's own results, without AI. Only the given fields are sent."""
    return _youtube_search(
        False,
        query=query,
        max_results=max_results,
        upload_date=upload_date,
        focus=focus,
        include_shorts=include_shorts,
        type=type,
        length=length,
        features=features,
        country=country,
        cursor=cursor,
        include_usage=include_usage,
    )


def search_youtube(
    *,
    query: Optional[str] = None,
    max_results: Optional[int] = None,
    upload_date: Optional[str] = None,
    focus: Optional[str] = None,
    include_shorts: Optional[bool] = None,
    type: Optional[str] = None,
    length: Optional[str] = None,
    features: Optional[List[str]] = None,
    country: Optional[str] = None,
    cursor: Optional[str] = None,
    purpose: Optional[str] = None,
    include_usage: bool = False,
) -> Request:
    """``/youtube/search`` with ``analyze: true``: the search of :func:`list_youtube_search`, with the
    same parameters, then each video found analysed against the query. Only the given fields are sent."""
    return _youtube_search(
        True,
        query=query,
        max_results=max_results,
        upload_date=upload_date,
        focus=focus,
        include_shorts=include_shorts,
        type=type,
        length=length,
        features=features,
        country=country,
        cursor=cursor,
        include_usage=include_usage,
        purpose=purpose,
    )


def partial_youtube_search(exc: PaymentRequiredError) -> Optional[models.YouTubeSearchAnalyzedResponse]:
    """The videos a ``/youtube/search`` 402 carries when credits ran out mid-analysis, else None.

    That 402 has ``status: "partial"`` and the videos found in ``data``, with their
    analysis when it was done; a 402 with ``status: "error"`` (the search could not
    start) carries none.
    """
    payload = exc.payload or {}
    if payload.get("status") == "partial" and payload.get("data"):
        return parse_model(models.YouTubeSearchAnalyzedResponse, payload)
    return None


def youtube_search(
    *,
    query: Optional[str] = None,
    analyze: bool = False,
    max_results: Optional[int] = None,
    focus: Optional[str] = None,
    include_usage: bool = False,
    upload_date: Optional[str] = None,
    include_shorts: Optional[bool] = None,
    type: Optional[str] = None,
    length: Optional[str] = None,
    features: Optional[List[str]] = None,
    country: Optional[str] = None,
    cursor: Optional[str] = None,
    purpose: Optional[str] = None,
) -> Request:
    """The request of ``search_youtube``: YouTube's own results by default, analysed with ``analyze=True``.

    Without analysis it is :func:`list_youtube_search`'s request; with it, :func:`search_youtube`'s.
    Both take the same parameters; ``purpose`` only changes the analysis, so it needs
    ``analyze=True`` (``ValueError`` before anything is sent).
    """
    if purpose is not None and not analyze:
        raise ValueError("purpose needs analyze=True")
    return _youtube_search(
        bool(analyze),
        query=query,
        max_results=max_results,
        upload_date=upload_date,
        focus=focus,
        include_shorts=include_shorts,
        type=type,
        length=length,
        features=features,
        country=country,
        cursor=cursor,
        include_usage=include_usage,
        purpose=purpose,
    )


def list_youtube_live(
    *,
    query: Optional[str] = None,
    max_results: Optional[int] = None,
    focus: Optional[str] = None,
    features: Optional[List[str]] = None,
    country: Optional[str] = None,
    cursor: Optional[str] = None,
    include_usage: bool = False,
) -> Request:
    """``/youtube/live/search``: YouTube broadcasts live now, without AI. Only the given fields are sent."""
    if not query and not cursor:
        raise ValueError("Pass query, or the cursor of a previous call")
    payload = _with_optional(
        {},
        query=query,
        max_results=max_results,
        focus=focus,
        features=_feature_list(features),
        country=country,
        cursor=cursor,
    )
    return _youtube_list("/youtube/live/search", payload, include_usage, models.YouTubeSearchListResponse)


def list_youtube_channel_videos(
    *,
    channel: Optional[str] = None,
    sort: Optional[str] = None,
    max_results: Optional[int] = None,
    cursor: Optional[str] = None,
    include_usage: bool = False,
) -> Request:
    """``/youtube/channel``: the videos of a channel's Videos tab. Only the given fields are sent."""
    if not channel and not cursor:
        raise ValueError("Pass channel, or the cursor of a previous call")
    payload = _with_optional({}, channel=channel, sort=sort, max_results=max_results, cursor=cursor)
    return _youtube_list("/youtube/channel", payload, include_usage, models.YouTubeChannelVideosResponse)


def get_youtube_live_info(
    *,
    video_id: Optional[str] = None,
    url: Optional[str] = None,
    channel: Optional[str] = None,
    include_comments: Optional[bool] = None,
    comments_limit: Optional[int] = None,
    include_usage: bool = False,
) -> Request:
    """``/youtube/live/info``: one live, by exactly one of video_id, url or channel. Only the given fields are sent."""
    _check_exactly_one(video_id=video_id, url=url, channel=channel)
    payload = _with_optional(
        {},
        video_id=video_id,
        url=url,
        channel=channel,
        include_comments=include_comments,
        comments_limit=comments_limit,
    )
    # It usually answers in 1-2 s, and the API asks for a client timeout of 60 s: the lists' minimum.
    return _youtube_list("/youtube/live/info", payload, include_usage, models.YouTubeLiveInfoResponse)


# ---------------------------------------------------------------------------
# Snapchat (no AI, answered at once)
# ---------------------------------------------------------------------------

def _snapchat(path: str, payload: Dict[str, Any], include_usage: bool, model_cls: Any) -> Request:
    if include_usage:
        payload["include_usage"] = True
    return _json("POST", path, payload, model_cls)


def search_snapchat(*, query: str, country: Optional[str] = None, include_usage: bool = False) -> Request:
    """``/snapchat/search``. Only the given fields are sent."""
    return _snapchat("/snapchat/search", _with_optional({"query": query}, country=country),
                     include_usage, models.SnapchatSearchResponse)


def get_snapchat_hashtag_videos(*, hashtag: str, include_usage: bool = False) -> Request:
    """``/snapchat/hashtag``."""
    return _snapchat("/snapchat/hashtag", {"hashtag": hashtag}, include_usage, models.SnapchatHashtagResponse)


def get_snapchat_topic_videos(*, topic: str, include_usage: bool = False) -> Request:
    """``/snapchat/topic``."""
    return _snapchat("/snapchat/topic", {"topic": topic}, include_usage, models.SnapchatTopicResponse)


def get_snapchat_trending_videos(
    *,
    country: Optional[str] = None,
    max_results: Optional[int] = None,
    cursor: Optional[str] = None,
    include_usage: bool = False,
) -> Request:
    """``/snapchat/trending``. Only the given fields are sent."""
    payload = _with_optional({}, country=country, max_results=max_results, cursor=cursor)
    return _snapchat("/snapchat/trending", payload, include_usage, models.SnapchatTrendingResponse)


def get_snapchat_place_snaps(*, place: str, include_usage: bool = False) -> Request:
    """``/snapchat/geo/search``."""
    return _snapchat("/snapchat/geo/search", {"place": place}, include_usage, models.SnapchatPlaceResponse)


def get_snapchat_profile(*, username: str, include_snaps: bool = False, include_usage: bool = False) -> Request:
    """``/snapchat/profile``. ``include_snaps`` is sent only when True."""
    payload: Dict[str, Any] = {"username": username}
    if include_snaps:
        payload["include_snaps"] = True
    return _snapchat("/snapchat/profile", payload, include_usage, models.SnapchatProfileResponse)


def get_snapchat_video(*, url: str, include_usage: bool = False) -> Request:
    """``/snapchat/video``."""
    return _snapchat("/snapchat/video", {"url": url}, include_usage, models.SnapchatVideoResponse)


# ---------------------------------------------------------------------------
# Facebook (no AI, answered at once)
# ---------------------------------------------------------------------------

# A call that returns many results, or reads far back to find them, takes longer than
# the client's default timeout: it is raised to this for these calls only.
FACEBOOK_TIMEOUT = 120.0


def _facebook(path: str, payload: Dict[str, Any], include_usage: bool, model_cls: Any) -> Request:
    if include_usage:
        payload["include_usage"] = True
    return Request("POST", path, {"json_body": payload, "min_timeout": FACEBOOK_TIMEOUT}, _model(model_cls))


def search_facebook(
    *,
    query: Optional[str] = None,
    sort: Optional[str] = None,
    match: Optional[str] = None,
    max_results: Optional[int] = None,
    after_datetime: Optional[DateLike] = None,
    before_datetime: Optional[DateLike] = None,
    country: Optional[str] = None,
    location_id: Optional[str] = None,
    cursor: Optional[str] = None,
    include_usage: bool = False,
) -> Request:
    """``/facebook/search``. Only the given fields are sent."""
    if not query and not cursor:
        raise ValueError("Pass query, or the cursor of a previous call")
    payload = _with_optional(
        {},
        query=query,
        sort=sort,
        match=match,
        max_results=max_results,
        after_datetime=None if after_datetime is None else format_datetime(after_datetime),
        before_datetime=None if before_datetime is None else format_datetime(before_datetime),
        country=country,
        location_id=location_id,
        cursor=cursor,
    )
    return _facebook("/facebook/search", payload, include_usage, models.FacebookSearchResponse)


def list_facebook_posts(
    *,
    url: Optional[str] = None,
    max_results: Optional[int] = None,
    after_datetime: Optional[DateLike] = None,
    before_datetime: Optional[DateLike] = None,
    cursor: Optional[str] = None,
    include_usage: bool = False,
) -> Request:
    """``/facebook/posts``: the posts of a page, a public profile or a public group. Only the given fields are sent."""
    if not url and not cursor:
        raise ValueError("Pass url, or the cursor of a previous call")
    payload = _with_optional(
        {},
        url=url,
        max_results=max_results,
        after_datetime=None if after_datetime is None else format_datetime(after_datetime),
        before_datetime=None if before_datetime is None else format_datetime(before_datetime),
        cursor=cursor,
    )
    return _facebook("/facebook/posts", payload, include_usage, models.FacebookPostsResponse)


def get_facebook_post(*, url: str, include_usage: bool = False) -> Request:
    """``/facebook/post``."""
    return _facebook("/facebook/post", {"url": url}, include_usage, models.FacebookPostResponse)


def list_facebook_comments(
    *,
    url: Optional[str] = None,
    sort: Optional[str] = None,
    include_replies: Optional[bool] = None,
    max_results: Optional[int] = None,
    cursor: Optional[str] = None,
    include_usage: bool = False,
) -> Request:
    """``/facebook/comments``: the comments of a post and their replies. Only the given fields are sent."""
    if not url and not cursor:
        raise ValueError("Pass url, or the cursor of a previous call")
    payload = _with_optional(
        {},
        url=url,
        sort=sort,
        include_replies=include_replies,
        max_results=max_results,
        cursor=cursor,
    )
    return _facebook("/facebook/comments", payload, include_usage, models.FacebookCommentsResponse)


# ---------------------------------------------------------------------------
# Instagram (no AI, answered at once)
# ---------------------------------------------------------------------------

# Instagram can take longer than the client's default timeout: it is raised to this for these calls only.
INSTAGRAM_TIMEOUT = 90.0


def _instagram(path: str, payload: Dict[str, Any], include_usage: bool, model_cls: Any) -> Request:
    if include_usage:
        payload["include_usage"] = True
    return Request("POST", path, {"json_body": payload, "min_timeout": INSTAGRAM_TIMEOUT}, _model(model_cls))


def search_instagram(
    *,
    query: Optional[str] = None,
    mode: str = "popular",
    cursor: Optional[str] = None,
    include_usage: bool = False,
) -> Request:
    """``/instagram/search``. ``mode`` is sent with the words; a cursor already carries it."""
    if not query and not cursor:
        raise ValueError("Pass query, or the cursor of a previous call")
    payload = _with_optional({}, query=query, mode=None if cursor else mode, cursor=cursor)
    return _instagram("/instagram/search", payload, include_usage, models.InstagramSearchResponse)


def get_instagram_profile(*, username: str, include_usage: bool = False) -> Request:
    """``/instagram/profile``."""
    return _instagram(
        "/instagram/profile", {"username": username}, include_usage, models.InstagramProfileResponse,
    )


def _instagram_profile_list(path: str, username: Optional[str], cursor: Optional[str], include_usage: bool,
                            model_cls: Any) -> Request:
    if not username and not cursor:
        raise ValueError("Pass username, or the cursor of a previous call")
    return _instagram(path, _with_optional({}, username=username, cursor=cursor), include_usage, model_cls)


def list_instagram_posts(
    *,
    username: Optional[str] = None,
    cursor: Optional[str] = None,
    include_usage: bool = False,
) -> Request:
    """``/instagram/posts``: the photos, carousels, videos and reels of a profile."""
    return _instagram_profile_list(
        "/instagram/posts", username, cursor, include_usage, models.InstagramPostsResponse,
    )


def list_instagram_reels(
    *,
    username: Optional[str] = None,
    cursor: Optional[str] = None,
    include_usage: bool = False,
) -> Request:
    """``/instagram/reels``: the reels of a profile, with their counts."""
    return _instagram_profile_list(
        "/instagram/reels", username, cursor, include_usage, models.InstagramReelsResponse,
    )


def get_instagram_post(*, url: str, include_usage: bool = False) -> Request:
    """``/instagram/post``."""
    return _instagram("/instagram/post", {"url": url}, include_usage, models.InstagramPostResponse)


def list_instagram_comments(
    *,
    url: Optional[str] = None,
    cursor: Optional[str] = None,
    include_usage: bool = False,
) -> Request:
    """``/instagram/comments``: the comments of a post or a reel."""
    if not url and not cursor:
        raise ValueError("Pass url, or the cursor of a previous call")
    return _instagram(
        "/instagram/comments", _with_optional({}, url=url, cursor=cursor), include_usage,
        models.InstagramCommentsResponse,
    )


def search_files(*, query: str, namespace_ids: Optional[List[str]] = None,
                 include_usage: bool = False) -> Request:
    payload = _with_optional({"query": query, "include_usage": include_usage}, namespace_ids=namespace_ids)
    return _json("POST", "/search/file", payload, models.FileSearchResponse)


# ---------------------------------------------------------------------------
# Namespaces
# ---------------------------------------------------------------------------

def get_namespaces() -> Request:
    return Request("GET", "/namespaces", {}, _model(models.NamespaceListResponse))


def create_namespace(name: str) -> Request:
    return _json("POST", "/namespaces", {"name": name}, models.NamespaceResponse)


def update_namespace(namespace_id: str, name: str) -> Request:
    return _json("PUT", f"/namespaces/{namespace_id}", {"name": name}, models.MessageResponse)


def delete_namespace(namespace_id: str) -> Request:
    return Request("DELETE", f"/namespaces/{namespace_id}", {}, _model(models.MessageResponse))


def update_file_namespaces(file_id: str, namespace_ids: List[str]) -> Request:
    return _json("PUT", f"/file/{file_id}/namespaces", {"namespace_ids": namespace_ids},
                 models.FileNamespacesResponse)


# ---------------------------------------------------------------------------
# System and tweets
# ---------------------------------------------------------------------------

def get_usage() -> Request:
    return Request("GET", "/usage", {}, _model(models.UsageResponse))


def health_check() -> Request:
    return Request("GET", "/health", {}, _model(models.HealthResponse))


def submit_tweet_statement(
    *,
    tweet_id: str,
    include_scenes: bool = False,
    webhook_url: Optional[str] = None,
) -> Request:
    payload = _with_optional(
        {"tweet_id": tweet_id},
        # Sent only when asked for: a request that does not use the scenes is the one it always was.
        include_scenes=True if include_scenes else None,
        webhook_url=webhook_url,
    )
    return _submit("tweet_statement", _json("POST", "/tweet/statement/async", payload,
                                            models.AsyncJobSubmitResponse))


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------

def submitted_task_id(job_type: str, submitted: Any) -> str:
    task_id = submitted.data.task_id if submitted.data is not None else None
    if not task_id:
        raise VidNavigatorError(f"{job_type} submit response did not include a task_id")
    return task_id


def decode_response(response: Any, *, ok: bool, reason_attr: str) -> Any:
    """Return the JSON payload of a successful response, or raise the matching SDK error.

    Works for both ``requests`` and ``httpx`` responses; ``reason_attr`` names
    the attribute holding the HTTP reason phrase (``reason`` / ``reason_phrase``).
    """
    from .exceptions import error_from_response

    try:
        payload = response.json()
    except ValueError:
        payload = {"status": "error", "message": response.text}
    if ok:
        return payload
    if not isinstance(payload, dict):
        payload = {"status": "error", "message": str(payload)}
    raise error_from_response(response.status_code, payload, reason=getattr(response, reason_attr))
