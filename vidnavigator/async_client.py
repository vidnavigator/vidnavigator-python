"""Asyncio client for the VidNavigator Developer API.

Requires the ``async`` extra: ``pip install "vidnavigator[async]"``.
"""

from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator, Awaitable, Callable, Dict, List, Literal, Optional, Union, overload

try:  # httpx is an optional dependency
    import httpx
except ImportError:  # pragma: no cover - exercised only without the extra
    httpx = None  # type: ignore[assignment]

from .exceptions import PaymentRequiredError, VidNavigatorError
from .jobs import DEFAULT_JOB_TIMEOUT, AsyncJob
from .operations import Operation
from . import _core, models
from ._core import DEFAULT_BASE_URL, DateLike, Request


class AsyncVidNavigatorClient:
    """Asyncio client for the VidNavigator Developer API.

    Same methods and arguments as :class:`~vidnavigator.VidNavigatorClient`,
    as coroutines. Job methods return an :class:`~vidnavigator.AsyncJob`, and
    waiting for a job never blocks the event loop.

    Parameters
    ----------
    api_key:
        Your VidNavigator API key, or ``None`` to read ``VIDNAVIGATOR_API_KEY``.
    base_url:
        Override the default API base URL (useful for testing/staging).
    timeout:
        Per-request timeout in seconds.
    http_client:
        Optional ``httpx.AsyncClient`` to send requests with. You stay
        responsible for closing a client you pass in.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: Union[int, float] = 30,
        http_client: Optional["httpx.AsyncClient"] = None,
    ) -> None:
        if httpx is None:
            raise ImportError(
                'AsyncVidNavigatorClient requires httpx: pip install "vidnavigator[async]"'
            )
        self._headers = _core.default_headers(_core.resolve_api_key(api_key))
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._owns_http_client = http_client is None
        self.http_client = http_client or httpx.AsyncClient(timeout=timeout)

        # Same operation objects as the sync client: `await client.tiktok_search(...)`,
        # `await client.tiktok_search.submit(...)`, `client.tiktok_search.resume(task_id)`.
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
    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        files: Any = None,
        min_timeout: Optional[float] = None,
    ) -> Any:
        timeout = self.timeout
        if min_timeout is not None and isinstance(timeout, (int, float)):
            # A call known to run long raises the timeout, never lowers it.
            timeout = max(timeout, min_timeout)
        try:
            response = await self.http_client.request(
                method,
                f"{self.base_url}{path}",
                params=params,
                json=json_body,
                data=data,
                files=files,
                headers=self._headers,
                timeout=timeout,
            )
        except httpx.HTTPError as exc:
            raise VidNavigatorError(f"Request failed: {exc}") from exc
        return _core.decode_response(response, ok=response.is_success, reason_attr="reason_phrase")

    async def _call(self, req: Request) -> Any:
        """Send a request built by :mod:`vidnavigator._core` and parse the response."""
        if req.upload is None:
            raw = await self._request(req.method, req.path, **req.kwargs)
        else:
            up = req.upload
            with open(up.path, "rb") as fp:
                files = {up.field: (up.filename, fp, up.content_type)}
                raw = await self._request(req.method, req.path, files=files, **req.kwargs)
        return req.parse(raw)

    async def _submit(self, req: Request) -> AsyncJob:
        submitted = await self._call(req)
        task_id = _core.submitted_task_id(req.job_type, submitted)
        return AsyncJob(self, req.job_type, task_id, submit_response=submitted)

    def _live_events_timeout(self) -> "httpx.Timeout":
        """The client's timeout, with the read timeout of the event stream."""
        if isinstance(self.timeout, httpx.Timeout):
            own = self.timeout
            return httpx.Timeout(connect=own.connect, read=_core.LIVE_EVENTS_READ_TIMEOUT,
                                 write=own.write, pool=own.pool)
        return httpx.Timeout(self.timeout, read=_core.LIVE_EVENTS_READ_TIMEOUT)

    # ---------------------------------------------------------------------
    # Background jobs
    # ---------------------------------------------------------------------

    def resume_job(self, job_type: str, task_id: str) -> AsyncJob:
        """Rebuild the handle of a job submitted earlier. See :meth:`VidNavigatorClient.resume_job`."""
        return AsyncJob(self, job_type, task_id)

    # Transcripts ------------------------------------------------------------------
    async def get_transcript(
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
        """Extract the captions of any supported online video. See :meth:`VidNavigatorClient.get_transcript`."""
        return await self._call(_core.get_transcript(
            video_url=video_url,
            language=language,
            metadata_only=metadata_only,
            fallback_to_metadata=fallback_to_metadata,
            transcript_text=transcript_text,
            translate_to=translate_to,
            include_usage=include_usage,
        ))

    async def submit_transcribe_video(
        self,
        *,
        video_url: str,
        transcript_text: bool = False,
        all_videos: bool = False,
        include_speakers: Optional[bool] = None,
        translate_to: Optional[str] = None,
        webhook_url: Optional[str] = None,
    ) -> AsyncJob:
        """Start a speech-to-text job and return its handle immediately."""
        return await self._submit(_core.submit_transcribe_video(
            video_url=video_url,
            transcript_text=transcript_text,
            all_videos=all_videos,
            include_speakers=include_speakers,
            translate_to=translate_to,
            webhook_url=webhook_url,
        ))

    async def transcribe_video(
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
        """Transcribe an online video with speech-to-text and wait for the result.

        See :meth:`VidNavigatorClient.transcribe_video`.
        """
        job = await self.submit_transcribe_video(
            video_url=video_url,
            transcript_text=transcript_text,
            all_videos=all_videos,
            include_speakers=include_speakers,
            translate_to=translate_to,
            webhook_url=webhook_url,
        )
        return await job.result(timeout=timeout, include_usage=include_usage)

    # Watch ------------------------------------------------------------------------
    async def submit_watch_video(
        self,
        *,
        video_url: str,
        include_transcript: bool = True,
        transcript_text: bool = False,
        include_speakers: Optional[bool] = None,
        webhook_url: Optional[str] = None,
    ) -> AsyncJob:
        """Start watching a video and return the job's handle immediately.

        See :meth:`VidNavigatorClient.submit_watch_video`.
        """
        return await self._submit(_core.submit_watch_video(
            video_url=video_url,
            include_transcript=include_transcript,
            transcript_text=transcript_text,
            include_speakers=include_speakers,
            webhook_url=webhook_url,
        ))

    async def watch_video(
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

        See :meth:`VidNavigatorClient.watch_video`.
        """
        job = await self.submit_watch_video(
            video_url=video_url,
            include_transcript=include_transcript,
            transcript_text=transcript_text,
            include_speakers=include_speakers,
            webhook_url=webhook_url,
        )
        return await job.result(timeout=timeout, include_usage=include_usage)

    # Files ------------------------------------------------------------------------
    async def get_files(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        status: Optional[str] = None,
        namespace_id: Optional[str] = None,
    ) -> models.FilesListResponse:
        """Retrieve a paginated list of uploaded files."""
        return await self._call(_core.get_files(
            limit=limit, offset=offset, status=status, namespace_id=namespace_id,
        ))

    async def get_file(self, file_id: str, *, transcript_text: bool = False) -> models.FileResponse:
        """Retrieve details (and transcript) for a specific file."""
        return await self._call(_core.get_file(file_id, transcript_text=transcript_text))

    async def upload_file(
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

        Pass exactly one of *file_path* and *source_url* (the link of a public
        audio or video file).
        ``include_scenes=True`` also analyzes what a video file shows;
        ``include_speakers=True`` adds a ``speaker`` label to each segment of
        its transcript. See :meth:`VidNavigatorClient.upload_file`.
        """
        return await self._call(_core.upload_file(
            file_path, source_url=source_url, wait_for_completion=wait_for_completion,
            namespace_ids=namespace_ids, include_scenes=include_scenes, include_speakers=include_speakers,
        ))

    async def watch_file(self, file_id: str) -> models.FileScenesResponse:
        """Watch a file already uploaded: ``POST /watch/file`` (see the sync client for details)."""
        return await self._call(_core.watch_file(file_id))

    async def retry_file_processing(self, file_id: str) -> Dict[str, Any]:
        return await self._call(_core.file_action("POST", f"/file/{file_id}/retry"))

    async def cancel_file_upload(self, file_id: str) -> Dict[str, Any]:
        return await self._call(_core.file_action("POST", f"/file/{file_id}/cancel"))

    async def delete_file(self, file_id: str) -> Dict[str, Any]:
        return await self._call(_core.file_action("DELETE", f"/file/{file_id}/delete"))

    async def get_file_url(self, file_id: str) -> Dict[str, Any]:
        return await self._call(_core.file_action("GET", f"/file/{file_id}/url"))

    # Extraction -------------------------------------------------------------------
    async def submit_extract_video_data(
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
    ) -> AsyncJob:
        """Start a structured-data extraction job and return its handle immediately."""
        return await self._submit(_core.submit_extract_video_data(
            video_url=video_url,
            schema=schema,
            schema_file=schema_file,
            what_to_extract=what_to_extract,
            transcribe=transcribe,
            include_scenes=include_scenes,
            include_transcript=include_transcript,
            webhook_url=webhook_url,
        ))

    async def extract_video_data(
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

        ``include_scenes=True`` also fills the fields from what the video shows;
        with ``include_transcript=False``, from what it shows alone.
        """
        job = await self.submit_extract_video_data(
            video_url=video_url,
            schema=schema,
            schema_file=schema_file,
            what_to_extract=what_to_extract,
            transcribe=transcribe,
            include_scenes=include_scenes,
            include_transcript=include_transcript,
            webhook_url=webhook_url,
        )
        return await job.result(timeout=timeout, include_usage=include_usage)

    async def extract_file_data(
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
        """Extract structured data from an uploaded file. ``include_scenes=True`` also uses its scenes."""
        return await self._call(_core.extract_file_data(
            file_id=file_id,
            schema=schema,
            schema_file=schema_file,
            what_to_extract=what_to_extract,
            include_usage=include_usage,
            include_scenes=include_scenes,
            include_transcript=include_transcript,
        ))

    # TikTok -----------------------------------------------------------------------
    async def submit_tiktok_profile_scrape(
        self,
        *,
        profile_url: str,
        max_posts: Optional[int] = None,
        after_datetime: Optional[DateLike] = None,
        before_datetime: Optional[DateLike] = None,
        min_likes: Optional[int] = None,
        max_likes: Optional[int] = None,
        webhook_url: Optional[str] = None,
    ) -> AsyncJob:
        """Start a job that lists the videos of a TikTok profile and return its handle immediately."""
        return await self._submit(_core.submit_tiktok_profile_scrape(
            profile_url=profile_url,
            max_posts=max_posts,
            after_datetime=after_datetime,
            before_datetime=before_datetime,
            min_likes=min_likes,
            max_likes=max_likes,
            webhook_url=webhook_url,
        ))

    async def scrape_tiktok_profile(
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
        """List the videos of a TikTok profile: wait for every matching one (or the first page of *limit*)."""
        job = await self.submit_tiktok_profile_scrape(
            profile_url=profile_url,
            max_posts=max_posts,
            after_datetime=after_datetime,
            before_datetime=before_datetime,
            min_likes=min_likes,
            max_likes=max_likes,
            webhook_url=webhook_url,
        )
        return await job.result(timeout=timeout, include_usage=include_usage, limit=limit)

    async def get_tiktok_profile_scrape(
        self,
        task_id: str,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        include_usage: bool = False,
    ) -> models.TikTokProfileResponse:
        """Fetch a TikTok profile task once and retrieve a page of videos."""
        return await self._call(_core.get_tiktok_profile_scrape(
            task_id, cursor=cursor, limit=limit, include_usage=include_usage,
        ))

    async def submit_tiktok_search(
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
    ) -> AsyncJob:
        """Start a TikTok keyword search job and return its handle immediately."""
        return await self._submit(_core.submit_tiktok_search(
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

    async def search_tiktok(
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
        """Run a TikTok keyword search and wait for every result (or the first page of *limit*)."""
        job = await self.submit_tiktok_search(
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
        return await job.result(timeout=timeout, include_usage=include_usage, limit=limit)

    async def get_tiktok_search(
        self,
        task_id: str,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        include_usage: bool = False,
    ) -> models.TikTokSearchResponse:
        """Fetch a TikTok keyword search task once and retrieve a page of results."""
        return await self._call(_core.get_tiktok_search(
            task_id, cursor=cursor, limit=limit, include_usage=include_usage,
        ))

    async def submit_tiktok_live_search(
        self,
        *,
        query: str,
        max_results: Optional[int] = None,
        country: Optional[str] = None,
        include_stream_urls: Optional[bool] = None,
        webhook_url: Optional[str] = None,
    ) -> AsyncJob:
        """Start a search of TikTok LIVE rooms broadcasting now, and return its handle immediately."""
        return await self._submit(_core.submit_tiktok_live_search(
            query=query,
            max_results=max_results,
            country=country,
            include_stream_urls=include_stream_urls,
            webhook_url=webhook_url,
        ))

    async def search_tiktok_live(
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
        """Search TikTok LIVE rooms and wait for every room (or the first page of *limit*)."""
        job = await self.submit_tiktok_live_search(
            query=query,
            max_results=max_results,
            country=country,
            include_stream_urls=include_stream_urls,
            webhook_url=webhook_url,
        )
        return await job.result(timeout=timeout, include_usage=include_usage, limit=limit)

    async def get_tiktok_live_search(
        self,
        task_id: str,
        *,
        cursor: Optional[str] = None,
        limit: int = 50,
        include_usage: bool = False,
    ) -> models.TikTokLiveSearchResponse:
        """Fetch a TikTok LIVE search task once and retrieve a page of rooms."""
        return await self._call(_core.get_tiktok_live_search(
            task_id, cursor=cursor, limit=limit, include_usage=include_usage,
        ))

    async def get_tiktok_live_room(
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
        """Get one TikTok LIVE room, synchronously. See :meth:`VidNavigatorClient.get_tiktok_live_room`."""
        return await self._call(_core.get_tiktok_live_room(
            room_id=room_id,
            username=username,
            url=url,
            include_comments=include_comments,
            comments_limit=comments_limit,
            include_stream_urls=include_stream_urls,
            include_usage=include_usage,
        ))

    # TikTok LIVE transcription ----------------------------------------------------
    async def start_tiktok_live_transcription(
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
        """Start transcribing a TikTok LIVE room in real time.

        See :meth:`VidNavigatorClient.start_tiktok_live_transcription`.
        """
        return await self._call(_core.start_tiktok_live_transcription(
            room_id=room_id,
            username=username,
            url=url,
            language=language,
            max_duration_minutes=max_duration_minutes,
            include_partials=include_partials,
            include_speakers=include_speakers,
            webhook_url=webhook_url,
        ))

    async def list_tiktok_live_transcriptions(self, status: str = "active") -> models.LiveTranscriptionListResponse:
        """List your organization's TikTok LIVE transcription sessions: ``"active"`` (default) or ``"all"``."""
        return await self._call(_core.list_tiktok_live_transcriptions(status))

    async def get_tiktok_live_transcription(
        self,
        session_id: str,
        after_seq: int = 0,
        limit: Optional[int] = None,
    ) -> models.LiveTranscriptionResponse:
        """Get a LIVE transcription session and the final sentences after *after_seq*."""
        return await self._call(_core.get_tiktok_live_transcription(session_id, after_seq=after_seq, limit=limit))

    async def stop_tiktok_live_transcription(self, session_id: str) -> models.LiveTranscriptionStopResponse:
        """Stop a LIVE transcription session; it ends within a few seconds."""
        return await self._call(_core.stop_tiktok_live_transcription(session_id))

    async def stream_tiktok_live_transcription_events(
        self,
        session_id: Optional[str] = None,
        *,
        after: Optional[int] = None,
        reconnect: bool = True,
    ) -> AsyncIterator[models.LiveTranscriptionEvent]:
        """Follow LIVE transcriptions as they happen: an async generator over the API's event stream.

        ``async for event in client.stream_tiktok_live_transcription_events(session_id): ...``
        Same events, parameters and reconnection as
        :meth:`VidNavigatorClient.stream_tiktok_live_transcription_events`.
        Closing the generator (``await events.aclose()``, or
        ``contextlib.aclosing``) closes the connection.
        """
        events = self._stream_live_events(_core.TIKTOK_LIVE_EVENTS_PATH, _core.live_transcription_event,
                                          session_id, after, reconnect)
        try:
            async for event in events:
                yield event
        finally:
            await events.aclose()  # closing this generator closes the connection at once

    async def iter_tiktok_live_transcription_segments(
        self,
        session_id: str,
        *,
        after_seq: int = 0,
        poll_interval: float = _core.LIVE_SEGMENTS_POLL_INTERVAL,
    ) -> AsyncIterator[models.LiveTranscriptSegment]:
        """Iterate over the final sentences of a session by polling, until the session is over.

        An async generator; see
        :meth:`VidNavigatorClient.iter_tiktok_live_transcription_segments`.
        """
        segments = self._iter_live_items(self.get_tiktok_live_transcription, "segments", session_id,
                                         after_seq, poll_interval)
        try:
            async for segment in segments:
                yield segment
        finally:
            await segments.aclose()

    # YouTube LIVE transcription ---------------------------------------------------
    async def start_youtube_live_transcription(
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

        See :meth:`VidNavigatorClient.start_youtube_live_transcription`.
        """
        return await self._call(_core.start_youtube_live_transcription(
            video_id=video_id,
            url=url,
            channel=channel,
            language=language,
            max_duration_minutes=max_duration_minutes,
            include_partials=include_partials,
            include_speakers=include_speakers,
            webhook_url=webhook_url,
        ))

    async def list_youtube_live_transcriptions(self, status: str = "active") -> models.LiveTranscriptionListResponse:
        """List your organization's YouTube LIVE transcription sessions: ``"active"`` (default) or ``"all"``."""
        return await self._call(_core.list_youtube_live_transcriptions(status))

    async def get_youtube_live_transcription(
        self,
        session_id: str,
        after_seq: int = 0,
        limit: Optional[int] = None,
    ) -> models.LiveTranscriptionResponse:
        """Get a YouTube LIVE transcription session and the final sentences after *after_seq*."""
        return await self._call(_core.get_youtube_live_transcription(session_id, after_seq=after_seq, limit=limit))

    async def stop_youtube_live_transcription(self, session_id: str) -> models.LiveTranscriptionStopResponse:
        """Stop a YouTube LIVE transcription session; it ends within a few seconds."""
        return await self._call(_core.stop_youtube_live_transcription(session_id))

    async def stream_youtube_live_transcription_events(
        self,
        session_id: Optional[str] = None,
        *,
        after: Optional[int] = None,
        reconnect: bool = True,
    ) -> AsyncIterator[models.LiveTranscriptionEvent]:
        """Follow YouTube LIVE transcriptions as they happen: an async generator over the API's event stream.

        See :meth:`VidNavigatorClient.stream_youtube_live_transcription_events`.
        Closing the generator (``await events.aclose()``, or
        ``contextlib.aclosing``) closes the connection.
        """
        events = self._stream_live_events(_core.YOUTUBE_LIVE_EVENTS_PATH, _core.live_transcription_event,
                                          session_id, after, reconnect)
        try:
            async for event in events:
                yield event
        finally:
            await events.aclose()

    async def iter_youtube_live_transcription_segments(
        self,
        session_id: str,
        *,
        after_seq: int = 0,
        poll_interval: float = _core.LIVE_SEGMENTS_POLL_INTERVAL,
    ) -> AsyncIterator[models.LiveTranscriptSegment]:
        """Iterate over the final sentences of a YouTube session by polling, until the session is over.

        An async generator; see
        :meth:`VidNavigatorClient.iter_youtube_live_transcription_segments`.
        """
        segments = self._iter_live_items(self.get_youtube_live_transcription, "segments", session_id,
                                         after_seq, poll_interval)
        try:
            async for segment in segments:
                yield segment
        finally:
            await segments.aclose()

    # TikTok LIVE watch ------------------------------------------------------------
    async def start_tiktok_live_watch(
        self,
        room_id: Optional[str] = None,
        username: Optional[str] = None,
        url: Optional[str] = None,
        *,
        max_duration_minutes: Optional[int] = None,
        webhook_url: Optional[str] = None,
    ) -> models.LiveWatchStartResponse:
        """Start watching a TikTok LIVE room in real time: its scenes and on-screen text, as they happen.

        See :meth:`VidNavigatorClient.start_tiktok_live_watch`.
        """
        return await self._call(_core.start_tiktok_live_watch(
            room_id=room_id,
            username=username,
            url=url,
            max_duration_minutes=max_duration_minutes,
            webhook_url=webhook_url,
        ))

    async def list_tiktok_live_watches(self, status: str = "active") -> models.LiveWatchListResponse:
        """List your organization's TikTok LIVE watch sessions: ``"active"`` (default) or ``"all"``."""
        return await self._call(_core.list_tiktok_live_watches(status))

    async def get_tiktok_live_watch(
        self,
        session_id: str,
        after_seq: int = 0,
        limit: Optional[int] = None,
    ) -> models.LiveWatchResponse:
        """Get a LIVE watch session and the scenes after *after_seq*."""
        return await self._call(_core.get_tiktok_live_watch(session_id, after_seq=after_seq, limit=limit))

    async def stop_tiktok_live_watch(self, session_id: str) -> models.LiveWatchStopResponse:
        """Stop a LIVE watch session. See :meth:`VidNavigatorClient.stop_tiktok_live_watch`."""
        return await self._call(_core.stop_tiktok_live_watch(session_id))

    async def stream_tiktok_live_watch_events(
        self,
        session_id: Optional[str] = None,
        *,
        after: Optional[int] = None,
        reconnect: bool = True,
    ) -> AsyncIterator[models.LiveWatchEvent]:
        """Follow the LIVEs being watched as they happen: an async generator over the API's event stream.

        ``async for event in client.stream_tiktok_live_watch_events(session_id): ...``
        Same events, parameters and reconnection as
        :meth:`VidNavigatorClient.stream_tiktok_live_watch_events`.
        Closing the generator (``await events.aclose()``, or
        ``contextlib.aclosing``) closes the connection.
        """
        events = self._stream_live_events(_core.TIKTOK_LIVE_WATCH_EVENTS_PATH, _core.live_watch_event,
                                          session_id, after, reconnect)
        try:
            async for event in events:
                yield event
        finally:
            await events.aclose()  # closing this generator closes the connection at once

    async def iter_tiktok_live_watch_scenes(
        self,
        session_id: str,
        *,
        after_seq: int = 0,
        poll_interval: float = _core.LIVE_SCENES_POLL_INTERVAL,
    ) -> AsyncIterator[models.LiveScene]:
        """Iterate over the scenes of a session by polling, until the session is over.

        An async generator; see
        :meth:`VidNavigatorClient.iter_tiktok_live_watch_scenes`.
        """
        scenes = self._iter_live_items(self.get_tiktok_live_watch, "scenes", session_id,
                                       after_seq, poll_interval)
        try:
            async for scene in scenes:
                yield scene
        finally:
            await scenes.aclose()

    # YouTube LIVE watch -----------------------------------------------------------
    async def start_youtube_live_watch(
        self,
        *,
        video_id: Optional[str] = None,
        url: Optional[str] = None,
        channel: Optional[str] = None,
        max_duration_minutes: Optional[int] = None,
        webhook_url: Optional[str] = None,
    ) -> models.LiveWatchStartResponse:
        """Start watching a YouTube live in real time. Pass exactly one of the first three.

        See :meth:`VidNavigatorClient.start_youtube_live_watch`.
        """
        return await self._call(_core.start_youtube_live_watch(
            video_id=video_id,
            url=url,
            channel=channel,
            max_duration_minutes=max_duration_minutes,
            webhook_url=webhook_url,
        ))

    async def list_youtube_live_watches(self, status: str = "active") -> models.LiveWatchListResponse:
        """List your organization's YouTube LIVE watch sessions: ``"active"`` (default) or ``"all"``."""
        return await self._call(_core.list_youtube_live_watches(status))

    async def get_youtube_live_watch(
        self,
        session_id: str,
        after_seq: int = 0,
        limit: Optional[int] = None,
    ) -> models.LiveWatchResponse:
        """Get a YouTube LIVE watch session and the scenes after *after_seq*."""
        return await self._call(_core.get_youtube_live_watch(session_id, after_seq=after_seq, limit=limit))

    async def stop_youtube_live_watch(self, session_id: str) -> models.LiveWatchStopResponse:
        """Stop a YouTube LIVE watch session. See :meth:`VidNavigatorClient.stop_tiktok_live_watch`."""
        return await self._call(_core.stop_youtube_live_watch(session_id))

    async def stream_youtube_live_watch_events(
        self,
        session_id: Optional[str] = None,
        *,
        after: Optional[int] = None,
        reconnect: bool = True,
    ) -> AsyncIterator[models.LiveWatchEvent]:
        """Follow the YouTube lives being watched as they happen: an async generator over the API's event stream.

        See :meth:`VidNavigatorClient.stream_youtube_live_watch_events`.
        Closing the generator (``await events.aclose()``, or
        ``contextlib.aclosing``) closes the connection.
        """
        events = self._stream_live_events(_core.YOUTUBE_LIVE_WATCH_EVENTS_PATH, _core.live_watch_event,
                                          session_id, after, reconnect)
        try:
            async for event in events:
                yield event
        finally:
            await events.aclose()

    async def iter_youtube_live_watch_scenes(
        self,
        session_id: str,
        *,
        after_seq: int = 0,
        poll_interval: float = _core.LIVE_SCENES_POLL_INTERVAL,
    ) -> AsyncIterator[models.LiveScene]:
        """Iterate over the scenes of a YouTube session by polling, until the session is over.

        An async generator; see
        :meth:`VidNavigatorClient.iter_youtube_live_watch_scenes`.
        """
        scenes = self._iter_live_items(self.get_youtube_live_watch, "scenes", session_id,
                                       after_seq, poll_interval)
        try:
            async for scene in scenes:
                yield scene
        finally:
            await scenes.aclose()

    # LIVE transcription and LIVE watch, what both platforms share ------------------
    async def _stream_live_events(
        self,
        path: str,
        parse_event: Callable[[_core.ServerSentEvent], Any],
        session_id: Optional[str],
        after: Optional[int],
        reconnect: bool,
    ) -> AsyncIterator[Any]:
        """The event stream of *path* (a platform's), connected again whenever it is cut.

        *parse_event* gives its events their type: a transcription's or a watch's.
        """
        stream = _core.LiveEventStream(session_id, after=after, reconnect=reconnect, parse_event=parse_event)
        while True:
            params, headers = stream.request()
            try:
                async with self.http_client.stream(
                    "GET",
                    f"{self.base_url}{path}",
                    params=params,
                    headers={**self._headers, **headers},
                    timeout=self._live_events_timeout(),
                ) as response:
                    if not response.is_success:
                        await response.aread()
                        _core.decode_response(response, ok=False, reason_attr="reason_phrase")
                    stream.opened(response.status_code, response.headers.get("Content-Type"))
                    async for chunk in response.aiter_bytes():
                        for event in stream.feed(chunk):
                            yield event
                        if stream.finished:
                            return
            except httpx.HTTPError as exc:
                error = VidNavigatorError(f"Request failed: {exc}")
                if not stream.retries(error):
                    raise error from exc
            except VidNavigatorError as exc:
                if not stream.retries(exc):
                    raise
            if not reconnect:
                return
            await asyncio.sleep(stream.next_delay())

    async def _iter_live_items(
        self,
        get_page: Callable[..., Awaitable[Any]],
        kind: str,
        session_id: str,
        after_seq: int,
        poll_interval: float,
    ) -> AsyncIterator[Any]:
        """Every item after *after_seq*, read with *get_page* (a platform's), until the session is over.

        *kind* is the list to read in a page: ``"segments"`` (final sentences) or ``"scenes"``.
        """
        while True:
            page = await get_page(session_id, after_seq=after_seq, limit=_core.LIVE_ITEMS_PAGE)
            items = getattr(page.data, kind)
            for item in items:
                yield item
            after_seq, has_more, finished = _core.next_live_page(page, items, after_seq)
            if finished:
                return
            if not has_more:
                await asyncio.sleep(poll_interval)

    # Search -----------------------------------------------------------------------
    @overload
    async def search_youtube(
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
    async def search_youtube(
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
    async def search_youtube(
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

    async def search_youtube(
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

        Without ``analyze``, YouTube's own results, as :meth:`list_youtube_search`
        returns them. With ``analyze=True``, the same search with the same
        parameters, each video found then analysed and ranked; when credits
        run out mid-analysis, the videos found are returned with
        ``status == "partial"``. ``data.next_cursor`` gives the next results
        either way. See :meth:`VidNavigatorClient.search_youtube`.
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
            return await self._call(req)
        except PaymentRequiredError as exc:
            # Only the search with analysis returns the videos found before credits ran out.
            partial = _core.partial_youtube_search(exc) if analyze else None
            if partial is None:
                raise
            return partial

    async def list_youtube_search(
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

        The same call as :meth:`search_youtube` without ``analyze``. Pass
        ``data.next_cursor`` back as *cursor* for the next results. See
        :meth:`VidNavigatorClient.list_youtube_search`.
        """
        return await self._call(_core.list_youtube_search(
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

    async def list_youtube_live(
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

        Pass ``data.next_cursor`` back as *cursor* for the next broadcasts. See
        :meth:`VidNavigatorClient.list_youtube_live`.
        """
        return await self._call(_core.list_youtube_live(
            query=query,
            max_results=max_results,
            focus=focus,
            features=features,
            country=country,
            cursor=cursor,
            include_usage=include_usage,
        ))

    async def list_youtube_channel_videos(
        self,
        channel: Optional[str] = None,
        *,
        sort: Optional[str] = None,
        max_results: Optional[int] = None,
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.YouTubeChannelVideosResponse:
        """List the videos of a YouTube channel (its Videos tab), without AI, one page per call.

        Pass ``data.next_cursor`` back as *cursor* for the next videos. See
        :meth:`VidNavigatorClient.list_youtube_channel_videos`.
        """
        return await self._call(_core.list_youtube_channel_videos(
            channel=channel,
            sort=sort,
            max_results=max_results,
            cursor=cursor,
            include_usage=include_usage,
        ))

    async def get_youtube_live_info(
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

        See :meth:`VidNavigatorClient.get_youtube_live_info`.
        """
        return await self._call(_core.get_youtube_live_info(
            video_id=video_id,
            url=url,
            channel=channel,
            include_comments=include_comments,
            comments_limit=comments_limit,
            include_usage=include_usage,
        ))

    async def search_snapchat(
        self,
        *,
        query: str,
        country: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.SnapchatSearchResponse:
        """Search Snapchat by keyword, right away (no job, no AI).

        See :meth:`VidNavigatorClient.search_snapchat`.
        """
        return await self._call(_core.search_snapchat(
            query=query, country=country, include_usage=include_usage,
        ))

    async def get_snapchat_hashtag_videos(
        self,
        *,
        hashtag: str,
        include_usage: bool = False,
    ) -> models.SnapchatHashtagResponse:
        """Get the Spotlight videos of a Snapchat hashtag (about 30), right away, without AI.

        See :meth:`VidNavigatorClient.get_snapchat_hashtag_videos`.
        """
        return await self._call(_core.get_snapchat_hashtag_videos(
            hashtag=hashtag, include_usage=include_usage,
        ))

    async def get_snapchat_topic_videos(
        self,
        *,
        topic: str,
        include_usage: bool = False,
    ) -> models.SnapchatTopicResponse:
        """Get the Spotlight videos of a Snapchat topic (about 20 to 25) and its related topics, right away, without AI.

        See :meth:`VidNavigatorClient.get_snapchat_topic_videos`.
        """
        return await self._call(_core.get_snapchat_topic_videos(
            topic=topic, include_usage=include_usage,
        ))

    async def get_snapchat_trending_videos(
        self,
        *,
        country: Optional[str] = None,
        max_results: Optional[int] = None,
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.SnapchatTrendingResponse:
        """Get Snapchat's Spotlight feed for a country: the videos Snapchat recommends there now, right away, without AI.

        See :meth:`VidNavigatorClient.get_snapchat_trending_videos`.
        """
        return await self._call(_core.get_snapchat_trending_videos(
            country=country, max_results=max_results, cursor=cursor, include_usage=include_usage,
        ))

    async def get_snapchat_place_snaps(
        self,
        *,
        place: str,
        include_usage: bool = False,
    ) -> models.SnapchatPlaceResponse:
        """Get the latest public snaps posted at a place (a city, a district, a landmark), right away, without AI.

        See :meth:`VidNavigatorClient.get_snapchat_place_snaps`.
        """
        return await self._call(_core.get_snapchat_place_snaps(
            place=place, include_usage=include_usage,
        ))

    async def get_snapchat_profile(
        self,
        *,
        username: str,
        include_snaps: bool = False,
        include_usage: bool = False,
    ) -> models.SnapchatProfileResponse:
        """Get a public Snapchat profile (a creator, a public figure, a business), right away, without AI.

        See :meth:`VidNavigatorClient.get_snapchat_profile`.
        """
        return await self._call(_core.get_snapchat_profile(
            username=username, include_snaps=include_snaps, include_usage=include_usage,
        ))

    async def get_snapchat_video(
        self,
        *,
        url: str,
        include_usage: bool = False,
    ) -> models.SnapchatVideoResponse:
        """Get one Snapchat Spotlight video's details, right away, without AI.

        See :meth:`VidNavigatorClient.get_snapchat_video`.
        """
        return await self._call(_core.get_snapchat_video(
            url=url, include_usage=include_usage,
        ))

    async def search_facebook(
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

        See :meth:`VidNavigatorClient.search_facebook`.
        """
        return await self._call(_core.search_facebook(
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

    async def list_facebook_posts(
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

        See :meth:`VidNavigatorClient.list_facebook_posts`.
        """
        return await self._call(_core.list_facebook_posts(
            url=url,
            max_results=max_results,
            after_datetime=after_datetime,
            before_datetime=before_datetime,
            cursor=cursor,
            include_usage=include_usage,
        ))

    async def get_facebook_post(
        self,
        *,
        url: str,
        include_usage: bool = False,
    ) -> models.FacebookPostResponse:
        """Get one public Facebook post, with its counts at the time of the call, right away, without AI.

        See :meth:`VidNavigatorClient.get_facebook_post`.
        """
        return await self._call(_core.get_facebook_post(
            url=url, include_usage=include_usage,
        ))

    async def list_facebook_comments(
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

        See :meth:`VidNavigatorClient.list_facebook_comments`.
        """
        return await self._call(_core.list_facebook_comments(
            url=url,
            sort=sort,
            include_replies=include_replies,
            max_results=max_results,
            cursor=cursor,
            include_usage=include_usage,
        ))

    async def search_instagram(
        self,
        *,
        query: Optional[str] = None,
        mode: str = "popular",
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.InstagramSearchResponse:
        """List the popular Instagram reels of a keyword, right away (no job, no AI), one page per call.

        See :meth:`VidNavigatorClient.search_instagram`.
        """
        return await self._call(_core.search_instagram(
            query=query, mode=mode, cursor=cursor, include_usage=include_usage,
        ))

    async def get_instagram_profile(
        self,
        *,
        username: str,
        include_usage: bool = False,
    ) -> models.InstagramProfileResponse:
        """Get one Instagram profile, right away, without AI: name, bio, links, followers, picture and highlights.

        See :meth:`VidNavigatorClient.get_instagram_profile`.
        """
        return await self._call(_core.get_instagram_profile(
            username=username, include_usage=include_usage,
        ))

    async def list_instagram_posts(
        self,
        *,
        username: Optional[str] = None,
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.InstagramPostsResponse:
        """List the posts of a public Instagram profile, its pinned ones first, then the latest, without AI, 12 per call.

        See :meth:`VidNavigatorClient.list_instagram_posts`.
        """
        return await self._call(_core.list_instagram_posts(
            username=username, cursor=cursor, include_usage=include_usage,
        ))

    async def list_instagram_reels(
        self,
        *,
        username: Optional[str] = None,
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.InstagramReelsResponse:
        """List the reels of a public Instagram profile, the latest first, without AI, 12 per call.

        See :meth:`VidNavigatorClient.list_instagram_reels`.
        """
        return await self._call(_core.list_instagram_reels(
            username=username, cursor=cursor, include_usage=include_usage,
        ))

    async def get_instagram_post(
        self,
        *,
        url: str,
        include_usage: bool = False,
    ) -> models.InstagramPostResponse:
        """Get one public Instagram post or reel, right away, without AI.

        See :meth:`VidNavigatorClient.get_instagram_post`.
        """
        return await self._call(_core.get_instagram_post(
            url=url, include_usage=include_usage,
        ))

    async def list_instagram_comments(
        self,
        *,
        url: Optional[str] = None,
        cursor: Optional[str] = None,
        include_usage: bool = False,
    ) -> models.InstagramCommentsResponse:
        """List the comments of a public Instagram post or reel, in Instagram's order, without AI, up to 24 per call.

        See :meth:`VidNavigatorClient.list_instagram_comments`.
        """
        return await self._call(_core.list_instagram_comments(
            url=url, cursor=cursor, include_usage=include_usage,
        ))

    async def search_files(
        self,
        *,
        query: str,
        namespace_ids: Optional[List[str]] = None,
        include_usage: bool = False,
    ) -> models.FileSearchResponse:
        """Search the content of your uploaded files in natural language."""
        return await self._call(_core.search_files(
            query=query, namespace_ids=namespace_ids, include_usage=include_usage,
        ))

    # Namespaces -------------------------------------------------------------------
    async def get_namespaces(self) -> models.NamespaceListResponse:
        """List all namespaces for the authenticated user."""
        return await self._call(_core.get_namespaces())

    async def create_namespace(self, name: str) -> models.NamespaceResponse:
        """Create a new namespace."""
        return await self._call(_core.create_namespace(name))

    async def update_namespace(self, namespace_id: str, name: str) -> models.MessageResponse:
        """Rename a namespace."""
        return await self._call(_core.update_namespace(namespace_id, name))

    async def delete_namespace(self, namespace_id: str) -> models.MessageResponse:
        """Delete a namespace."""
        return await self._call(_core.delete_namespace(namespace_id))

    async def update_file_namespaces(
        self, file_id: str, namespace_ids: List[str],
    ) -> models.FileNamespacesResponse:
        """Replace namespace assignments for a file."""
        return await self._call(_core.update_file_namespaces(file_id, namespace_ids))

    # System -----------------------------------------------------------------------
    async def get_usage(self) -> models.UsageResponse:
        """Retrieve current API usage and storage information."""
        return await self._call(_core.get_usage())

    async def health_check(self) -> models.HealthResponse:
        return await self._call(_core.health_check())

    # Tweet analysis ---------------------------------------------------------------
    async def submit_tweet_statement(
        self,
        *,
        tweet_id: str,
        include_scenes: bool = False,
        webhook_url: Optional[str] = None,
    ) -> AsyncJob:
        """Start a tweet claim analysis job and return its handle immediately."""
        return await self._submit(_core.submit_tweet_statement(
            tweet_id=tweet_id,
            include_scenes=include_scenes,
            webhook_url=webhook_url,
        ))

    async def get_tweet_statement(
        self,
        *,
        tweet_id: str,
        include_usage: bool = False,
        include_scenes: bool = False,
        webhook_url: Optional[str] = None,
        timeout: Optional[float] = DEFAULT_JOB_TIMEOUT,
    ) -> models.TweetStatementResponse:
        """Analyze the claim made in an X/Twitter tweet and wait for the result.

        ``include_scenes=True`` also reads what the post's video and the quoted
        post's video show. See :meth:`VidNavigatorClient.get_tweet_statement`.
        """
        job = await self.submit_tweet_statement(
            tweet_id=tweet_id,
            include_scenes=include_scenes,
            webhook_url=webhook_url,
        )
        return await job.result(timeout=timeout, include_usage=include_usage)

    # Convenience ------------------------------------------------------------------
    async def aclose(self) -> None:
        """Close the HTTP client, unless it was passed in by the caller."""
        if self._owns_http_client:
            await self.http_client.aclose()

    async def __aenter__(self) -> "AsyncVidNavigatorClient":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.aclose()
