"""VidNavigator Developer API Python client."""

from __future__ import annotations

import time
from typing import Any, Callable, Dict, Iterator, List, Literal, Optional, Union, overload
import requests

from .exceptions import PaymentRequiredError, VidNavigatorError
from .jobs import DEFAULT_JOB_TIMEOUT, Job
from .operations import Operation
from . import _core, models
from ._core import (  # noqa: F401  (re-exported for backwards compatibility)
    DEFAULT_BASE_URL,
    USER_AGENT,
    DateLike,
    Request,
    format_datetime as _format_datetime,
    guess_schema_content_type as _guess_schema_content_type,
    parse_model as _parse_model,
)


def _stream_chunks(response: requests.Response) -> Iterator[bytes]:
    """The bytes of a streamed response, as they arrive.

    A chunked answer (what a stream is over HTTP/1.1) is read chunk by chunk.
    One that is not is read byte by byte: a larger read would only return once
    that many bytes had come, and hold the events back until then.
    """
    chunked = getattr(getattr(response, "raw", None), "chunked", False)
    return response.iter_content(chunk_size=None if chunked else 1)


class VidNavigatorClient:
    """Client for interacting with the VidNavigator Developer API.

    Parameters
    ----------
    api_key:
        Your VidNavigator API key. This is sent via the *X-API-Key* header.
    base_url:
        Override the default API base URL (useful for testing/staging).
    timeout:
        Request timeout (seconds).
    session:
        Optional *requests.Session* to use. If *None*, a new session is created.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: int | float = 30,
        session: Optional[requests.Session] = None,
    ) -> None:
        api_key = _core.resolve_api_key(api_key)
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers.update(_core.default_headers(api_key))

        # One object per background job, like the JavaScript SDK: call it to
        # wait for the result, `.submit(...)` for a handle, `.resume(task_id)`.
        self.transcribe = Operation("transcribe", self.transcribe_video, self.submit_transcribe_video,
                                    self.resume_job)
        self.watch = Operation("watch", self.watch_video, self.submit_watch_video, self.resume_job)
        self.extract_video = Operation("extract_video", self.extract_video_data,
                                       self.submit_extract_video_data, self.resume_job)
        self.tweet_statement = Operation("tweet_statement", self.get_tweet_statement,
                                         self.submit_tweet_statement, self.resume_job)
        self.tiktok_profile = Operation("tiktok_profile", self.scrape_tiktok_profile,
                                        self.submit_tiktok_profile_scrape, self.resume_job)
        self.tiktok_search = Operation("tiktok_search", self.search_tiktok, self.submit_tiktok_search,
                                       self.resume_job)
        self.tiktok_live_search = Operation("tiktok_live_search", self.search_tiktok_live,
                                            self.submit_tiktok_live_search, self.resume_job)

    # ---------------------------------------------------------------------
    # Internal helpers
    # ---------------------------------------------------------------------
    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        files: Any = None,
        stream: bool = False,
        min_timeout: Optional[float] = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        timeout = self.timeout
        if min_timeout is not None and isinstance(timeout, (int, float)):
            # A call known to run long raises the timeout, never lowers it.
            timeout = max(timeout, min_timeout)
        try:
            response = self.session.request(
                method,
                url,
                params=params,
                json=json_body,
                data=data,
                files=files,
                timeout=timeout,
                stream=stream,
            )
        except requests.RequestException as exc:
            raise VidNavigatorError(f"Request failed: {exc}") from exc

        if stream:
            return response
        return _core.decode_response(response, ok=response.ok, reason_attr="reason")

    def _call(self, req: Request) -> Any:
        """Send a request built by :mod:`vidnavigator._core` and parse the response."""
        if req.upload is None:
            raw = self._request(req.method, req.path, **req.kwargs)
        else:
            up = req.upload
            with open(up.path, "rb") as fp:
                files = {up.field: (up.filename, fp, up.content_type)}
                raw = self._request(req.method, req.path, files=files, **req.kwargs)
        return req.parse(raw)

    def _submit(self, req: Request) -> Job:
        submitted = self._call(req)
        task_id = _core.submitted_task_id(req.job_type, submitted)
        return Job(self, req.job_type, task_id, submit_response=submitted)

    # ---------------------------------------------------------------------
    # Background jobs
    # ---------------------------------------------------------------------

    def resume_job(self, job_type: str, task_id: str) -> Job:
        """Rebuild the handle of a job submitted earlier from its ``task_id``.

        *job_type* is one of ``"transcribe"``, ``"watch"``, ``"extract_video"``,
        ``"tweet_statement"``, ``"tiktok_profile"``, ``"tiktok_search"`` or
        ``"tiktok_live_search"``.
        Use it after an :class:`~vidnavigator.TaskTimeoutError`, a restart,
        or a webhook delivery. Results stay readable for 1 hour after the job
        finishes.
        """
        return Job(self, job_type, task_id)

    # ---------------------------------------------------------------------
    # Public API methods
    # ---------------------------------------------------------------------

    # Transcripts ------------------------------------------------------------------
    def get_transcript(
        self,
        *,
        video_url: str,
        language: Optional[str] = None,
        metadata_only: bool = False,
        fallback_to_metadata: bool = False,
        transcript_text: bool = False,
        translate_to: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.TranscriptResponse:
        """Extract a transcript from any supported online video.

        The endpoint auto-detects the platform from *video_url* (YouTube, Vimeo,
        X/Twitter, TikTok, Facebook, Dailymotion, Loom, etc.). For Instagram, use
        :meth:`transcribe_video` (speech-to-text) instead.

        *translate_to* also returns the transcript in another language, in
        ``translation``: see :meth:`transcribe_video`.

        Set *include_usage* to receive a per-call ``usage`` block on the response.
        """
        return self._call(_core.get_transcript(
            video_url=video_url,
            language=language,
            metadata_only=metadata_only,
            fallback_to_metadata=fallback_to_metadata,
            transcript_text=transcript_text,
            translate_to=translate_to,
            include_usage=include_usage,
        ))

    def submit_transcribe_video(
        self,
        *,
        video_url: str,
        transcript_text: bool = False,
        all_videos: bool = False,
        include_speakers: Optional[bool] = None,
        translate_to: Optional[str] = None,
        webhook_url: Optional[str] = None,
    ) -> Job:
        """Start a speech-to-text transcription job and return its handle immediately.

        Call ``.result()`` on the handle to wait for a
        :class:`~vidnavigator.models.TranscriptResponse` (or
        :class:`~vidnavigator.models.TranscribeAllVideosResponse` when
        *all_videos* is True), or ``.status()`` to check on it.

        *include_speakers* adds a ``speaker`` label to each segment, and
        *translate_to* also returns the transcript in another language: see
        :meth:`transcribe_video`.

        *webhook_url* is passed through to the API: it overrides your
        account-level default webhook, and ``""`` opts this job out of it.
        Polling works whether or not a webhook is configured.
        """
        return self._submit(_core.submit_transcribe_video(
            video_url=video_url,
            transcript_text=transcript_text,
            all_videos=all_videos,
            include_speakers=include_speakers,
            translate_to=translate_to,
            webhook_url=webhook_url,
        ))

    def transcribe_video(
        self,
        *,
        video_url: str,
        transcript_text: bool = False,
        all_videos: bool = False,
        include_speakers: Optional[bool] = None,
        translate_to: Optional[str] = None,
        include_usage: bool = False,
        webhook_url: Optional[str] = None,
        timeout: Optional[float] = DEFAULT_JOB_TIMEOUT,
    ) -> Union[models.TranscriptResponse, models.TranscribeAllVideosResponse]:
        """Transcribe an online video using speech-to-text and wait for the result.

        Runs as a background job (``POST /transcribe/async`` then polling), so
        long media is not subject to the synchronous endpoint's duration limit.
        When *all_videos* is True (carousel posts), the response includes
        *carousel_info* and *videos* instead of a single *video_info*.

        With *include_speakers*, each segment has a ``speaker`` label (``A``,
        ``B``...); with *transcript_text* as well, the text has one line per
        speaker turn, each starting with its label (``A: ...``). The label
        tells voices apart, it does not identify people. When the speakers of a
        video could not be told apart, its transcript comes without labels and
        ``speakers_error`` is set next to it.

        With *translate_to* (a 2-letter code, such as ``"fr"``), the transcript
        also comes in that language, in ``translation``: one segment for each
        segment, with the same times and ``speaker``, or one text with
        *transcript_text*. ``transcript`` stays in the language of the video.
        When it could not be translated, ``translation_error`` is set instead,
        and the rest of the result is complete.

        Raises :class:`~vidnavigator.TaskTimeoutError` (carrying the
        ``task_id``) if the job is still running after *timeout* seconds.
        """
        job = self.submit_transcribe_video(
            video_url=video_url,
            transcript_text=transcript_text,
            all_videos=all_videos,
            include_speakers=include_speakers,
            translate_to=translate_to,
            webhook_url=webhook_url,
        )
        return job.result(timeout=timeout, include_usage=include_usage)

    # Watch ------------------------------------------------------------------------
    def submit_watch_video(
        self,
        *,
        video_url: str,
        include_transcript: bool = True,
        transcript_text: bool = False,
        include_speakers: Optional[bool] = None,
        webhook_url: Optional[str] = None,
    ) -> Job:
        """Start watching a video and return the job's handle immediately.

        Call ``.result()`` on the handle to wait for a
        :class:`~vidnavigator.models.WatchResponse`, or ``.status()`` to check
        on it. Same parameters as :meth:`watch_video`.
        """
        return self._submit(_core.submit_watch_video(
            video_url=video_url,
            include_transcript=include_transcript,
            transcript_text=transcript_text,
            include_speakers=include_speakers,
            webhook_url=webhook_url,
        ))

    def watch_video(
        self,
        *,
        video_url: str,
        include_transcript: bool = True,
        transcript_text: bool = False,
        include_speakers: Optional[bool] = None,
        include_usage: bool = False,
        webhook_url: Optional[str] = None,
        timeout: Optional[float] = DEFAULT_JOB_TIMEOUT,
    ) -> models.WatchResponse:
        """Read what a video shows, next to what it says, and wait for the result.

        ``.data.scenes`` lists the scenes in order: for each one its ``start``
        and ``end`` in seconds, a ``description`` of the picture and the
        ``on_screen_text``. ``.data.transcript`` holds what is said. Works with
        every platform :meth:`get_transcript` and :meth:`transcribe_video`
        support.

        Parameters
        ----------
        include_transcript:
            Set to False for the scenes only. With the default, a video without
            a transcript is not an error: ``.data.transcript`` is empty and
            ``.data.transcript_error`` says why.
        transcript_text:
            Return the transcript as one string instead of segments.
        include_speakers:
            Add a ``speaker`` label (``A``, ``B``...) to each segment of the
            transcript; with *transcript_text* as well, the text has one line
            per speaker turn, each starting with its label (``A: ...``). The
            label tells voices apart, it does not identify people. The
            transcript then always comes from speech-to-text, even when the
            video has captions. When the speakers of the video could not be told
            apart, the transcript comes without labels and
            ``.data.speakers_error`` is set. Ignored with
            ``include_transcript=False``.

        Runs as a background job (``POST /watch/async`` then polling), so long
        videos are not subject to the synchronous endpoint's duration limit.
        Raises :class:`~vidnavigator.TaskTimeoutError` (carrying the
        ``task_id``) if the job is still running after *timeout* seconds.
        """
        job = self.submit_watch_video(
            video_url=video_url,
            include_transcript=include_transcript,
            transcript_text=transcript_text,
            include_speakers=include_speakers,
            webhook_url=webhook_url,
        )
        return job.result(timeout=timeout, include_usage=include_usage)

    # Files ------------------------------------------------------------------------
    def get_files(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        status: Optional[str] = None,
        namespace_id: Optional[str] = None,
    ) -> models.FilesListResponse:
        """Retrieve a paginated list of uploaded files.

        Parameters
        ----------
        namespace_id:
            Filter by namespace. Only files in this namespace are returned.
        """
        return self._call(_core.get_files(
            limit=limit, offset=offset, status=status, namespace_id=namespace_id,
        ))

    def get_file(
        self,
        file_id: str,
        *,
        transcript_text: bool = False,
    ) -> models.FileResponse:
        """Retrieve details (and transcript) for a specific file."""
        return self._call(_core.get_file(file_id, transcript_text=transcript_text))

    # Extraction -------------------------------------------------------------------
    def submit_extract_video_data(
        self,
        *,
        video_url: str,
        schema: Optional[Dict[str, Any]] = None,
        schema_file: Optional[str] = None,
        what_to_extract: Optional[str] = None,
        transcribe: bool = True,
        include_scenes: bool = False,
        include_transcript: bool = True,
        webhook_url: Optional[str] = None,
    ) -> Job:
        """Start a structured-data extraction job and return its handle immediately.

        Pass ``schema`` (a standard JSON Schema, e.g. a Pydantic model's
        ``model_json_schema()``) to send a JSON request body, or ``schema_file``
        to upload a JSON/YAML schema file as multipart/form-data, or neither with
        ``what_to_extract``: the schema is then written from that text and comes
        back on ``.extraction_schema``. A schema is validated at submit time, so
        an invalid one raises before anything is billed.
        ``.result()`` on the handle returns an
        :class:`~vidnavigator.models.ExtractionApiResponse`. Same parameters as
        :meth:`extract_video_data`.
        """
        return self._submit(_core.submit_extract_video_data(
            video_url=video_url,
            schema=schema,
            schema_file=schema_file,
            what_to_extract=what_to_extract,
            transcribe=transcribe,
            include_scenes=include_scenes,
            include_transcript=include_transcript,
            webhook_url=webhook_url,
        ))

    def extract_video_data(
        self,
        *,
        video_url: str,
        schema: Optional[Dict[str, Any]] = None,
        schema_file: Optional[str] = None,
        what_to_extract: Optional[str] = None,
        transcribe: bool = True,
        include_usage: bool = False,
        include_scenes: bool = False,
        include_transcript: bool = True,
        webhook_url: Optional[str] = None,
        timeout: Optional[float] = DEFAULT_JOB_TIMEOUT,
    ) -> models.ExtractionApiResponse:
        """Extract structured data from an online video and wait for the result.

        Runs as a background job (``POST /extract/async`` then polling).
        The extracted fields are in ``.data`` and the video's metadata in
        ``.video_info``.

        With ``include_scenes=True`` the fields can also be filled from what
        the video shows (a price on screen, a product, a caption), not only
        from what is said; ``.frames_analyzed`` is then the number of frames
        read. Add ``include_transcript=False`` to fill them from what is shown
        alone: what is said is neither fetched nor transcribed.
        """
        job = self.submit_extract_video_data(
            video_url=video_url,
            schema=schema,
            schema_file=schema_file,
            what_to_extract=what_to_extract,
            transcribe=transcribe,
            include_scenes=include_scenes,
            include_transcript=include_transcript,
            webhook_url=webhook_url,
        )
        return job.result(timeout=timeout, include_usage=include_usage)

    def extract_file_data(
        self,
        *,
        file_id: str,
        schema: Optional[Dict[str, Any]] = None,
        schema_file: Optional[str] = None,
        what_to_extract: Optional[str] = None,
        include_usage: bool = False,
        include_scenes: bool = False,
        include_transcript: bool = True,
    ) -> models.ExtractionApiResponse:
        """Extract structured data from an uploaded file, with a JSON Schema or from ``what_to_extract`` alone.

        Pass ``schema`` (a standard JSON Schema) to send a JSON request body, or
        ``schema_file`` to upload a JSON/YAML schema file as multipart/form-data,
        or neither with ``what_to_extract``: the schema is then written from that
        text and comes back on ``.extraction_schema``.

        With ``include_scenes=True`` the fields can also be filled from the
        scenes kept with the file; while the file has none, the call raises
        :class:`~vidnavigator.ScenesNotAvailableError` (see
        :meth:`watch_file`). Add ``include_transcript=False`` to fill them from
        the scenes alone.
        """
        return self._call(_core.extract_file_data(
            file_id=file_id,
            schema=schema,
            schema_file=schema_file,
            what_to_extract=what_to_extract,
            include_usage=include_usage,
            include_scenes=include_scenes,
            include_transcript=include_transcript,
        ))

    # TikTok -----------------------------------------------------------------------
    def submit_tiktok_profile_scrape(
        self,
        *,
        profile_url: str,
        max_posts: Optional[int] = None,
        after_datetime: Optional[DateLike] = None,
        before_datetime: Optional[DateLike] = None,
        min_likes: Optional[int] = None,
        max_likes: Optional[int] = None,
        webhook_url: Optional[str] = None,
    ) -> Job:
        """Start a job that lists the videos of a TikTok profile and return its handle immediately.

        Datetime filters must be YYYY-MM-DD strings or ISO format with timezone.
        ``date`` and ``datetime`` values are accepted and serialized automatically.

        ``.result(limit=..., cursor=...)`` on the handle waits and returns a
        :class:`~vidnavigator.models.TikTokProfileResponse` page; page further
        with :meth:`get_tiktok_profile_scrape`. *webhook_url* is passed through
        (``""`` opts out of your account default); the event carries a summary
        only.
        """
        return self._submit(_core.submit_tiktok_profile_scrape(
            profile_url=profile_url,
            max_posts=max_posts,
            after_datetime=after_datetime,
            before_datetime=before_datetime,
            min_likes=min_likes,
            max_likes=max_likes,
            webhook_url=webhook_url,
        ))

    def scrape_tiktok_profile(
        self,
        *,
        profile_url: str,
        max_posts: Optional[int] = None,
        after_datetime: Optional[DateLike] = None,
        before_datetime: Optional[DateLike] = None,
        min_likes: Optional[int] = None,
        max_likes: Optional[int] = None,
        webhook_url: Optional[str] = None,
        limit: Optional[int] = None,
        include_usage: bool = False,
        timeout: Optional[float] = DEFAULT_JOB_TIMEOUT,
    ) -> models.TikTokProfileResponse:
        """List the videos of a TikTok profile: wait for every matching one, all pages merged.

        Pass *limit* to get only the first page of that size, then page further
        with :meth:`get_tiktok_profile_scrape` using ``response.data.task_id``
        and ``response.data.pagination.next_cursor``.
        """
        job = self.submit_tiktok_profile_scrape(
            profile_url=profile_url,
            max_posts=max_posts,
            after_datetime=after_datetime,
            before_datetime=before_datetime,
            min_likes=min_likes,
            max_likes=max_likes,
            webhook_url=webhook_url,
        )
        return job.result(timeout=timeout, include_usage=include_usage, limit=limit)

    def get_tiktok_profile_scrape(
        self,
        task_id: str,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        include_usage: bool = False,
    ) -> models.TikTokProfileResponse:
        """Fetch a TikTok profile task once and retrieve a page of videos.

        Set *include_usage* to receive a ``usage`` block (only populated once the
        task is ``completed``). Polling itself is free.
        """
        return self._call(_core.get_tiktok_profile_scrape(
            task_id, cursor=cursor, limit=limit, include_usage=include_usage,
        ))

    def submit_tiktok_search(
        self,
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
    ) -> Job:
        """Start a TikTok keyword search job and return its handle immediately.

        Parameters
        ----------
        sort_by:
            ``"relevance"``, ``"most_liked"`` or ``"newest"`` (applied by TikTok).
            When omitted, results come back newest first.
        published_within:
            ``"all"``, ``"past_24_hours"``, ``"this_week"``, ``"this_month"``,
            ``"last_3_months"`` or ``"last_6_months"`` (rolling windows).
        country:
            Two-letter country code (``"fr"``, ``"de"``, ...) whose TikTok
            results you get. Defaults to ``"ca"``; ``"us"`` is not supported.
            The API lists the accepted codes.
        webhook_url:
            Passed through to the API (``""`` opts out of your account
            default). The event carries a summary only.
        """
        return self._submit(_core.submit_tiktok_search(
            query=query,
            max_results=max_results,
            parallel_search_slices=parallel_search_slices,
            sort_by=sort_by,
            published_within=published_within,
            after_datetime=after_datetime,
            before_datetime=before_datetime,
            min_likes=min_likes,
            max_likes=max_likes,
            min_views=min_views,
            max_views=max_views,
            country=country,
            webhook_url=webhook_url,
        ))

    def search_tiktok(
        self,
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
        limit: Optional[int] = None,
        include_usage: bool = False,
        timeout: Optional[float] = DEFAULT_JOB_TIMEOUT,
    ) -> models.TikTokSearchResponse:
        """Run a TikTok keyword search and wait for every result, all pages merged.

        Pass *limit* to get only the first page of that size, then page further
        with :meth:`get_tiktok_search`. See :meth:`submit_tiktok_search` for the
        parameters.
        """
        job = self.submit_tiktok_search(
            query=query,
            max_results=max_results,
            parallel_search_slices=parallel_search_slices,
            sort_by=sort_by,
            published_within=published_within,
            after_datetime=after_datetime,
            before_datetime=before_datetime,
            min_likes=min_likes,
            max_likes=max_likes,
            min_views=min_views,
            max_views=max_views,
            country=country,
            webhook_url=webhook_url,
        )
        return job.result(timeout=timeout, include_usage=include_usage, limit=limit)

    def get_tiktok_search(
        self,
        task_id: str,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        include_usage: bool = False,
    ) -> models.TikTokSearchResponse:
        """Fetch a TikTok keyword search task once and retrieve a page of results.

        Set *include_usage* to receive a ``usage`` block (only populated once the
        task is ``completed``). Polling itself is free.
        """
        return self._call(_core.get_tiktok_search(
            task_id, cursor=cursor, limit=limit, include_usage=include_usage,
        ))

    def submit_tiktok_live_search(
        self,
        *,
        query: str,
        max_results: Optional[int] = None,
        country: Optional[str] = None,
        include_stream_urls: Optional[bool] = None,
        webhook_url: Optional[str] = None,
    ) -> Job:
        """Start a search of TikTok LIVE rooms broadcasting now, and return its handle immediately.

        Parameters
        ----------
        max_results:
            Upper bound on rooms; ``0`` or ``None`` means as many as TikTok
            serves (about 50 per keyword).
        country:
            Two-letter country code whose LIVE rooms you get. Defaults to
            ``"us"``; the API lists the accepted codes.
        include_stream_urls:
            The API returns each room's playback URLs by default (FLV and HLS
            by quality, plus an audio-only stream). Pass ``False`` to leave
            them out.
        webhook_url:
            Passed through to the API (``""`` opts out of your account
            default). The event carries a summary only.
        """
        return self._submit(_core.submit_tiktok_live_search(
            query=query,
            max_results=max_results,
            country=country,
            include_stream_urls=include_stream_urls,
            webhook_url=webhook_url,
        ))

    def search_tiktok_live(
        self,
        *,
        query: str,
        max_results: Optional[int] = None,
        country: Optional[str] = None,
        include_stream_urls: Optional[bool] = None,
        webhook_url: Optional[str] = None,
        limit: Optional[int] = None,
        include_usage: bool = False,
        timeout: Optional[float] = DEFAULT_JOB_TIMEOUT,
    ) -> models.TikTokLiveSearchResponse:
        """Search TikTok LIVE rooms and wait for every room, all pages merged.

        Pass *limit* to get only the first page of that size, then page further
        with :meth:`get_tiktok_live_search`. See :meth:`submit_tiktok_live_search`
        for the parameters.
        """
        job = self.submit_tiktok_live_search(
            query=query,
            max_results=max_results,
            country=country,
            include_stream_urls=include_stream_urls,
            webhook_url=webhook_url,
        )
        return job.result(timeout=timeout, include_usage=include_usage, limit=limit)

    def get_tiktok_live_search(
        self,
        task_id: str,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        include_usage: bool = False,
    ) -> models.TikTokLiveSearchResponse:
        """Fetch a TikTok LIVE search task once and retrieve a page of rooms.

        Set *include_usage* to receive a ``usage`` block (only populated once the
        task is ``completed``). Polling itself is free.
        """
        return self._call(_core.get_tiktok_live_search(
            task_id, cursor=cursor, limit=limit, include_usage=include_usage,
        ))

    def get_tiktok_live_room(
        self,
        *,
        room_id: Optional[str] = None,
        username: Optional[str] = None,
        url: Optional[str] = None,
        include_comments: Optional[bool] = None,
        comments_limit: Optional[int] = None,
        include_stream_urls: Optional[bool] = None,
        include_usage: bool = False,
    ) -> models.TikTokLiveRoomResponse:
        """Get one TikTok LIVE room, synchronously. Pass exactly one of the first three.

        Parameters
        ----------
        room_id:
            A LIVE room ID, e.g. the ``id`` of a :meth:`search_tiktok_live` room.
        username:
            The streamer, with or without ``@``: their current LIVE, or their
            last one when they are offline (``room.status == "ended"``).
        url:
            ``https://www.tiktok.com/@username/live``, the profile URL, or a
            room's ``share_url``.
        include_comments:
            Also return the latest comments (up to 50, newest first), the
            pinned comment, the intro and the top viewers, at no extra cost
            (1 ``residential_request`` with or without them). An ended room
            has none.
        comments_limit:
            At most this many comments (1-50, default 50).
        include_stream_urls:
            The room's playback URLs are returned by default; ``False`` leaves
            them out.

        The room has no likes, comment count or share count: TikTok gives those
        to LIVE search only. A room or account that does not exist raises
        :class:`~vidnavigator.exceptions.NotFoundError` and is not billed. The
        call waits up to two minutes, whatever the client's ``timeout``.
        """
        return self._call(_core.get_tiktok_live_room(
            room_id=room_id,
            username=username,
            url=url,
            include_comments=include_comments,
            comments_limit=comments_limit,
            include_stream_urls=include_stream_urls,
            include_usage=include_usage,
        ))

    # TikTok LIVE transcription ----------------------------------------------------
    def start_tiktok_live_transcription(
        self,
        room_id: Optional[str] = None,
        username: Optional[str] = None,
        url: Optional[str] = None,
        *,
        language: Optional[str] = None,
        max_duration_minutes: Optional[int] = None,
        include_partials: Optional[bool] = None,
        include_speakers: Optional[bool] = None,
        webhook_url: Optional[str] = None,
    ) -> models.LiveTranscriptionStartResponse:
        """Start transcribing a TikTok LIVE room in real time. Pass exactly one of the first three.

        The call answers at once with the session (``.data.session``, its ``id``
        and ``status`` ``"starting"``). The room is then transcribed until the
        LIVE ends, you stop the session, or *max_duration_minutes* is reached.
        Read the transcript with :meth:`stream_tiktok_live_transcription_events`
        (each sentence as it is said), :meth:`get_tiktok_live_transcription`
        (polling) or a *webhook_url*.

        Parameters
        ----------
        room_id:
            A LIVE room ID, e.g. the ``id`` of a :meth:`search_tiktok_live` room.
        username:
            The streamer, with or without ``@``: their current LIVE.
        url:
            ``https://www.tiktok.com/@username/live``, the profile URL, or a
            room's ``share_url``.
        language:
            The language spoken, as a two-letter code (``"en"``, ``"fr"``...),
            when you know it. Leave it out for a LIVE in several languages or
            in an unknown one: the language is then detected sentence by
            sentence.
        max_duration_minutes:
            The session stops by itself once this many minutes were transcribed
            (the API's default applies when omitted).
        include_partials:
            Also deliver the sentence being said, as ``partial`` events on the
            event stream and as ``.data.partial`` on the session.
        include_speakers:
            Add a ``speaker`` label (``A``, ``B``...) to each final sentence.
            It tells voices apart, it does not identify people.
        webhook_url:
            Where the API posts the final sentences as they come, and the end
            of the session. Your account-level default webhook is not used for
            LIVE transcription.

        Starting a session on a room your organization already transcribes
        returns the running session instead of a second one. The room must be
        on air: a LIVE that is not raises
        :class:`~vidnavigator.LiveEndedError`, a room or account that does not
        exist :class:`~vidnavigator.NotFoundError`. Past the number of rooms
        your plan transcribes at once,
        :class:`~vidnavigator.TooManyActiveSessionsError`.
        :class:`~vidnavigator.SystemOverloadError` means the service cannot
        take one more room right now: nothing was started, retry after
        ``retry_after_seconds``. The call waits up to two minutes, whatever the
        client's ``timeout``.
        """
        return self._call(_core.start_tiktok_live_transcription(
            room_id=room_id,
            username=username,
            url=url,
            language=language,
            max_duration_minutes=max_duration_minutes,
            include_partials=include_partials,
            include_speakers=include_speakers,
            webhook_url=webhook_url,
        ))

    def list_tiktok_live_transcriptions(self, status: str = "active") -> models.LiveTranscriptionListResponse:
        """List your organization's TikTok LIVE transcription sessions, newest first.

        *status* is ``"active"`` (the sessions in progress) or ``"all"`` (the
        ended and failed ones too, for as long as they are kept).
        """
        return self._call(_core.list_tiktok_live_transcriptions(status))

    def get_tiktok_live_transcription(
        self,
        session_id: str,
        after_seq: int = 0,
        limit: Optional[int] = None,
    ) -> models.LiveTranscriptionResponse:
        """Get a LIVE transcription session and a page of its final sentences, in order.

        ``.data.segments`` holds the sentences whose ``seq`` is greater than
        *after_seq*, at most *limit* of them. Pass
        ``.data.pagination.next_after_seq`` as *after_seq* of the next call to
        receive only what was said since; ``.data.pagination.has_more`` is True
        when more sentences already exist. This is how to follow a session by
        polling, and how to catch up after an interruption of the event stream
        (:meth:`iter_tiktok_live_transcription_segments` does the loop). An
        unknown session raises :class:`~vidnavigator.NotFoundError`.
        """
        return self._call(_core.get_tiktok_live_transcription(session_id, after_seq=after_seq, limit=limit))

    def stop_tiktok_live_transcription(self, session_id: str) -> models.LiveTranscriptionStopResponse:
        """Stop a LIVE transcription session.

        The session ends within a few seconds (``status == "ended"``,
        ``end_reason == "stopped"``); until then ``.data.session.stop_requested``
        is True. What was transcribed stays readable. Stopping a session that
        is already over changes nothing and returns its final state.
        """
        return self._call(_core.stop_tiktok_live_transcription(session_id))

    def stream_tiktok_live_transcription_events(
        self,
        session_id: Optional[str] = None,
        *,
        after: Optional[int] = None,
        reconnect: bool = True,
    ) -> Iterator[models.LiveTranscriptionEvent]:
        """Follow LIVE transcriptions as they happen: a generator over the API's event stream.

        One connection carries the events of every TikTok session of your
        organization (YouTube sessions have their own stream,
        :meth:`stream_youtube_live_transcription_events`). Pass *session_id* to
        keep the events of one session: the generator then ends by itself
        after that session's ``ended`` event. Each item is a
        :class:`~vidnavigator.models.LiveTranscriptionEvent` (``event``,
        ``id``, ``session_id``, ``platform``, ``data``):

        - ``"started"``: the session starts listening.
        - ``"final"``: a sentence is complete and will not change. It is in
          ``event.segment``.
        - ``"partial"``: the sentence being said changed (sessions started
          with ``include_partials``). It is in ``event.partial``, and the
          event has no ``id``.
        - ``"ended"``: the session is over. ``event.data`` holds ``status``,
          ``end_reason``, ``error``, ``duration_seconds``, ``segments_count``
          and ``ended_at``.

        Parameters
        ----------
        session_id:
            Keep the events of this session only.
        after:
            Resume after this event id. ``0`` replays every event still kept,
            so with *session_id* the session is read from its first event.
            Without it the stream starts with the events to come; for a
            *session_id* that is already over, it starts with that session's
            ``ended`` event, so the generator ends at once.
        reconnect:
            When the connection is cut, or closed by the API (it is from time
            to time), connect again and resume after the last event received,
            so that no final sentence is lost. The wait before each new try
            grows up to 30 seconds. With ``False``, the generator ends when
            the API closes the connection and raises when it breaks.

        The first connection raises the usual exceptions
        (:class:`~vidnavigator.AuthenticationError`,
        :class:`~vidnavigator.AccessDeniedError`,
        :class:`~vidnavigator.NotFoundError` for an unknown session,
        :class:`~vidnavigator.RateLimitExceededError`...). On a reconnection
        such an answer is raised too; only a broken connection or a 5xx answer
        is tried again. Closing the generator (``events.close()``, or
        ``contextlib.closing``) closes the connection. It does not stop the
        session (Ctrl+C neither): stop it with
        :meth:`stop_tiktok_live_transcription`, or it stops by itself, with
        ``end_reason`` ``"no_reader"``, once nobody follows it for a while.
        """
        yield from self._stream_live_events(_core.TIKTOK_LIVE_EVENTS_PATH, _core.live_transcription_event,
                                            session_id, after, reconnect)

    def iter_tiktok_live_transcription_segments(
        self,
        session_id: str,
        *,
        after_seq: int = 0,
        poll_interval: float = _core.LIVE_SEGMENTS_POLL_INTERVAL,
    ) -> Iterator[models.LiveTranscriptSegment]:
        """Iterate over the final sentences of a session by polling, until the session is over.

        A generator of :class:`~vidnavigator.models.LiveTranscriptSegment`, in
        order, starting after *after_seq*: the sentences already said, then
        the new ones as they come, read with
        :meth:`get_tiktok_live_transcription` every *poll_interval* seconds.
        It ends once the session has ended or failed and its last sentence was
        returned. Simpler than the event stream, a little less immediate.
        """
        yield from self._iter_live_items(self.get_tiktok_live_transcription, "segments", session_id,
                                         after_seq, poll_interval)

    # YouTube LIVE transcription ---------------------------------------------------
    def start_youtube_live_transcription(
        self,
        *,
        video_id: Optional[str] = None,
        url: Optional[str] = None,
        channel: Optional[str] = None,
        language: Optional[str] = None,
        max_duration_minutes: Optional[int] = None,
        include_partials: Optional[bool] = None,
        include_speakers: Optional[bool] = None,
        webhook_url: Optional[str] = None,
    ) -> models.LiveTranscriptionStartResponse:
        """Start transcribing a YouTube live in real time. Pass exactly one of the first three.

        The same session as :meth:`start_tiktok_live_transcription`, with
        ``platform == "youtube"``: its ``room`` is the live video (``id`` the
        video ID, ``url`` its watch URL, ``author.unique_id`` the channel ID,
        ``author.nickname`` the channel's name). Read the transcript with
        :meth:`stream_youtube_live_transcription_events`,
        :meth:`get_youtube_live_transcription` or a *webhook_url*. YouTube
        sends a live's sound in pieces of a few seconds: a final sentence
        typically comes five to ten seconds after it was said.

        Parameters
        ----------
        video_id:
            The ID of a YouTube video that is live now, e.g. the ``id`` of a
            :meth:`list_youtube_live` result.
        url:
            The live's URL (``https://www.youtube.com/watch?v=<id>``,
            ``https://youtu.be/<id>``, ``https://www.youtube.com/live/<id>``),
            or a channel URL (``https://www.youtube.com/@handle``, its
            ``/live`` page, ``https://www.youtube.com/channel/UC...``): its
            live now.
        channel:
            A channel, by ``@handle``, channel URL or channel ID (``UC...``):
            the live it broadcasts now.
        language, max_duration_minutes, include_partials, include_speakers, webhook_url:
            As in :meth:`start_tiktok_live_transcription`.

        Starting a session on a live your organization already transcribes
        returns the running session. A video that is not live now (ended, not
        started yet, or not a live) raises
        :class:`~vidnavigator.LiveEndedError`; a video that does not exist or
        is private, or a channel that does not exist or is not live now,
        :class:`~vidnavigator.NotFoundError` (``live_not_found``). When
        YouTube does not serve the live or its sound (a live for members only
        or restricted by age, for example),
        :class:`~vidnavigator.ServerError` (502, ``live_unavailable``).
        :class:`~vidnavigator.TooManyActiveSessionsError` (the limit counts
        TikTok and YouTube together) and
        :class:`~vidnavigator.SystemOverloadError` as for TikTok. The call
        waits up to two minutes, whatever the client's ``timeout``.
        """
        return self._call(_core.start_youtube_live_transcription(
            video_id=video_id,
            url=url,
            channel=channel,
            language=language,
            max_duration_minutes=max_duration_minutes,
            include_partials=include_partials,
            include_speakers=include_speakers,
            webhook_url=webhook_url,
        ))

    def list_youtube_live_transcriptions(self, status: str = "active") -> models.LiveTranscriptionListResponse:
        """List your organization's YouTube LIVE transcription sessions, newest first.

        *status* is ``"active"`` (the sessions in progress) or ``"all"`` (the
        ended and failed ones too, for as long as they are kept).
        """
        return self._call(_core.list_youtube_live_transcriptions(status))

    def get_youtube_live_transcription(
        self,
        session_id: str,
        after_seq: int = 0,
        limit: Optional[int] = None,
    ) -> models.LiveTranscriptionResponse:
        """Get a YouTube LIVE transcription session and a page of its final sentences, in order.

        As :meth:`get_tiktok_live_transcription`. A TikTok session, or an
        unknown one, raises :class:`~vidnavigator.NotFoundError`.
        """
        return self._call(_core.get_youtube_live_transcription(session_id, after_seq=after_seq, limit=limit))

    def stop_youtube_live_transcription(self, session_id: str) -> models.LiveTranscriptionStopResponse:
        """Stop a YouTube LIVE transcription session; it ends within a few seconds.

        As :meth:`stop_tiktok_live_transcription`.
        """
        return self._call(_core.stop_youtube_live_transcription(session_id))

    def stream_youtube_live_transcription_events(
        self,
        session_id: Optional[str] = None,
        *,
        after: Optional[int] = None,
        reconnect: bool = True,
    ) -> Iterator[models.LiveTranscriptionEvent]:
        """Follow YouTube LIVE transcriptions as they happen: a generator over the API's event stream.

        One connection carries the events of every YouTube session of your
        organization; *session_id* keeps one session's. Same events,
        parameters, reconnection and exceptions as
        :meth:`stream_tiktok_live_transcription_events`. The event ids are
        shared with the TikTok stream, so the ids of one stream can skip
        numbers: resuming after the last one received is all it takes.
        """
        yield from self._stream_live_events(_core.YOUTUBE_LIVE_EVENTS_PATH, _core.live_transcription_event,
                                            session_id, after, reconnect)

    def iter_youtube_live_transcription_segments(
        self,
        session_id: str,
        *,
        after_seq: int = 0,
        poll_interval: float = _core.LIVE_SEGMENTS_POLL_INTERVAL,
    ) -> Iterator[models.LiveTranscriptSegment]:
        """Iterate over the final sentences of a YouTube session by polling, until the session is over.

        As :meth:`iter_tiktok_live_transcription_segments`, read with
        :meth:`get_youtube_live_transcription`.
        """
        yield from self._iter_live_items(self.get_youtube_live_transcription, "segments", session_id,
                                         after_seq, poll_interval)

    # TikTok LIVE watch ------------------------------------------------------------
    def start_tiktok_live_watch(
        self,
        room_id: Optional[str] = None,
        username: Optional[str] = None,
        url: Optional[str] = None,
        *,
        max_duration_minutes: Optional[int] = None,
        webhook_url: Optional[str] = None,
    ) -> models.LiveWatchStartResponse:
        """Start watching a TikTok LIVE room in real time. Pass exactly one of the first three.

        The API writes what the LIVE shows, scene by scene, while it is on air:
        a description of the picture and the text readable on screen. What is
        said is not in the scenes; for the words, use
        :meth:`start_tiktok_live_transcription` (a LIVE can be watched and
        transcribed at the same time, in two sessions).

        The call answers at once with the session (``.data.session``, its ``id``
        and ``status`` ``"starting"``). The room is then watched until the LIVE
        ends, you stop the session, or *max_duration_minutes* is reached. Read
        the scenes with :meth:`stream_tiktok_live_watch_events` (each scene as
        it is written), :meth:`get_tiktok_live_watch` (polling) or a
        *webhook_url*. A scene typically comes five to fifteen seconds after it
        was on air.

        Parameters
        ----------
        room_id:
            A LIVE room ID, e.g. the ``id`` of a :meth:`search_tiktok_live` room.
        username:
            The streamer, with or without ``@``: their current LIVE.
        url:
            ``https://www.tiktok.com/@username/live``, the profile URL, or a
            room's ``share_url``.
        max_duration_minutes:
            The session stops by itself once this many minutes were watched
            (the API's default applies when omitted).
        webhook_url:
            Where the API posts the scenes as they come, and the end of the
            session. Your account-level default webhook is not used for LIVE
            watching.

        Starting a session on a room your organization already watches returns
        the running session instead of a second one. The room must be on air: a
        LIVE that is not raises :class:`~vidnavigator.LiveEndedError`, a room or
        account that does not exist :class:`~vidnavigator.NotFoundError`. Past
        the number of LIVEs your plan watches at once (TikTok and YouTube
        together, counted apart from the LIVEs it transcribes),
        :class:`~vidnavigator.TooManyActiveSessionsError`.
        :class:`~vidnavigator.SystemOverloadError` means the service cannot
        take one more room right now: nothing was started, retry after
        ``retry_after_seconds``. The call waits up to two minutes, whatever the
        client's ``timeout``.
        """
        return self._call(_core.start_tiktok_live_watch(
            room_id=room_id,
            username=username,
            url=url,
            max_duration_minutes=max_duration_minutes,
            webhook_url=webhook_url,
        ))

    def list_tiktok_live_watches(self, status: str = "active") -> models.LiveWatchListResponse:
        """List your organization's TikTok LIVE watch sessions, newest first.

        *status* is ``"active"`` (the sessions in progress) or ``"all"`` (the
        ended and failed ones too, for as long as they are kept).
        """
        return self._call(_core.list_tiktok_live_watches(status))

    def get_tiktok_live_watch(
        self,
        session_id: str,
        after_seq: int = 0,
        limit: Optional[int] = None,
    ) -> models.LiveWatchResponse:
        """Get a LIVE watch session and a page of its scenes, in order.

        ``.data.scenes`` holds the scenes whose ``seq`` is greater than
        *after_seq*, at most *limit* of them. Pass
        ``.data.pagination.next_after_seq`` as *after_seq* of the next call to
        receive only what came since; ``.data.pagination.has_more`` is True
        when more scenes already exist. This is how to follow a session by
        polling, and how to catch up after an interruption of the event stream
        (:meth:`iter_tiktok_live_watch_scenes` does the loop). An unknown
        session raises :class:`~vidnavigator.NotFoundError`.
        """
        return self._call(_core.get_tiktok_live_watch(session_id, after_seq=after_seq, limit=limit))

    def stop_tiktok_live_watch(self, session_id: str) -> models.LiveWatchStopResponse:
        """Stop a LIVE watch session.

        ``.data.session.stop_requested`` is True until the session has ended
        (``status == "ended"``, ``end_reason == "stopped"``): the scene being
        written is finished first. The scenes stay readable. Stopping a session
        that is already over changes nothing and returns its final state.
        """
        return self._call(_core.stop_tiktok_live_watch(session_id))

    def stream_tiktok_live_watch_events(
        self,
        session_id: Optional[str] = None,
        *,
        after: Optional[int] = None,
        reconnect: bool = True,
    ) -> Iterator[models.LiveWatchEvent]:
        """Follow the LIVEs being watched as they happen: a generator over the API's event stream.

        One connection carries the events of every TikTok watch session of your
        organization (YouTube sessions have their own stream,
        :meth:`stream_youtube_live_watch_events`). Pass *session_id* to keep the
        events of one session: the generator then ends by itself after that
        session's ``ended`` event. Each item is a
        :class:`~vidnavigator.models.LiveWatchEvent` (``event``, ``id``,
        ``session_id``, ``platform``, ``data``):

        - ``"started"``: the session starts watching.
        - ``"scene"``: a new scene. It is in ``event.scene`` and will not
          change.
        - ``"ended"``: the session is over. ``event.data`` holds ``status``,
          ``end_reason``, ``error``, ``duration_seconds``, ``billed_seconds``,
          ``scenes_count`` and ``ended_at``.

        *after*, *reconnect*, the exceptions and closing the generator work as
        for :meth:`stream_tiktok_live_transcription_events`: ``after=0`` with a
        *session_id* reads the session from its first event, and a connection
        that is cut is opened again after the last event received, so that no
        scene is lost. Closing the generator does not stop the session (Ctrl+C
        neither): stop it with :meth:`stop_tiktok_live_watch`, or it stops by
        itself, with ``end_reason`` ``"no_reader"``, once nobody follows it for
        a while.
        """
        yield from self._stream_live_events(_core.TIKTOK_LIVE_WATCH_EVENTS_PATH, _core.live_watch_event,
                                            session_id, after, reconnect)

    def iter_tiktok_live_watch_scenes(
        self,
        session_id: str,
        *,
        after_seq: int = 0,
        poll_interval: float = _core.LIVE_SCENES_POLL_INTERVAL,
    ) -> Iterator[models.LiveScene]:
        """Iterate over the scenes of a session by polling, until the session is over.

        A generator of :class:`~vidnavigator.models.LiveScene`, in order,
        starting after *after_seq*: the scenes already written, then the new
        ones as they come, read with :meth:`get_tiktok_live_watch` every
        *poll_interval* seconds. It ends once the session has ended or failed
        and its last scene was returned. Simpler than the event stream, a
        little less immediate.
        """
        yield from self._iter_live_items(self.get_tiktok_live_watch, "scenes", session_id,
                                         after_seq, poll_interval)

    # YouTube LIVE watch -----------------------------------------------------------
    def start_youtube_live_watch(
        self,
        *,
        video_id: Optional[str] = None,
        url: Optional[str] = None,
        channel: Optional[str] = None,
        max_duration_minutes: Optional[int] = None,
        webhook_url: Optional[str] = None,
    ) -> models.LiveWatchStartResponse:
        """Start watching a YouTube live in real time. Pass exactly one of the first three.

        The same session as :meth:`start_tiktok_live_watch`, with
        ``platform == "youtube"``: its ``room`` is the live video (``id`` the
        video ID, ``url`` its watch URL, ``author.unique_id`` the channel ID,
        ``author.nickname`` the channel's name). Read the scenes with
        :meth:`stream_youtube_live_watch_events`,
        :meth:`get_youtube_live_watch` or a *webhook_url*. YouTube sends a live
        in pieces of a few seconds: a scene typically comes ten to twenty
        seconds after it was on air.

        Parameters
        ----------
        video_id:
            The ID of a YouTube video that is live now, e.g. the ``id`` of a
            :meth:`list_youtube_live` result.
        url:
            The live's URL (``https://www.youtube.com/watch?v=<id>``,
            ``https://youtu.be/<id>``, ``https://www.youtube.com/live/<id>``),
            or a channel URL (``https://www.youtube.com/@handle``, its
            ``/live`` page, ``https://www.youtube.com/channel/UC...``): its
            live now.
        channel:
            A channel, by ``@handle``, channel URL or channel ID (``UC...``):
            the live it broadcasts now.
        max_duration_minutes, webhook_url:
            As in :meth:`start_tiktok_live_watch`.

        Starting a session on a live your organization already watches returns
        the running session. A video that is not live now (ended, not started
        yet, or not a live) raises :class:`~vidnavigator.LiveEndedError`; a
        video that does not exist or is private, or a channel that does not
        exist or is not live now, :class:`~vidnavigator.NotFoundError`
        (``live_not_found``). When YouTube does not serve the live or its
        picture (a live for members only or restricted by age, for example),
        :class:`~vidnavigator.ServerError` (502, ``live_unavailable``).
        :class:`~vidnavigator.TooManyActiveSessionsError` and
        :class:`~vidnavigator.SystemOverloadError` as for TikTok. The call
        waits up to two minutes, whatever the client's ``timeout``.
        """
        return self._call(_core.start_youtube_live_watch(
            video_id=video_id,
            url=url,
            channel=channel,
            max_duration_minutes=max_duration_minutes,
            webhook_url=webhook_url,
        ))

    def list_youtube_live_watches(self, status: str = "active") -> models.LiveWatchListResponse:
        """List your organization's YouTube LIVE watch sessions, newest first.

        *status* is ``"active"`` (the sessions in progress) or ``"all"`` (the
        ended and failed ones too, for as long as they are kept).
        """
        return self._call(_core.list_youtube_live_watches(status))

    def get_youtube_live_watch(
        self,
        session_id: str,
        after_seq: int = 0,
        limit: Optional[int] = None,
    ) -> models.LiveWatchResponse:
        """Get a YouTube LIVE watch session and a page of its scenes, in order.

        As :meth:`get_tiktok_live_watch`. A TikTok session, or an unknown one,
        raises :class:`~vidnavigator.NotFoundError`.
        """
        return self._call(_core.get_youtube_live_watch(session_id, after_seq=after_seq, limit=limit))

    def stop_youtube_live_watch(self, session_id: str) -> models.LiveWatchStopResponse:
        """Stop a YouTube LIVE watch session. As :meth:`stop_tiktok_live_watch`."""
        return self._call(_core.stop_youtube_live_watch(session_id))

    def stream_youtube_live_watch_events(
        self,
        session_id: Optional[str] = None,
        *,
        after: Optional[int] = None,
        reconnect: bool = True,
    ) -> Iterator[models.LiveWatchEvent]:
        """Follow the YouTube lives being watched as they happen: a generator over the API's event stream.

        One connection carries the events of every YouTube watch session of
        your organization; *session_id* keeps one session's. Same events,
        parameters, reconnection and exceptions as
        :meth:`stream_tiktok_live_watch_events`. The event ids are shared with
        the TikTok stream, so the ids of one stream can skip numbers: resuming
        after the last one received is all it takes.
        """
        yield from self._stream_live_events(_core.YOUTUBE_LIVE_WATCH_EVENTS_PATH, _core.live_watch_event,
                                            session_id, after, reconnect)

    def iter_youtube_live_watch_scenes(
        self,
        session_id: str,
        *,
        after_seq: int = 0,
        poll_interval: float = _core.LIVE_SCENES_POLL_INTERVAL,
    ) -> Iterator[models.LiveScene]:
        """Iterate over the scenes of a YouTube session by polling, until the session is over.

        As :meth:`iter_tiktok_live_watch_scenes`, read with
        :meth:`get_youtube_live_watch`.
        """
        yield from self._iter_live_items(self.get_youtube_live_watch, "scenes", session_id,
                                         after_seq, poll_interval)

    # LIVE transcription and LIVE watch, what both platforms share ------------------
    def _stream_live_events(
        self,
        path: str,
        parse_event: Callable[[_core.ServerSentEvent], Any],
        session_id: Optional[str],
        after: Optional[int],
        reconnect: bool,
    ) -> Iterator[Any]:
        """The event stream of *path* (a platform's), connected again whenever it is cut.

        *parse_event* gives its events their type: a transcription's or a watch's.
        """
        stream = _core.LiveEventStream(session_id, after=after, reconnect=reconnect, parse_event=parse_event)
        connect_timeout = self.timeout[0] if isinstance(self.timeout, tuple) else self.timeout
        while True:
            params, headers = stream.request()
            response = None
            try:
                response = self.session.request(
                    "GET",
                    f"{self.base_url}{path}",
                    params=params,
                    headers=headers,
                    timeout=(connect_timeout, _core.LIVE_EVENTS_READ_TIMEOUT),
                    stream=True,
                )
                if not response.ok:
                    _core.decode_response(response, ok=False, reason_attr="reason")
                stream.opened(response.status_code, response.headers.get("Content-Type"))
                for chunk in _stream_chunks(response):
                    for event in stream.feed(chunk):
                        yield event
                    if stream.finished:
                        return
            except requests.RequestException as exc:
                error = VidNavigatorError(f"Request failed: {exc}")
                if not stream.retries(error):
                    raise error from exc
            except VidNavigatorError as exc:
                if not stream.retries(exc):
                    raise
            finally:
                if response is not None:
                    response.close()
            if not reconnect:
                return
            time.sleep(stream.next_delay())

    def _iter_live_items(
        self,
        get_page: Callable[..., Any],
        kind: str,
        session_id: str,
        after_seq: int,
        poll_interval: float,
    ) -> Iterator[Any]:
        """Every item after *after_seq*, read with *get_page* (a platform's), until the session is over.

        *kind* is the list to read in a page: ``"segments"`` (final sentences) or ``"scenes"``.
        """
        while True:
            page = get_page(session_id, after_seq=after_seq, limit=_core.LIVE_ITEMS_PAGE)
            items = getattr(page.data, kind)
            for item in items:
                yield item
            after_seq, has_more, finished = _core.next_live_page(page, items, after_seq)
            if finished:
                return
            if not has_more:
                time.sleep(poll_interval)

    # Search -----------------------------------------------------------------------
    @overload
    def search_youtube(
        self,
        query: Optional[str] = None,
        *,
        analyze: Literal[False] = False,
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
    ) -> models.YouTubeSearchListResponse: ...

    @overload
    def search_youtube(
        self,
        query: Optional[str] = None,
        *,
        analyze: Literal[True],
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
    ) -> models.YouTubeSearchAnalyzedResponse: ...

    @overload
    def search_youtube(
        self,
        query: Optional[str] = None,
        *,
        analyze: bool,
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
    ) -> Union[models.YouTubeSearchListResponse, models.YouTubeSearchAnalyzedResponse]: ...

    def search_youtube(
        self,
        query: Optional[str] = None,
        *,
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
    ) -> Union[models.YouTubeSearchListResponse, models.YouTubeSearchAnalyzedResponse]:
        """Search YouTube: its own results by default, each video analysed against the query with ``analyze=True``.

        Without ``analyze`` (or with ``analyze=False``), this is
        :meth:`list_youtube_search`: YouTube's own results, without AI, one
        page per call, as a :class:`~vidnavigator.models.YouTubeSearchListResponse`.

        With ``analyze=True``, the same search, with the same parameters and
        the same pages, then each video found is read and analysed against the
        query, as a :class:`~vidnavigator.models.YouTubeSearchAnalyzedResponse`:
        each result is a :class:`~vidnavigator.models.YouTubeAnalyzedVideo`
        (the listed video, with its likes, the exact day it was published, a
        summary, the people, places and subjects it mentions, its best moment
        for the query and a relevance score), the best matches first. It takes
        longer and costs more than the search alone.

        Either way, only the parameters you pass are sent (``analyze`` always
        is), and ``data.next_cursor`` gives the next results: pass it back as
        *cursor*, with the same ``analyze``.

        Parameters
        ----------
        query:
            What to search for. Required, except with *cursor*.
        analyze:
            ``False`` (default): YouTube's own results. ``True``: the same
            results, each video analysed against the query and ranked.
        max_results:
            From 1 to 100 (the API's default: 20). With ``analyze=True``, also
            capped by your plan's limit: each video analysed is billed.
        focus:
            ``"relevance"`` (the API's default: YouTube's order; with
            ``analyze=True``, the best matches first) or ``"popularity"``
            (most viewed first; with ``analyze=True``, among the videos that
            answer the query, and ``explanation`` is empty).
        include_usage:
            When True, the response includes a per-call ``usage`` block.
        upload_date, include_shorts, type, length, features, country, cursor:
            The filters of :meth:`list_youtube_search`, with or without
            ``analyze``.
        purpose:
            With ``analyze=True`` only: the angle of the analysis,
            ``"standard"`` (the API's default), ``"support"``, ``"oppose"``,
            ``"illustrate"``, ``"example"`` or ``"explain"``. Without
            ``analyze`` it raises ``ValueError`` before anything is sent.

        With ``analyze=True``, if credits run out mid-analysis, the API
        answers 402 with the videos found, analysed or not yet: they are
        returned with ``status == "partial"`` and ``error_code ==
        "insufficient_credits_video_search"`` instead of raising. A search
        that cannot start raises ``PaymentRequiredError``.
        Raises ``ValueError`` when neither *query* nor *cursor* is given.
        """
        req = _core.youtube_search(
            query=query,
            analyze=analyze,
            max_results=max_results,
            focus=focus,
            include_usage=include_usage,
            upload_date=upload_date,
            include_shorts=include_shorts,
            type=type,
            length=length,
            features=features,
            country=country,
            cursor=cursor,
            purpose=purpose,
        )
        try:
            return self._call(req)
        except PaymentRequiredError as exc:
            # Only the search with analysis returns the videos found before credits ran out.
            partial = _core.partial_youtube_search(exc) if analyze else None
            if partial is None:
                raise
            return partial

    def list_youtube_search(
        self,
        query: Optional[str] = None,
        *,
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
    ) -> models.YouTubeSearchListResponse:
        """List YouTube's own search results, without AI, one page per call.

        The same call as :meth:`search_youtube` without ``analyze``. Each
        result is a :class:`~vidnavigator.models.YouTubeListedVideo`, as
        YouTube lists it: title, length, views, age (``published_text``, and
        ``published_at`` estimated from it), channel, and Shorts and live
        broadcasts flagged. Only the parameters you pass are sent; the API
        applies its defaults to the others.

        Parameters
        ----------
        query:
            What to search for. Required, except with *cursor*.
        max_results:
            From 1 to 100 (the API's default: 20).
        upload_date:
            ``"hour"``, ``"today"``, ``"week"``, ``"month"`` or ``"year"``:
            only videos uploaded in the last hour, today, this week...
        focus:
            ``"relevance"`` (the API's default, YouTube's order) or
            ``"popularity"`` (most viewed first).
        include_shorts:
            ``False`` leaves Shorts out of the results.
        type:
            ``"all"`` (the API's default: videos and Shorts mixed, as YouTube
            shows them), ``"videos"`` (no Shorts) or ``"shorts"`` (Shorts
            only). ``"shorts"`` with ``include_shorts=False`` is refused.
        length:
            ``"short"`` (under 3 minutes), ``"medium"`` (3 to 20 minutes) or
            ``"long"`` (over 20 minutes).
        features:
            Only videos with all of these: ``"hd"``, ``"4k"``, ``"subtitles"``
            (subtitles or closed captions), ``"creative_commons"``, ``"360"``,
            ``"vr180"``, ``"3d"``, ``"hdr"``, ``"location"``, ``"purchased"``.
        country:
            Two-letter country code, lowercase (``"ca"``, ``"fr"``, ...): the
            country the search is made from, as YouTube ranks its results for
            each country. The API's default: ``"us"``; the API lists the
            accepted codes.
        cursor:
            ``data.next_cursor`` of the previous call, for the next results.
            The query and the filters travel in it.
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        ``data.next_cursor`` is ``None`` when YouTube has no more results. A
        video can occasionally appear again on a later page.
        Raises ``ValueError`` when neither *query* nor *cursor* is given.
        """
        return self._call(_core.list_youtube_search(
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
        ))

    def list_youtube_live(
        self,
        query: Optional[str] = None,
        *,
        max_results: Optional[int] = None,
        focus: Optional[str] = None,
        features: Optional[List[str]] = None,
        country: Optional[str] = None,
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.YouTubeSearchListResponse:
        """List the YouTube broadcasts live now for a keyword, without AI, one page per call.

        Each result is a :class:`~vidnavigator.models.YouTubeListedVideo` with
        ``is_live`` set and ``live_viewers``, the people watching now; a live
        broadcast has no ``duration`` and no ``published_text``. The response
        is the same as :meth:`list_youtube_search`'s. Only the parameters you
        pass are sent; the API applies its defaults to the others.

        Parameters
        ----------
        query:
            What to search for. Required, except with *cursor*.
        max_results:
            From 1 to 100 (the API's default: 20).
        focus:
            ``"relevance"`` (the API's default, YouTube's order) or
            ``"popularity"`` (most viewed first).
        features:
            Only broadcasts with all of these, as in :meth:`list_youtube_search`.
        country:
            Two-letter country code, lowercase: the country the search is made
            from, as in :meth:`list_youtube_search`. The API's default: ``"us"``.
        cursor:
            ``data.next_cursor`` of the previous call, for the next broadcasts.
            The query and the filters travel in it. A cursor of
            :meth:`list_youtube_search` is refused (``invalid_cursor``).
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        ``data.next_cursor`` is ``None`` when YouTube has no more broadcasts.
        Raises ``ValueError`` when neither *query* nor *cursor* is given.
        """
        return self._call(_core.list_youtube_live(
            query=query,
            max_results=max_results,
            focus=focus,
            features=features,
            country=country,
            cursor=cursor,
            include_usage=include_usage,
        ))

    def list_youtube_channel_videos(
        self,
        channel: Optional[str] = None,
        *,
        sort: Optional[str] = None,
        max_results: Optional[int] = None,
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.YouTubeChannelVideosResponse:
        """List the videos of a YouTube channel (its Videos tab), without AI, one page per call.

        ``data.channel`` is the channel (:class:`~vidnavigator.models.YouTubeChannel`),
        ``data.videos`` its videos (:class:`~vidnavigator.models.YouTubeListedVideo`).
        The channel's Shorts and the recordings of its Live tab are not listed.
        Only the parameters you pass are sent.

        Parameters
        ----------
        channel:
            The channel's URL (``https://www.youtube.com/@FRANCE24``,
            ``/channel/UC...``, ``/c/...``, ``/user/...``), its handle
            (``@FRANCE24``) or its channel ID (``UC...``). Required, except
            with *cursor*.
        sort:
            ``"latest"`` (the API's default, newest first), ``"popular"``
            (most viewed first) or ``"oldest"``.
        max_results:
            From 1 to 300 (the API's default: 30).
        cursor:
            ``data.next_cursor`` of the previous call, for the next videos.
            The channel and the sort travel in it.
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        ``data.next_cursor`` is ``None`` at the end of the list. A channel that
        does not exist raises ``NotFoundError`` (``error_code ==
        "channel_not_found"``); an address that is not a channel raises
        ``BadRequestError`` (``"invalid_channel"``).
        Raises ``ValueError`` when neither *channel* nor *cursor* is given.
        """
        return self._call(_core.list_youtube_channel_videos(
            channel=channel,
            sort=sort,
            max_results=max_results,
            cursor=cursor,
            include_usage=include_usage,
        ))

    def get_youtube_live_info(
        self,
        *,
        video_id: Optional[str] = None,
        url: Optional[str] = None,
        channel: Optional[str] = None,
        include_comments: Optional[bool] = None,
        comments_limit: Optional[int] = None,
        include_usage: bool = False,
    ) -> models.YouTubeLiveInfoResponse:
        """Get one YouTube live, right away (no job). Pass exactly one of the first three.

        ``data.live`` (:class:`~vidnavigator.models.YouTubeLive`) is the live
        as its watch page shows it: ``status`` (``"live"``, ``"upcoming"`` or
        ``"ended"``), ``is_live``, ``viewers`` (watching now), ``views`` (once
        it has ended), ``likes``, ``date_text`` (YouTube's own date line), the
        description, the channel with its subscribers, and ``chat_enabled``.

        Parameters
        ----------
        video_id:
            The ID of a YouTube live, e.g. the ``id`` of a
            :meth:`list_youtube_live` result.
        url:
            The live's URL (``https://www.youtube.com/watch?v=<id>``,
            ``https://youtu.be/<id>``, ``https://www.youtube.com/live/<id>``),
            or a channel URL (``https://www.youtube.com/@handle``, its
            ``/live`` page, ``https://www.youtube.com/channel/UC...``): its live.
        channel:
            A channel, by ``@handle``, channel URL or channel ID (``UC...``):
            the live it broadcasts now, or the one it has scheduled.
        include_comments:
            Also return ``data.comments``, the latest chat messages (newest
            first; YouTube keeps only about the last 70 available here), Super
            Chats and Super Stickers with their ``amount``, and
            ``data.pinned_comment``. A live that has ended, or whose chat is
            off, has no comments (``[]``).
        comments_limit:
            At most this many messages, 1-100 (the API's default: 100).
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        Billing: 1 ``residential_request`` per call, with or without the
        comments. A video that does not exist, is private or was never a live
        (a premiere included), and a channel with no live, raise
        :class:`~vidnavigator.NotFoundError` (``live_not_found``) and are not
        billed; :class:`~vidnavigator.ServerError` (502,
        ``youtube_unavailable``) means YouTube did not answer: retry later.
        Raises ``ValueError`` before anything is sent when not exactly one of
        *video_id*, *url* or *channel* is given.
        """
        return self._call(_core.get_youtube_live_info(
            video_id=video_id,
            url=url,
            channel=channel,
            include_comments=include_comments,
            comments_limit=comments_limit,
            include_usage=include_usage,
        ))

    def search_snapchat(
        self,
        *,
        query: str,
        country: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.SnapchatSearchResponse:
        """Search Snapchat by keyword, right away (no job, no AI).

        Returns Spotlight videos (``data.videos``, about 20), public profiles,
        places and related hashtags, as snapchat.com's search shows them to a
        visitor from *country*. One page per search: there is no next page.

        Parameters
        ----------
        query:
            Words to search.
        country:
            Country whose Snapchat results you get (ISO 3166-1 alpha-2,
            lowercase or uppercase). The API's default: ``FR``.
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        A place found here goes to :meth:`get_snapchat_place_snaps`, a profile
        to :meth:`get_snapchat_profile`, a hashtag to
        :meth:`get_snapchat_hashtag_videos`. ``ServerError`` (502,
        ``snapchat_unavailable``) means Snapchat did not answer: retry later.
        """
        return self._call(_core.search_snapchat(
            query=query, country=country, include_usage=include_usage,
        ))

    def get_snapchat_hashtag_videos(
        self,
        *,
        hashtag: str,
        include_usage: bool = False,
    ) -> models.SnapchatHashtagResponse:
        """Get the Spotlight videos of a Snapchat hashtag (about 30), right away, without AI.

        *hashtag* is one hashtag, with or without its ``#``. Snapchat makes a
        page for some hashtags only: for the others,
        :class:`~vidnavigator.NotFoundError` (``hashtag_not_found``) is raised;
        :meth:`search_snapchat` with the same word finds their videos.
        ``data.related_topics`` goes to :meth:`get_snapchat_topic_videos`.
        """
        return self._call(_core.get_snapchat_hashtag_videos(
            hashtag=hashtag, include_usage=include_usage,
        ))

    def get_snapchat_topic_videos(
        self,
        *,
        topic: str,
        include_usage: bool = False,
    ) -> models.SnapchatTopicResponse:
        """Get the Spotlight videos of a Snapchat topic (about 20 to 25) and its related topics, right away, without AI.

        *topic* is words (``"real madrid"``), the topic as written in its
        address (``"real-madrid"``) or its URL
        (``"https://www.snapchat.com/topic/real-madrid"``). An unknown topic
        raises :class:`~vidnavigator.NotFoundError` (``topic_not_found``).
        """
        return self._call(_core.get_snapchat_topic_videos(
            topic=topic, include_usage=include_usage,
        ))

    def get_snapchat_trending_videos(
        self,
        *,
        country: Optional[str] = None,
        max_results: Optional[int] = None,
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.SnapchatTrendingResponse:
        """Get Snapchat's Spotlight feed for a country: the videos Snapchat recommends there now, right away, without AI.

        Parameters
        ----------
        country:
            The country of the feed (ISO 3166-1 alpha-2). The API's default: ``US``.
        max_results:
            Number of videos, 1-100 (the API's default: 20).
        cursor:
            The ``data.next_cursor`` of the previous call, for the next videos.
            The country travels in it. ``next_cursor`` is ``None`` at the end
            of the feed, or after about 1,000 videos.
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        The feed gives no duration, keywords or blocked countries:
        :meth:`get_snapchat_video` gives them for one video.
        """
        return self._call(_core.get_snapchat_trending_videos(
            country=country, max_results=max_results, cursor=cursor, include_usage=include_usage,
        ))

    def get_snapchat_place_snaps(
        self,
        *,
        place: str,
        include_usage: bool = False,
    ) -> models.SnapchatPlaceResponse:
        """Get the latest public snaps posted at a place (a city, a district, a landmark), right away, without AI.

        *place* is the place's name (the first place Snapchat finds for it; the
        others are in ``data.other_places``), its page URL
        (``https://www.snapchat.com/place/london/<id>``) or its ID.
        :meth:`search_snapchat` finds places too. Snapchat gives the place's
        position, not the snaps'. A place that is not found raises
        :class:`~vidnavigator.NotFoundError` (``place_not_found``).
        """
        return self._call(_core.get_snapchat_place_snaps(
            place=place, include_usage=include_usage,
        ))

    def get_snapchat_profile(
        self,
        *,
        username: str,
        include_snaps: bool = False,
        include_usage: bool = False,
    ) -> models.SnapchatProfileResponse:
        """Get a public Snapchat profile (a creator, a public figure, a business), right away, without AI.

        ``data`` has the ``profile``, its ``spotlights`` (videos), its current
        ``story`` (``None`` when there is none) and its ``highlights``.

        Parameters
        ----------
        username:
            The username, ``@username`` or the profile's URL
            (``https://www.snapchat.com/@username``).
        include_snaps:
            Give the snaps (the address of each image and video) of the story
            and of each highlight. Default ``False``.
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        A profile that does not exist raises
        :class:`~vidnavigator.NotFoundError` (``profile_not_found``).
        """
        return self._call(_core.get_snapchat_profile(
            username=username, include_snaps=include_snaps, include_usage=include_usage,
        ))

    def get_snapchat_video(
        self,
        *,
        url: str,
        include_usage: bool = False,
    ) -> models.SnapchatVideoResponse:
        """Get one Snapchat Spotlight video's details, right away, without AI.

        *url* is a Spotlight link (``https://www.snapchat.com/spotlight/...``,
        ``https://www.snapchat.com/@username/spotlight/...``) or a share link
        that leads to one. ``data.video`` has the title, the creator's caption,
        Snapchat's description, date, length, counts, creator, the address of
        the video file and, when Snapchat made one, of its transcript. A video
        that does not exist raises :class:`~vidnavigator.NotFoundError`
        (``video_not_found``); a link that is not a Spotlight,
        :class:`~vidnavigator.BadRequestError` (``invalid_url``).
        """
        return self._call(_core.get_snapchat_video(
            url=url, include_usage=include_usage,
        ))

    def search_facebook(
        self,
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
    ) -> models.FacebookSearchResponse:
        """Search Facebook's public posts by keyword, right away (no job, no AI), one page per call.

        ``data.posts`` holds the posts (:class:`~vidnavigator.models.FacebookPost`):
        text, author, date, counts, photos, videos and links. It is empty when
        Facebook finds none. Only the parameters you pass are sent.

        Parameters
        ----------
        query:
            Words to search, up to 200 characters. Required, except with *cursor*.
        sort:
            ``"latest"`` (the API's default: newest first) or ``"top"``
            (Facebook's own order, better for days in the past).
        match:
            ``"broad"`` (the API's default: what Facebook finds, near words
            included) or ``"all_words"``: only the posts that hold every word
            of *query* in their text, in the post they share or in the title
            of their link. It returns fewer posts, sometimes none.
        max_results:
            Number of posts, 1-100 (the API's default: 10).
        after_datetime / before_datetime:
            Only posts published in this window: ``YYYY-MM-DD``, an ISO
            datetime with a timezone, or a Python ``date`` / ``datetime``. A
            day alone in *before_datetime* is included whole.
        country:
            Country whose Facebook results you get (ISO 3166-1 alpha-2,
            lowercase or uppercase). The API's default: ``FR``.
        location_id:
            Numeric ID of a Facebook place (a city, a venue): the posts tagged
            there come first.
        cursor:
            ``data.next_cursor`` of the previous call, for the next posts. What
            you asked travels in it: beside it, only *max_results* and
            *include_usage* are read.
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        An answer can hold fewer posts than *max_results*, or none, and still
        have a ``next_cursor``: the end is ``next_cursor is None``.
        :class:`~vidnavigator.ServerError` (502, ``facebook_unavailable``)
        means Facebook did not answer: retry in a moment.
        Raises ``ValueError`` when neither *query* nor *cursor* is given.
        """
        return self._call(_core.search_facebook(
            query=query,
            sort=sort,
            match=match,
            max_results=max_results,
            after_datetime=after_datetime,
            before_datetime=before_datetime,
            country=country,
            location_id=location_id,
            cursor=cursor,
            include_usage=include_usage,
        ))

    def list_facebook_posts(
        self,
        *,
        url: Optional[str] = None,
        max_results: Optional[int] = None,
        after_datetime: Optional[DateLike] = None,
        before_datetime: Optional[DateLike] = None,
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.FacebookPostsResponse:
        """List the posts of a Facebook page, public profile or public group, newest first, without AI, one page per call.

        ``data.source`` is the page or the group
        (:class:`~vidnavigator.models.FacebookSource`), ``data.posts`` its
        posts (:class:`~vidnavigator.models.FacebookPost`). Only the
        parameters you pass are sent.

        Parameters
        ----------
        url:
            Address of the page, public profile or public group. A username
            (``"example.page"``) or a numeric ID works for a page. Required,
            except with *cursor*.
        max_results:
            Number of posts, 1-100 (the API's default: 10).
        after_datetime / before_datetime:
            Only posts published in this window, as in :meth:`search_facebook`.
        cursor:
            ``data.next_cursor`` of the previous call, for the next posts. The
            page or group and the dates travel in it.
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        An answer can hold fewer posts than *max_results*, or none, and still
        have a ``next_cursor``: the posts of a group between two past dates
        come after all its newer ones. The end is ``next_cursor is None``.
        An address with no public page, profile or group raises
        :class:`~vidnavigator.NotFoundError` (``source_not_found``), as does
        one whose posts are not public (``source_not_public``).
        Raises ``ValueError`` when neither *url* nor *cursor* is given.
        """
        return self._call(_core.list_facebook_posts(
            url=url,
            max_results=max_results,
            after_datetime=after_datetime,
            before_datetime=before_datetime,
            cursor=cursor,
            include_usage=include_usage,
        ))

    def get_facebook_post(
        self,
        *,
        url: str,
        include_usage: bool = False,
    ) -> models.FacebookPostResponse:
        """Get one public Facebook post, with its counts at the time of the call, right away, without AI.

        *url* is the address of a post, a photo, a video, a reel or a group
        post, or a share link that leads to one (``fb.watch``,
        ``facebook.com/share/...``). ``data.post`` is a
        :class:`~vidnavigator.models.FacebookPost`; its comments come from
        :meth:`list_facebook_comments`. An address with no public post raises
        :class:`~vidnavigator.NotFoundError` (``post_not_found``); one that is
        not the address of a post, :class:`~vidnavigator.BadRequestError`
        (``invalid_url``).
        """
        return self._call(_core.get_facebook_post(
            url=url, include_usage=include_usage,
        ))

    def list_facebook_comments(
        self,
        *,
        url: Optional[str] = None,
        sort: Optional[str] = None,
        include_replies: Optional[bool] = None,
        max_results: Optional[int] = None,
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.FacebookCommentsResponse:
        """List the comments of a public Facebook post, each followed by its replies, without AI, one page per call.

        ``data.comments`` is a flat list of
        :class:`~vidnavigator.models.FacebookComment`: ``depth`` is 0 for a
        comment and 1 or more for a reply, whose ``parent_id`` is the ID of
        what it answers. ``data.post`` has the post's ``id``, ``url`` and
        ``comments`` (their number). Only the parameters you pass are sent.

        Parameters
        ----------
        url:
            Address of the post, as in :meth:`get_facebook_post`. Required,
            except with *cursor*.
        sort:
            ``"top"`` (the API's default: Facebook's own order) or
            ``"latest"`` (newest first).
        include_replies:
            ``False`` leaves the replies out (the API's default: ``True``).
        max_results:
            Number of comments, 1-200 (the API's default: 30). The replies
            count in it.
        cursor:
            ``data.next_cursor`` of the previous call, for the next comments.
            The post, the sort and the replies travel in it.
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        ``data.next_cursor`` is ``None`` at the end of the list. Facebook
        counts comments it does not show to everyone: a whole list can hold
        fewer comments than ``data.post.comments``. An address with no
        public post raises :class:`~vidnavigator.NotFoundError`
        (``post_not_found``).
        Raises ``ValueError`` when neither *url* nor *cursor* is given.
        """
        return self._call(_core.list_facebook_comments(
            url=url,
            sort=sort,
            include_replies=include_replies,
            max_results=max_results,
            cursor=cursor,
            include_usage=include_usage,
        ))

    def search_instagram(
        self,
        *,
        query: Optional[str] = None,
        mode: str = "popular",
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.InstagramSearchResponse:
        """List the popular Instagram reels of a keyword, right away (no job, no AI), one page per call.

        ``data.posts`` holds the reels (:class:`~vidnavigator.models.InstagramPost`):
        caption, date, views, likes, comments and creator. It is a short list,
        usually fewer than 100 reels in all, rarely recent, and empty for many
        keywords: try a shorter or more common word. To follow what is published
        now, list the reels of a creator with :meth:`list_instagram_reels`.

        Parameters
        ----------
        query:
            Words to search, up to 200 characters. Required, except with *cursor*.
        mode:
            ``"popular"`` (the default): the reels Instagram puts forward for
            these words.
        cursor:
            ``data.next_cursor`` of the previous call, for the next reels. The
            words and the mode travel in it.
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        ``data.next_cursor`` is ``None`` at the end of the list.
        :class:`~vidnavigator.ServerError` (502, ``instagram_unavailable``)
        means Instagram did not answer: retry in a few minutes.
        Raises ``ValueError`` when neither *query* nor *cursor* is given.
        """
        return self._call(_core.search_instagram(
            query=query, mode=mode, cursor=cursor, include_usage=include_usage,
        ))

    def get_instagram_profile(
        self,
        *,
        username: str,
        include_usage: bool = False,
    ) -> models.InstagramProfileResponse:
        """Get one Instagram profile, right away, without AI: name, bio, links, followers, picture and highlights.

        ``data.profile`` is an :class:`~vidnavigator.models.InstagramProfile`. A
        private profile is given too, with ``private`` at ``True``: its posts and
        reels cannot be listed. The number of posts of a profile is not available.

        Parameters
        ----------
        username:
            The username, ``@username`` or the address of the profile.
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        A username with no profile raises :class:`~vidnavigator.NotFoundError`
        (``profile_not_found``).
        """
        return self._call(_core.get_instagram_profile(
            username=username, include_usage=include_usage,
        ))

    def list_instagram_posts(
        self,
        *,
        username: Optional[str] = None,
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.InstagramPostsResponse:
        """List the posts of a public Instagram profile, its pinned ones first, then the latest, without AI, 12 per call.

        ``data.posts`` holds photos, carousels, videos and reels
        (:class:`~vidnavigator.models.InstagramPost`) with their ``caption``,
        ``hashtags`` and ``published_at_estimated``. This list has no views,
        likes, comments or exact date: :meth:`list_instagram_reels` gives the
        counts of the reels, :meth:`get_instagram_post` the likes, the number of
        comments and the date of one post.

        Parameters
        ----------
        username:
            The username, ``@username`` or the address of the profile. Required,
            except with *cursor*.
        cursor:
            ``data.next_cursor`` of the previous call, for the next posts. The
            profile travels in it.
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        ``data.next_cursor`` is ``None`` at the end of the list. A private
        profile raises :class:`~vidnavigator.AccessDeniedError`
        (``profile_private``), a username with no profile
        :class:`~vidnavigator.NotFoundError` (``profile_not_found``).
        Raises ``ValueError`` when neither *username* nor *cursor* is given.
        """
        return self._call(_core.list_instagram_posts(
            username=username, cursor=cursor, include_usage=include_usage,
        ))

    def list_instagram_reels(
        self,
        *,
        username: Optional[str] = None,
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.InstagramReelsResponse:
        """List the reels of a public Instagram profile, the latest first, without AI, 12 per call.

        ``data.reels`` holds :class:`~vidnavigator.models.InstagramPost` objects
        with their ``views``, ``likes``, ``comments`` and
        ``published_at_estimated``. This list has no caption, length or exact
        date: :meth:`get_instagram_post` gives them for one reel. The ``url`` of
        a reel works with :meth:`transcribe_video`, :meth:`watch_video` and
        :meth:`extract_video_data`.

        Parameters
        ----------
        username:
            The username, ``@username`` or the address of the profile. Required,
            except with *cursor*.
        cursor:
            ``data.next_cursor`` of the previous call, for the next reels. The
            profile travels in it.
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        ``data.next_cursor`` is ``None`` at the end of the list. A private
        profile raises :class:`~vidnavigator.AccessDeniedError`
        (``profile_private``), a username with no profile
        :class:`~vidnavigator.NotFoundError` (``profile_not_found``).
        Raises ``ValueError`` when neither *username* nor *cursor* is given.
        """
        return self._call(_core.list_instagram_reels(
            username=username, cursor=cursor, include_usage=include_usage,
        ))

    def get_instagram_post(
        self,
        *,
        url: str,
        include_usage: bool = False,
    ) -> models.InstagramPostResponse:
        """Get one public Instagram post or reel, right away, without AI.

        ``data.post`` (:class:`~vidnavigator.models.InstagramPost`) has its
        caption, exact date, likes, number of comments and creator, the address
        of its video file and, for a carousel, each photo and video in
        ``media``. The number of views is not available here:
        :meth:`list_instagram_reels` gives it for the reels of a profile.

        Parameters
        ----------
        url:
            Address of the post or reel (``instagram.com/p/...`` or
            ``instagram.com/reel/...``).
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        An address with no public post raises
        :class:`~vidnavigator.NotFoundError` (``post_not_found``).
        """
        return self._call(_core.get_instagram_post(
            url=url, include_usage=include_usage,
        ))

    def list_instagram_comments(
        self,
        *,
        url: Optional[str] = None,
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.InstagramCommentsResponse:
        """List the comments of a public Instagram post or reel, in Instagram's order, without AI, up to 24 per call.

        ``data.comments`` holds :class:`~vidnavigator.models.InstagramComment`
        objects, ``data.post`` the ``id``, ``shortcode`` and ``url`` of the post.
        The replies to a comment are not available. Instagram counts them, and
        the comments it hides, in the number of comments of a post: a whole list
        can hold fewer.

        Parameters
        ----------
        url:
            Address of the post or reel, as in :meth:`get_instagram_post`.
            Required, except with *cursor*.
        cursor:
            ``data.next_cursor`` of the previous call, for the next comments. The
            post travels in it.
        include_usage:
            When True, the response includes a per-call ``usage`` block.

        ``data.next_cursor`` is ``None`` at the end of the list. An address with
        no public post raises :class:`~vidnavigator.NotFoundError`
        (``post_not_found``).
        Raises ``ValueError`` when neither *url* nor *cursor* is given.
        """
        return self._call(_core.list_instagram_comments(
            url=url, cursor=cursor, include_usage=include_usage,
        ))

    def search_files(
        self,
        *,
        query: str,
        namespace_ids: Optional[List[str]] = None,
        include_usage: bool = False,
    ) -> models.FileSearchResponse:
        """Search the content of your uploaded files in natural language."""
        return self._call(_core.search_files(
            query=query, namespace_ids=namespace_ids, include_usage=include_usage,
        ))

    # Namespaces -------------------------------------------------------------------
    def get_namespaces(self) -> models.NamespaceListResponse:
        """List all namespaces for the authenticated user."""
        return self._call(_core.get_namespaces())

    def create_namespace(self, name: str) -> models.NamespaceResponse:
        """Create a new namespace."""
        return self._call(_core.create_namespace(name))

    def update_namespace(self, namespace_id: str, name: str) -> models.MessageResponse:
        """Rename a namespace."""
        return self._call(_core.update_namespace(namespace_id, name))

    def delete_namespace(self, namespace_id: str) -> models.MessageResponse:
        """Delete a namespace."""
        return self._call(_core.delete_namespace(namespace_id))

    def update_file_namespaces(
        self,
        file_id: str,
        namespace_ids: List[str],
    ) -> models.FileNamespacesResponse:
        """Replace namespace assignments for a file.

        Returns the updated *namespace_ids* and resolved *namespaces*.
        """
        return self._call(_core.update_file_namespaces(file_id, namespace_ids))

    # Uploads ----------------------------------------------------------------------
    def upload_file(
        self,
        file_path: Optional[str] = None,
        *,
        source_url: Optional[str] = None,
        wait_for_completion: bool = False,
        namespace_ids: Optional[List[str]] = None,
        include_scenes: bool = False,
        include_speakers: bool = False,
    ) -> Dict[str, Any]:
        """Upload an audio or video file: a local file, or the link to one.

        Parameters
        ----------
        file_path: Optional[str]
            Path to the local file. Pass exactly one of *file_path* and
            *source_url*: ``ValueError`` is raised before anything is sent
            otherwise.
        source_url: Optional[str]
            The link of a public audio or video file, in place of
            *file_path*. It must lead to the file itself, without a sign-in,
            and stay valid while the file is ``processing``; for the page of a
            video on a platform, use :meth:`transcribe_video` or
            :meth:`watch_video`. The other options work the same. A link that
            clearly gives no file raises :class:`~vidnavigator.BadRequestError`
            (``source_url_unavailable``, ``unsupported_url``...). When that is
            only found out later, the file ends as ``failed`` and
            ``file_info.error_message`` says why;
            :meth:`retry_file_processing` tries the link again.
        wait_for_completion: bool
            If *True*, the call will wait until processing finishes before returning.
        namespace_ids: Optional[List[str]]
            Namespace IDs to assign.
        include_scenes: bool
            If *True*, what the file shows is analyzed as well (video files
            only). Follow ``file_info.scenes_status`` with :meth:`get_file`.
        include_speakers: bool
            If *True*, each segment of the transcript that :meth:`get_file`
            returns has a ``speaker`` label (``A``, ``B``...); with its
            *transcript_text*, the text has one line per speaker turn, each
            starting with its label (``A: ...``). The label tells voices
            apart, it does not identify people. When the speakers of the file
            could not be told apart, its transcript comes without labels and
            ``.data.speakers_error`` is set. The choice is made at the upload,
            and :meth:`retry_file_processing` keeps it.
        """
        return self._call(_core.upload_file(
            file_path, source_url=source_url, wait_for_completion=wait_for_completion,
            namespace_ids=namespace_ids, include_scenes=include_scenes, include_speakers=include_speakers,
        ))

    def watch_file(self, file_id: str) -> models.FileScenesResponse:
        """Watch a file already uploaded: start the analysis of what its picture shows.

        Calls ``POST /watch/file``, as :meth:`watch_video` does for an online
        video. The scenes of a file are analyzed once and kept with it. Follow
        ``file_info.scenes_status`` with :meth:`get_file`: it goes from
        ``"processing"`` to ``"completed"`` (the scenes are then in
        ``.data.scenes``) or ``"failed"`` (``file_info.scenes_error`` says
        why). :meth:`extract_file_data` reads them with ``include_scenes=True``.

        Calling it again while the analysis runs, or once it is done, starts
        nothing new: ``.data.scenes_status`` says where it stands. An audio
        file has no picture: the call raises
        :class:`~vidnavigator.BadRequestError` (``frames_not_available``).
        """
        return self._call(_core.watch_file(file_id))

    def retry_file_processing(self, file_id: str) -> Dict[str, Any]:
        return self._call(_core.file_action("POST", f"/file/{file_id}/retry"))

    def cancel_file_upload(self, file_id: str) -> Dict[str, Any]:
        return self._call(_core.file_action("POST", f"/file/{file_id}/cancel"))

    def delete_file(self, file_id: str) -> Dict[str, Any]:
        return self._call(_core.file_action("DELETE", f"/file/{file_id}/delete"))

    def get_file_url(self, file_id: str) -> Dict[str, Any]:
        return self._call(_core.file_action("GET", f"/file/{file_id}/url"))

    # System -----------------------------------------------------------------------
    def get_usage(self) -> models.UsageResponse:
        """Retrieve current API usage and storage information."""
        return self._call(_core.get_usage())

    def health_check(self) -> models.HealthResponse:
        return self._call(_core.health_check())

    # Tweet analysis ---------------------------------------------------------------
    def submit_tweet_statement(
        self,
        *,
        tweet_id: str,
        include_scenes: bool = False,
        webhook_url: Optional[str] = None,
    ) -> Job:
        """Start a tweet claim analysis job and return its handle immediately.

        ``.result()`` on the handle returns a
        :class:`~vidnavigator.models.TweetStatementResponse`. Same parameters
        as :meth:`get_tweet_statement`. *webhook_url* is passed through
        (``""`` opts out of your account default).
        """
        return self._submit(_core.submit_tweet_statement(
            tweet_id=tweet_id,
            include_scenes=include_scenes,
            webhook_url=webhook_url,
        ))

    def get_tweet_statement(
        self,
        *,
        tweet_id: str,
        include_usage: bool = False,
        include_scenes: bool = False,
        webhook_url: Optional[str] = None,
        timeout: Optional[float] = DEFAULT_JOB_TIMEOUT,
    ) -> models.TweetStatementResponse:
        """Extract a structured claim analysis from an X/Twitter tweet and wait for it.

        Runs as a background job (``POST /tweet/statement/async`` then polling),
        so tweets carrying long videos work too.

        With ``include_scenes=True`` what the post's video and the quoted
        post's video show (their scenes, with the text readable on screen) is
        read as well and used with their transcripts, so a video without speech
        is summarized from its picture. ``.data.frames_analyzed`` is then the
        number of frames read; ``.data.scenes_error`` is set when a video's
        picture could not be read (that video is then summarized from its
        transcript alone).
        """
        job = self.submit_tweet_statement(
            tweet_id=tweet_id,
            include_scenes=include_scenes,
            webhook_url=webhook_url,
        )
        return job.result(timeout=timeout, include_usage=include_usage)

    # Convenience ------------------------------------------------------------------
    def close(self) -> None:
        """Close the underlying HTTP session."""
        self.session.close()

    def __enter__(self) -> "VidNavigatorClient":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
