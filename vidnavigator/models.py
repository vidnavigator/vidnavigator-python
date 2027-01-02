"""Typed Pydantic models that mirror VidNavigator API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field

from .exceptions import VidNavigatorError, error_from_response

try:
    from pydantic import field_validator as _field_validator

    def _pre_validator(*fields):
        return _field_validator(*fields, mode="before")
except ImportError:
    from pydantic import validator

    def _pre_validator(*fields):
        return validator(*fields, pre=True)

try:
    from pydantic import model_validator as _model_validator

    def _pre_model_validator():
        return _model_validator(mode="before")
except ImportError:
    from pydantic import root_validator

    def _pre_model_validator():
        return root_validator(pre=True, allow_reuse=True)

# ---------------------------------------------------------------------------
# Core data models (mirror `components.schemas`)
# ---------------------------------------------------------------------------


class TranscriptSegment(BaseModel):
    text: str
    start: float
    end: float
    # Only on transcripts asked with ``include_speakers`` (transcriptions, watched videos, uploaded
    # files), and on the files uploaded from the web app: a label (``A``, ``B``...) that tells the
    # voices of the video or the file apart. It does not identify a person.
    speaker: Optional[str] = None


class VideoCarouselInfo(BaseModel):
    total_items: Optional[int] = Field(None, alias="total_items")
    video_count: Optional[int] = Field(None, alias="video_count")
    image_count: Optional[int] = Field(None, alias="image_count")
    selected_index: Optional[int] = Field(None, alias="selected_index")


class VideoInfo(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    thumbnail: Optional[str] = None
    url: Optional[str] = None
    channel: Optional[str] = None
    channel_url: Optional[str] = Field(None, alias="channel_url")
    duration: Optional[float] = None
    views: Optional[int] = None
    likes: Optional[int] = None
    published_date: Optional[str] = Field(None, alias="published_date")
    keywords: Optional[List[str]] = None
    category: Optional[str] = None
    available_languages: Optional[List[str]] = Field(None, alias="available_languages")
    selected_language: Optional[str] = Field(None, alias="selected_language")
    carousel_info: Optional[VideoCarouselInfo] = Field(None, alias="carousel_info")


class NamespaceRef(BaseModel):
    """Resolved namespace reference returned alongside file objects."""

    id: Optional[str] = None
    name: Optional[str] = None


class ScenesError(BaseModel):
    """Why the scenes asked for are not there (e.g. ``frames_not_available``: the file or video has no picture to read)."""

    error: Optional[str] = None
    message: Optional[str] = None


class FileInfo(BaseModel):
    id: Optional[str] = None
    name: Optional[str] = None
    size: Optional[int] = None
    type: Optional[str] = None
    duration: Optional[float] = None
    status: Optional[str] = None
    created_at: Optional[str] = Field(None, alias="created_at")
    updated_at: Optional[str] = Field(None, alias="updated_at")
    original_file_date: Optional[str] = Field(None, alias="original_file_date")
    has_transcript: Optional[bool] = Field(None, alias="has_transcript")
    error_message: Optional[str] = Field(None, alias="error_message")
    # The link the file was given as (``source_url`` of ``upload_file``). None for a file that was uploaded.
    source_url: Optional[str] = Field(None, alias="source_url")
    namespace_ids: Optional[List[str]] = Field(None, alias="namespace_ids")
    namespaces: Optional[List[NamespaceRef]] = None
    # Where the scene analysis of the file stands: "none" (never asked for),
    # "processing", "completed" (the scenes are returned by get_file) or
    # "failed" (scenes_error says why).
    scenes_status: Optional[str] = Field(None, alias="scenes_status")
    # Frames read to produce the scenes; present when scenes_status is "completed".
    frames_analyzed: Optional[int] = Field(None, alias="frames_analyzed")
    scenes_error: Optional[ScenesError] = Field(None, alias="scenes_error")


class PersonPlaceSubject(BaseModel):
    name: Optional[str] = None
    context: Optional[str] = None
    description: Optional[str] = None
    importance: Optional[str] = None

    @classmethod
    def _coerce(cls, v: Any) -> "PersonPlaceSubject":
        """Accept a plain string as a shorthand for ``{"name": value}``."""
        if isinstance(v, str):
            return cls(name=v)
        return v  # type: ignore[return-value]


KeySubjectItem = Union[PersonPlaceSubject, str]


def _coerce_person_place_list(
    values: Optional[List[Any]],
) -> Optional[List[PersonPlaceSubject]]:
    """Coerce plain strings to PersonPlaceSubject in people/places/key_subjects lists."""
    if values is None:
        return None
    return [
        PersonPlaceSubject(name=v) if isinstance(v, str) else v
        for v in values
    ]


class FileSearchResult(BaseModel):
    id: Optional[str] = None
    name: Optional[str] = None
    duration: Optional[float] = None
    size: Optional[int] = None
    type: Optional[str] = None
    status: Optional[str] = None
    created_at: Optional[str] = Field(None, alias="created_at")
    updated_at: Optional[str] = Field(None, alias="updated_at")
    original_file_date: Optional[str] = Field(None, alias="original_file_date")
    file_url: Optional[str] = Field(None, alias="file_url")
    namespace_ids: Optional[List[str]] = Field(None, alias="namespace_ids")
    namespaces: Optional[List[NamespaceRef]] = None
    relevance_score: Optional[float] = Field(None, alias="relevance_score")
    timestamps: Optional[List[float]] = Field(None, alias="timestamps")
    relevant_text: Optional[str] = Field(None, alias="relevant_text")
    query_answer: Optional[str] = Field(None, alias="query_answer")
    transcript_summary: Optional[str] = Field(None, alias="transcript_summary")
    people: Optional[List[Any]] = None
    places: Optional[List[Any]] = None
    key_subjects: Optional[List[Any]] = Field(None, alias="key_subjects")

    @_pre_validator("people", "places", "key_subjects")
    @classmethod
    def _coerce_lists(cls, v):
        return _coerce_person_place_list(v)


class CarouselInfo(BaseModel):
    total_items: Optional[int] = Field(None, alias="total_items")
    video_count: Optional[int] = Field(None, alias="video_count")
    image_count: Optional[int] = Field(None, alias="image_count")
    transcribed_count: Optional[int] = Field(None, alias="transcribed_count")
    total_duration: Optional[float] = Field(None, alias="total_duration")


TranscriptOutput = Union[List[TranscriptSegment], str]


class WatchTranscriptError(BaseModel):
    """Why a transcript is empty or missing (e.g. ``transcript_not_available``)."""

    error: Optional[str] = None
    message: Optional[str] = None


class SpeakersError(BaseModel):
    """Why a transcript asked with ``include_speakers`` has no ``speaker`` labels (``speakers_not_available``)."""

    error: Optional[str] = None
    message: Optional[str] = None


class TranscriptTranslation(BaseModel):
    """A transcript in the language asked with ``translate_to``."""

    language: Optional[str] = None
    # The main language of the video, ``None`` when it could not be told. When it is the language
    # asked, ``transcript`` holds the words of the video as they are.
    source_language: Optional[str] = Field(None, alias="source_language")
    # One segment for each segment of the original, with the same times and ``speaker``, or one
    # text with ``transcript_text=True``.
    transcript: Optional[TranscriptOutput] = None


class TranslationError(BaseModel):
    """Why a transcript asked with ``translate_to`` has no ``translation``.

    ``translation_not_available`` (it could not be translated this time) or
    ``insufficient_credits``.
    """

    error: Optional[str] = None
    message: Optional[str] = None


class CarouselVideoResult(BaseModel):
    index: Optional[int] = None
    status: Optional[str] = None
    video_info: Optional[VideoInfo] = Field(None, alias="video_info")
    transcript: Optional[TranscriptOutput] = None
    # Set when ``transcript`` is empty: the video has no sound, or nothing is said in it.
    transcript_error: Optional[WatchTranscriptError] = Field(None, alias="transcript_error")
    # Only with ``include_speakers``, when the speakers of this video could not be told apart:
    # ``transcript`` then comes without ``speaker`` labels.
    speakers_error: Optional[SpeakersError] = Field(None, alias="speakers_error")
    # Only with ``translate_to``: the transcript in that language or, when it could not be translated, why.
    translation: Optional[TranscriptTranslation] = None
    translation_error: Optional[TranslationError] = Field(None, alias="translation_error")
    error: Optional[str] = None
    message: Optional[str] = None


def _parse_nested(model_cls: Any, raw: Any) -> Any:
    """Pydantic v1/v2-compatible model parsing for use inside validators."""
    if hasattr(model_cls, "model_validate"):
        return model_cls.model_validate(raw)
    return model_cls.parse_obj(raw)


def _normalize_date(v: Any) -> Optional[str]:
    """Accept plain ISO strings or MongoDB ``{"$date": "..."}`` objects."""
    if v is None:
        return None
    if isinstance(v, dict) and "$date" in v:
        return v["$date"]
    return str(v)


def _coerce_optional_int(v: Any) -> Optional[int]:
    """Normalize API integer fields that may arrive as numeric strings."""
    if v is None:
        return None
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v)
    if isinstance(v, str):
        stripped = v.strip().replace(",", "")
        if not stripped:
            return None
        return int(float(stripped))
    return v  # type: ignore[return-value]


class Namespace(BaseModel):
    """API may return Mongo-style ``_id``; it is exposed as *mongo_id*."""

    id: Optional[str] = None
    mongo_id: Optional[str] = Field(None, alias="_id")
    user_id: Optional[str] = Field(None, alias="user_id")
    name: Optional[str] = None
    created_at: Optional[str] = Field(None, alias="created_at")
    updated_at: Optional[str] = Field(None, alias="updated_at")

    @_pre_validator("created_at", "updated_at")
    @classmethod
    def _normalize_dates(cls, v):
        return _normalize_date(v)


class UsageTokens(BaseModel):
    """LLM token tally reported on the ``analysis_request`` charge entry."""

    prompt_tokens: Optional[int] = Field(None, alias="prompt_tokens")
    completion_tokens: Optional[int] = Field(None, alias="completion_tokens")
    total_tokens: Optional[int] = Field(None, alias="total_tokens")


class UsageCharge(BaseModel):
    """A single consolidated meter charge within a :class:`UsageBlock`."""

    service_type: Optional[str] = Field(None, alias="service_type")
    quantity: Optional[float] = None
    credits: Optional[float] = None
    waived: Optional[bool] = None
    credits_saved: Optional[float] = Field(None, alias="credits_saved")
    tokens: Optional[UsageTokens] = None


class UsageWaived(BaseModel):
    credits_saved: Optional[float] = Field(None, alias="credits_saved")


class UsageBlock(BaseModel):
    """Per-call usage disclosure returned when ``include_usage=true``.

    Lists every meter that fired (``charges``) and the net credits deducted.
    For AI endpoints (``/extract``, ``/extract/file``, ``/youtube/search``
    with ``analyze``) the ``analysis_request`` charge carries the request's
    token counts as a nested :class:`UsageTokens`: read them with
    :attr:`analysis_tokens`.
    """

    charges: Optional[List[UsageCharge]] = None
    total_credits: Optional[float] = Field(None, alias="total_credits")
    # Credits left on the account (monthly + purchased) after this request's charges.
    # Absent (None) on plans without a credit limit.
    credits_remaining_after: Optional[float] = Field(None, alias="credits_remaining_after")
    waived: Optional[UsageWaived] = None

    @property
    def analysis_tokens(self) -> Optional[UsageTokens]:
        """Return LLM token counts from the ``analysis_request`` charge, if any."""
        for charge in self.charges or []:
            if charge.service_type == "analysis_request" and charge.tokens is not None:
                return charge.tokens
        return None

    def charge_for(self, service_type: str) -> Optional[UsageCharge]:
        """Return the consolidated charge entry for a given meter, if present."""
        for charge in self.charges or []:
            if charge.service_type == service_type:
                return charge
        return None


# ---------------------------------------------------------------------------
# YouTube lists, without AI (/youtube/search with analyze=false, /youtube/live/search, /youtube/channel)
# ---------------------------------------------------------------------------


class YouTubeListedVideo(BaseModel):
    """A video as YouTube lists it, in search results or on a channel's page: no AI analysis, no transcript.

    Fields YouTube does not show for a video are ``None``.
    """

    id: str
    title: Optional[str] = None
    url: str
    thumbnail: Optional[str] = None
    # The excerpt of the description YouTube shows in search results. Search results only.
    description: Optional[str] = None
    # Length in seconds. None for a Short found by a search, a live broadcast and an upcoming one.
    duration: Optional[int] = None
    # As YouTube displays it: exact below 1,000, rounded above ("3.8M views" gives 3800000).
    # None for a live broadcast and an upcoming one.
    views: Optional[int] = None
    # For a live broadcast: the people watching now.
    live_viewers: Optional[int] = Field(None, alias="live_viewers")
    # When the video was published, as YouTube writes it, in English and relative to now:
    # "3 days ago", "Streamed 2 hours ago". With ``analyze=True``, ``published_date`` gives the
    # exact day; so does ``get_transcript``.
    published_text: Optional[str] = Field(None, alias="published_text")
    # When the video was published, estimated from ``published_text`` at the time of the answer
    # (ISO 8601, UTC, to the minute, e.g. "2026-12-17T21:14:00Z"): off by up to one unit of that
    # text, an hour for "3 hours ago", a year for "2 years ago". None when YouTube writes no age
    # (a live broadcast, an upcoming one).
    published_at: Optional[str] = Field(None, alias="published_at")
    # Channel name. None for a Short found by a search.
    channel: Optional[str] = None
    channel_id: Optional[str] = Field(None, alias="channel_id")
    channel_url: Optional[str] = Field(None, alias="channel_url")
    # A Short (vertical video of at most 3 minutes).
    is_short: bool = Field(False, alias="is_short")
    # Broadcasting live now.
    is_live: bool = Field(False, alias="is_live")
    # A scheduled live broadcast or premiere that has not started.
    is_upcoming: bool = Field(False, alias="is_upcoming")

    @_pre_validator("duration", "views", "live_viewers")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class YouTubeAnalyzedVideo(YouTubeListedVideo):
    """A video of ``search_youtube(..., analyze=True)``: the video as YouTube lists it
    (every field of :class:`YouTubeListedVideo`), with what its own page gives and the
    analysis of what it says against the query.

    ``duration`` and ``views`` are the video's own, exact. In partial results (credits
    ran out mid-analysis), a video not analysed yet has its listed fields only: the
    fields below are ``None``.
    """

    likes: Optional[int] = None
    # The day the video was published, as its page gives it: "2026-12-17".
    published_date: Optional[str] = Field(None, alias="published_date")
    # How well the video answers the query, from 0 to 1.
    relevance_score: Optional[float] = Field(None, alias="relevance_score")
    # What the video says, in a few sentences.
    transcript_summary: Optional[str] = Field(None, alias="transcript_summary")
    # The people and places mentioned, by name, and the main subjects, in a few words each.
    people: Optional[List[str]] = None
    places: Optional[List[str]] = None
    key_subjects: Optional[List[str]] = Field(None, alias="key_subjects")
    # Where the best moment for the query starts, in seconds, and what is said there.
    timestamp: Optional[float] = None
    relevant_text: Optional[str] = Field(None, alias="relevant_text")
    # How the video answers the query.
    query_relevance: Optional[str] = Field(None, alias="query_relevance")

    @_pre_validator("likes")
    @classmethod
    def _coerce_likes(cls, v):
        return _coerce_optional_int(v)


class YouTubeChannel(BaseModel):
    """A YouTube channel, as its page shows it."""

    id: str
    title: Optional[str] = None
    # e.g. "@FRANCE24"
    handle: Optional[str] = None
    url: Optional[str] = None
    # The channel's avatar.
    thumbnail: Optional[str] = None
    # As YouTube displays them, rounded above 1,000 ("8.8M subscribers" gives 8800000).
    subscriber_count: Optional[int] = Field(None, alias="subscriber_count")
    video_count: Optional[int] = Field(None, alias="video_count")

    @_pre_validator("subscriber_count", "video_count")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


# ---------------------------------------------------------------------------
# One YouTube live (/youtube/live/info)
# ---------------------------------------------------------------------------


class YouTubeLive(BaseModel):
    """A YouTube live, as its watch page shows it (``get_youtube_live_info``).

    Fields YouTube does not show for the live are ``None``.
    """

    # YouTube video ID of the live.
    id: str
    url: str
    title: Optional[str] = None
    # The live's description, in full.
    description: Optional[str] = None
    thumbnail: Optional[str] = None
    # "live": on air now. "upcoming": scheduled, not started yet. "ended": the broadcast is over
    # (its video stays online).
    status: str
    # On air now (``status == "live"``).
    is_live: bool = Field(False, alias="is_live")
    # People watching now, as YouTube counts them. Only while the live is on air.
    viewers: Optional[int] = None
    # Total views of a live that has ended. None while it is on air or scheduled.
    views: Optional[int] = None
    # None when the channel hides its likes.
    likes: Optional[int] = None
    # YouTube's own date line, in English: "Started streaming 5 hours ago", "Scheduled for
    # Dec 10, 2026", "Streamed live on Dec 7, 2026". The exact start time is not given.
    date_text: Optional[str] = Field(None, alias="date_text")
    # Channel name.
    channel: Optional[str] = None
    channel_id: Optional[str] = Field(None, alias="channel_id")
    channel_url: Optional[str] = Field(None, alias="channel_url")
    # As YouTube displays it, rounded above 1,000 ("59.1K subscribers" gives 59100).
    # None when the channel hides it.
    channel_subscribers: Optional[int] = Field(None, alias="channel_subscribers")
    # The channel has YouTube's verified badge.
    channel_verified: bool = Field(False, alias="channel_verified")
    # The live chat is open. False when the channel turned it off, and for a live that has ended.
    chat_enabled: bool = Field(False, alias="chat_enabled")

    @_pre_validator("viewers", "views", "likes", "channel_subscribers")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class YouTubeLiveComment(BaseModel):
    """A message posted in a YouTube live's chat."""

    id: Optional[str] = None
    # The author's name as the chat shows it, usually their @handle.
    author: Optional[str] = None
    # The author's channel ID.
    author_channel_id: Optional[str] = Field(None, alias="author_channel_id")
    # Emoji are written as themselves, a channel's own emoji as its shortcut (":_name:"). For a
    # Super Sticker, the sticker's description; for a membership message, the member's message,
    # or YouTube's welcome line.
    text: Optional[str] = None
    created_at: Optional[datetime] = Field(None, alias="created_at")
    # "text": a chat message. "super_chat" and "super_sticker": paid messages. "membership": a new
    # member or a membership milestone.
    type: Optional[str] = None
    # What a Super Chat or Super Sticker paid, as YouTube writes it, with its currency ("$5.00").
    # None for the other messages.
    amount: Optional[str] = None
    # The author's badges in this chat: "owner", "moderator", "member", "verified".
    badges: List[str] = Field(default_factory=list)

    @_pre_validator("badges")
    @classmethod
    def _badges_list(cls, v):
        return [] if v is None else v


class YouTubeLivePinnedComment(BaseModel):
    """The message pinned at the top of a YouTube live's chat."""

    author: Optional[str] = None
    text: Optional[str] = None


# ---------------------------------------------------------------------------
# Snapchat (/snapchat/*)
# ---------------------------------------------------------------------------


class SnapchatVideo(BaseModel):
    """A Snapchat Spotlight video as Snapchat lists it: no AI analysis, no transcription.

    A field Snapchat does not give for a video is ``None`` (``hashtags``, ``keywords`` and
    ``blocked_countries`` are empty lists).
    """

    # Spotlight ID.
    id: str
    url: str
    # Snapchat writes most titles itself, from what the video shows.
    title: Optional[str] = None
    # Snapchat's description of the video, written from what the video shows.
    description: Optional[str] = None
    # The creator's own caption, when there is one.
    caption: Optional[str] = None
    thumbnail: Optional[str] = None
    # Address of the video file (MP4). Use it soon after the call, as Snapchat may change it.
    video_url: Optional[str] = Field(None, alias="video_url")
    # Length in seconds.
    duration: Optional[int] = None
    # When the video was posted.
    published_at: Optional[datetime] = Field(None, alias="published_at")
    views: Optional[int] = None
    likes: Optional[int] = None
    comments: Optional[int] = None
    shares: Optional[int] = None
    # The creator's username and display name.
    creator: Optional[str] = None
    creator_name: Optional[str] = Field(None, alias="creator_name")
    creator_url: Optional[str] = Field(None, alias="creator_url")
    # Hashtags of the caption or the title, without the "#".
    hashtags: List[str] = Field(default_factory=list)
    # Snapchat's keywords for the video: topics and hashtags.
    keywords: List[str] = Field(default_factory=list)
    # Countries where Snapchat does not show the video (ISO 3166-1 alpha-2 codes).
    blocked_countries: List[str] = Field(default_factory=list)
    # Address of the WebVTT transcript Snapchat made of the video, for the few videos that have one.
    transcript_url: Optional[str] = Field(None, alias="transcript_url")
    width: Optional[int] = None
    height: Optional[int] = None

    @_pre_validator("duration", "views", "likes", "comments", "shares", "width", "height")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)

    @_pre_validator("hashtags", "keywords", "blocked_countries")
    @classmethod
    def _lists(cls, v):
        return [] if v is None else v


class SnapchatProfileResult(BaseModel):
    """A public profile found by a Snapchat search."""

    username: str
    display_name: Optional[str] = Field(None, alias="display_name")
    # The profile's bio.
    description: Optional[str] = None
    url: str
    # Profile picture.
    thumbnail: Optional[str] = None
    subscriber_count: Optional[int] = Field(None, alias="subscriber_count")
    # Snapchat marks the account as official.
    is_official: Optional[bool] = Field(None, alias="is_official")
    # The profile has a story to watch now.
    has_story: Optional[bool] = Field(None, alias="has_story")

    @_pre_validator("subscriber_count")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class SnapchatPlace(BaseModel):
    """A place on Snapchat: a city, a region, a district, a landmark, a venue.

    A search gives its ``id``, ``name``, ``address`` and ``url``; ``get_snapchat_place_snaps`` gives all its fields.
    """

    id: str
    name: Optional[str] = None
    category: Optional[str] = None
    address: Optional[str] = None
    locality: Optional[str] = None
    region: Optional[str] = None
    country: Optional[str] = None
    # The place's own position (its center).
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    url: Optional[str] = None


class SnapchatPlaceSnap(BaseModel):
    """A public snap posted at a place. Snapchat gives no position for a snap, only the place's."""

    id: str
    # A Spotlight video: it has a ``url``, for ``get_snapchat_video``.
    is_spotlight: bool = Field(False, alias="is_spotlight")
    # The Spotlight's page. Spotlights only.
    url: Optional[str] = None
    thumbnail: Optional[str] = None
    # Address of the video file (MP4).
    video_url: Optional[str] = Field(None, alias="video_url")
    published_at: Optional[datetime] = Field(None, alias="published_at")
    # The username and display name of who posted it.
    creator: Optional[str] = None
    creator_name: Optional[str] = Field(None, alias="creator_name")
    creator_url: Optional[str] = Field(None, alias="creator_url")


class SnapchatRelatedAccount(BaseModel):
    """A profile Snapchat shows as related to another."""

    username: Optional[str] = None
    display_name: Optional[str] = Field(None, alias="display_name")
    url: Optional[str] = None


class SnapchatProfile(BaseModel):
    """A public Snapchat profile, as its page shows it."""

    username: str
    display_name: Optional[str] = Field(None, alias="display_name")
    bio: Optional[str] = None
    website: Optional[str] = None
    # The location written on the profile by its owner.
    address: Optional[str] = None
    profile_picture: Optional[str] = Field(None, alias="profile_picture")
    # The profile's cover image.
    hero_image: Optional[str] = Field(None, alias="hero_image")
    # "star" for a Snap Star.
    badge: Optional[str] = None
    subscriber_count: Optional[int] = Field(None, alias="subscriber_count")
    url: str
    # The profile has a story to watch now (``data.story``).
    has_story: Optional[bool] = Field(None, alias="has_story")
    # Profiles Snapchat shows as related.
    related_accounts: List[SnapchatRelatedAccount] = Field(default_factory=list)

    @_pre_validator("subscriber_count")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)

    @_pre_validator("related_accounts")
    @classmethod
    def _lists(cls, v):
        return [] if v is None else v


class SnapchatSnap(BaseModel):
    """One snap of a story or a highlight."""

    id: str
    # "video" or "image".
    type: Optional[str] = None
    # Address of the video file or the image.
    media_url: str = Field(..., alias="media_url")
    # How long an image is shown, in milliseconds.
    duration_ms: Optional[int] = Field(None, alias="duration_ms")


class SnapchatStory(BaseModel):
    """A profile's current story, or one of its highlights (a story the creator saved on the profile)."""

    id: str
    # The highlight's title, when it has one.
    title: Optional[str] = None
    url: Optional[str] = None
    thumbnail: Optional[str] = None
    # When its latest snap was posted.
    published_at: Optional[datetime] = Field(None, alias="published_at")
    snap_count: Optional[int] = Field(None, alias="snap_count")
    # The snaps, oldest first. With ``include_snaps=True`` only.
    snaps: Optional[List[SnapchatSnap]] = None


# ---------------------------------------------------------------------------
# Facebook (/facebook/*)
# ---------------------------------------------------------------------------


class FacebookAuthor(BaseModel):
    """The page or person who wrote a post or a comment. A field Facebook does not give is ``None``."""

    # Facebook's ID. For a person it can be an ID that starts with "pfbid" instead of a number.
    id: Optional[str] = None
    name: Optional[str] = None
    url: Optional[str] = None
    # Link to the profile picture. It stops working after a while: use it soon after the call.
    avatar_url: Optional[str] = Field(None, alias="avatar_url")


class FacebookGroup(BaseModel):
    """The group a post was published in."""

    id: Optional[str] = None
    name: Optional[str] = None
    url: Optional[str] = None


class FacebookReactions(BaseModel):
    """Reactions by type, for the types Facebook details: the most frequent ones. The others are ``None``."""

    like: Optional[int] = None
    love: Optional[int] = None
    care: Optional[int] = None
    haha: Optional[int] = None
    wow: Optional[int] = None
    sad: Optional[int] = None
    angry: Optional[int] = None

    @_pre_validator("like", "love", "care", "haha", "wow", "sad", "angry")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class FacebookAttachment(BaseModel):
    """A photo, a video or a link of a post or a comment.

    A field that does not apply, or that Facebook does not give, is ``None``.
    """

    # "photo", "video" or "link".
    type: str
    # Facebook's ID of the photo or video; None for a link.
    id: Optional[str] = None
    # Address of the photo or video on Facebook, or the address a link leads to.
    url: Optional[str] = None
    # Link to the photo, or to the picture of the video. It stops working after a while: use it soon after the call.
    image_url: Optional[str] = Field(None, alias="image_url")
    # Link to the video file (MP4). It stops working after a while too.
    video_url: Optional[str] = Field(None, alias="video_url")
    # Length of the video in seconds.
    duration: Optional[float] = None
    # For a photo, the description Facebook gives of it; for a link, its title.
    description: Optional[str] = None


class FacebookSharedPost(BaseModel):
    """The post that a post shares."""

    id: Optional[str] = None
    url: Optional[str] = None
    text: str = ""
    published_at: Optional[datetime] = Field(None, alias="published_at")
    author: Optional[FacebookAuthor] = None
    attachments: List[FacebookAttachment] = Field(default_factory=list)

    @_pre_validator("attachments")
    @classmethod
    def _lists(cls, v):
        return [] if v is None else v


class FacebookPost(BaseModel):
    """A public Facebook post: no AI analysis, no transcription.

    A field Facebook does not give is ``None``. ``text``, ``reactions`` and ``attachments`` are always there.
    """

    # Facebook's ID of the post.
    id: str
    url: Optional[str] = None
    # Empty for a post without text.
    text: str = ""
    # When the post was published (UTC).
    published_at: Optional[datetime] = Field(None, alias="published_at")
    author: Optional[FacebookAuthor] = None
    # None for a post outside a group.
    group: Optional[FacebookGroup] = None
    # Number of views, for a video.
    views: Optional[int] = None
    # Number of reactions of all types, the number Facebook shows. ``reactions`` gives each type.
    likes: Optional[int] = None
    comments: Optional[int] = None
    shares: Optional[int] = None
    reactions: FacebookReactions = Field(default_factory=FacebookReactions)
    # Photos, videos and links of the post.
    attachments: List[FacebookAttachment] = Field(default_factory=list)
    # The post this one shares; None when it shares none.
    shared_post: Optional[FacebookSharedPost] = Field(None, alias="shared_post")

    @_pre_validator("views", "likes", "comments", "shares")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)

    @_pre_validator("attachments")
    @classmethod
    def _lists(cls, v):
        return [] if v is None else v


class FacebookComment(BaseModel):
    """A comment on a public Facebook post, or a reply to one. A field Facebook does not give is ``None``."""

    # Facebook's ID of the comment.
    id: str
    url: Optional[str] = None
    # Empty for a picture alone.
    text: str = ""
    # When the comment was published (UTC).
    published_at: Optional[datetime] = Field(None, alias="published_at")
    # Language of the text, as Facebook recognizes it (ISO 639-1).
    language: Optional[str] = None
    author: Optional[FacebookAuthor] = None
    # Number of reactions of all types, the number Facebook shows. ``reactions`` gives each type.
    likes: int = 0
    reactions: FacebookReactions = Field(default_factory=FacebookReactions)
    # Number of replies to this comment.
    replies: int = 0
    # 0 for a comment, 1 or more for a reply.
    depth: int = 0
    # ID of the comment this reply answers; None for a comment.
    parent_id: Optional[str] = Field(None, alias="parent_id")
    # Pictures and videos of the comment.
    attachments: List[FacebookAttachment] = Field(default_factory=list)

    @_pre_validator("attachments")
    @classmethod
    def _lists(cls, v):
        return [] if v is None else v


class FacebookSource(BaseModel):
    """The page, profile or group the posts of ``list_facebook_posts`` come from."""

    # "page" (a page or a profile) or "group".
    type: str
    # Facebook's numeric ID.
    id: str
    name: Optional[str] = None
    url: str


class FacebookCommentedPost(BaseModel):
    """The post whose comments ``list_facebook_comments`` lists."""

    id: str
    url: Optional[str] = None
    # Number of comments Facebook shows on the post, replies included. It counts comments it does not
    # show to everyone: a whole list can hold fewer.
    comments: Optional[int] = None

    @_pre_validator("comments")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


# ---------------------------------------------------------------------------
# Instagram: objects as Instagram gives them (no AI analysis, no transcription)
# ---------------------------------------------------------------------------


class InstagramLink(BaseModel):
    """A link of the bio of an Instagram profile."""

    # None when its owner gave it no title.
    title: Optional[str] = None
    url: Optional[str] = None


class InstagramHighlight(BaseModel):
    """Stories kept on an Instagram profile."""

    id: Optional[str] = None
    title: Optional[str] = None
    url: Optional[str] = None
    thumbnail: Optional[str] = None


class InstagramProfile(BaseModel):
    """An Instagram profile. A field Instagram does not give for a profile is ``None``."""

    # Instagram's numeric ID of the profile. It stays the same when the username changes.
    id: Optional[str] = None
    username: str
    url: str
    display_name: Optional[str] = Field(None, alias="display_name")
    bio: Optional[str] = None
    # The links of the bio.
    links: List[InstagramLink] = Field(default_factory=list)
    followers: Optional[int] = None
    # Number of profiles it follows.
    following: Optional[int] = None
    # Instagram shows the verified badge.
    verified: Optional[bool] = None
    # True: its posts and reels cannot be listed.
    private: Optional[bool] = None
    # It stops working after a while: use it soon after the call.
    profile_picture: Optional[str] = Field(None, alias="profile_picture")
    # The stories kept on the profile.
    highlights: List[InstagramHighlight] = Field(default_factory=list)

    @_pre_validator("followers", "following")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)

    @_pre_validator("links", "highlights")
    @classmethod
    def _lists(cls, v):
        return [] if v is None else v


class InstagramMedia(BaseModel):
    """A photo or a video of an Instagram carousel."""

    # "photo" or "video".
    type: Optional[str] = None
    # The photo, or the cover of the video. It stops working after a while, like ``video_url``.
    thumbnail: Optional[str] = None
    # Address of the video file (MP4).
    video_url: Optional[str] = Field(None, alias="video_url")
    # Length of the video in seconds.
    duration: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None

    @_pre_validator("duration", "width", "height")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class InstagramPost(BaseModel):
    """A public Instagram post or reel: no AI analysis, no transcription.

    Instagram's lists do not all hold the same details: a field it does not give for a post is
    ``None`` (``hashtags`` and ``media`` are empty lists).
    """

    # Instagram's numeric ID of the post.
    id: Optional[str] = None
    # The post's ID in its URL.
    shortcode: str
    url: str
    # "reel", "video" (a video that is not a reel), "photo" or "carousel" (several photos or videos).
    type: str
    caption: Optional[str] = None
    # Hashtags of the caption, without the "#".
    hashtags: List[str] = Field(default_factory=list)
    # The picture of the post, or the cover of its video. It stops working after a while, like ``video_url``.
    thumbnail: Optional[str] = None
    # Address of the video file (MP4), for a reel or a video.
    video_url: Optional[str] = Field(None, alias="video_url")
    # Length of the video in seconds.
    duration: Optional[int] = None
    # Number of photos and videos of a carousel.
    media_count: Optional[int] = Field(None, alias="media_count")
    # The photos and videos of a carousel, in order. Only from ``get_instagram_post``.
    media: List[InstagramMedia] = Field(default_factory=list)
    # When the post was published. Not in the lists of a profile, which have ``published_at_estimated``.
    published_at: Optional[datetime] = Field(None, alias="published_at")
    # Only in the lists of a profile: an estimate, usually a few minutes before the real date, and
    # hours or days before for a post prepared in advance. ``get_instagram_post`` gives the exact one.
    published_at_estimated: Optional[datetime] = Field(None, alias="published_at_estimated")
    # Number of plays of the video.
    views: Optional[int] = None
    # None too when the creator hides it.
    likes: Optional[int] = None
    comments: Optional[int] = None
    shares: Optional[int] = None
    # The creator's username and display name.
    creator: Optional[str] = None
    creator_name: Optional[str] = Field(None, alias="creator_name")
    creator_url: Optional[str] = Field(None, alias="creator_url")
    creator_verified: Optional[bool] = Field(None, alias="creator_verified")
    width: Optional[int] = None
    height: Optional[int] = None

    @_pre_validator("duration", "media_count", "views", "likes", "comments", "shares", "width", "height")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)

    @_pre_validator("hashtags", "media")
    @classmethod
    def _lists(cls, v):
        return [] if v is None else v


class InstagramComment(BaseModel):
    """A comment of an Instagram post. A field Instagram does not give for a comment is ``None``."""

    id: str
    # Empty when the comment has no text, or when Instagram does not show it.
    text: str = ""
    published_at: Optional[datetime] = Field(None, alias="published_at")
    likes: Optional[int] = None
    # The animated picture of the comment, when it is one.
    gif_url: Optional[str] = Field(None, alias="gif_url")
    # The author's username.
    author: Optional[str] = None
    author_url: Optional[str] = Field(None, alias="author_url")
    author_verified: Optional[bool] = Field(None, alias="author_verified")

    @_pre_validator("likes")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class InstagramCommentedPost(BaseModel):
    """The post whose comments ``list_instagram_comments`` lists."""

    id: Optional[str] = None
    shortcode: Optional[str] = None
    url: Optional[str] = None


# ---------------------------------------------------------------------------
# Async jobs (shared by /transcribe, /watch, /extract, /tweet/statement and TikTok)
# ---------------------------------------------------------------------------


class AsyncJobError(BaseModel):
    """Failure details of an async job.

    Carries the same ``error`` code and HTTP status the synchronous endpoint
    would have returned; :meth:`to_exception` turns it into the matching SDK
    exception.
    """

    error: Optional[str] = None
    message: Optional[str] = None
    http_status: Optional[int] = Field(None, alias="http_status")

    def to_exception(self) -> VidNavigatorError:
        return error_from_response(
            self.http_status,
            {"error": self.error, "message": self.message or self.error or "Async job failed"},
        )


class AsyncJobWebhookStatus(BaseModel):
    """Delivery state of a job's webhook (the URL itself is never echoed back)."""

    status: Optional[str] = None
    attempts: Optional[int] = None
    response_status: Optional[int] = Field(None, alias="response_status")
    last_error: Optional[str] = Field(None, alias="last_error")
    delivered_at: Optional[str] = Field(None, alias="delivered_at")


class _TaskStatusMixin:
    """Status helpers shared by every pollable task body.

    Subclasses must define ``task_id``, ``task_status`` and ``error`` fields.
    """

    @property
    def is_processing(self) -> bool:
        return self.task_status == "processing"

    @property
    def is_completed(self) -> bool:
        return self.task_status == "completed"

    @property
    def is_failed(self) -> bool:
        return self.task_status == "failed"

    @property
    def is_finished(self) -> bool:
        """True once the task reached a terminal state (``completed`` or ``failed``)."""
        return self.task_status in ("completed", "failed")

    def raise_for_error(self) -> None:
        """Raise the SDK exception matching the failure when ``task_status == "failed"``.

        The exception is built from the ``error`` object (``error``, ``message``,
        ``http_status``).
        """
        if not self.is_failed:
            return
        if self.error is not None:
            raise self.error.to_exception()
        raise VidNavigatorError(f"Task {self.task_id} failed without error details")


class AsyncJobSubmitData(BaseModel):
    task_id: Optional[str] = Field(None, alias="task_id")
    task_status: Optional[str] = Field(None, alias="task_status")
    job_type: Optional[str] = Field(None, alias="job_type")
    expires_at: Optional[str] = Field(None, alias="expires_at")
    check_status_url: Optional[str] = Field(None, alias="check_status_url")
    webhook_url: Optional[str] = Field(None, alias="webhook_url")
    message: Optional[str] = None
    docs_url: Optional[str] = Field(None, alias="docs_url")


class AsyncJobSubmitResponse(BaseModel):
    """``202`` response from an async submit endpoint."""

    status: str
    data: AsyncJobSubmitData


class _AsyncJobBase(_TaskStatusMixin, BaseModel):
    task_id: Optional[str] = Field(None, alias="task_id")
    task_status: Optional[str] = Field(None, alias="task_status")
    job_type: Optional[str] = Field(None, alias="job_type")
    request: Optional[Dict[str, Any]] = None
    created_at: Optional[str] = Field(None, alias="created_at")
    started_at: Optional[str] = Field(None, alias="started_at")
    completed_at: Optional[str] = Field(None, alias="completed_at")
    expires_at: Optional[str] = Field(None, alias="expires_at")
    check_status_url: Optional[str] = Field(None, alias="check_status_url")
    webhook: Optional[AsyncJobWebhookStatus] = None
    error: Optional[AsyncJobError] = None


class TikTokVideo(BaseModel):
    id: Optional[str] = None
    track: Optional[str] = None
    artists: Optional[List[str]] = None
    duration: Optional[int] = None
    title: Optional[str] = None
    description: Optional[str] = None
    timestamp: Optional[int] = None
    published_at: Optional[datetime] = Field(None, alias="published_at")
    views: Optional[int] = None
    likes: Optional[int] = None
    reposts: Optional[int] = None
    comments: Optional[int] = None
    thumbnails: Optional[List[Dict[str, Any]]] = None
    url: Optional[str] = None

    @_pre_validator("duration", "timestamp", "views", "likes", "reposts", "comments")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokProfileFilters(BaseModel):
    max_posts: Optional[int] = Field(None, alias="max_posts")
    after_datetime: Optional[str] = Field(None, alias="after_datetime")
    before_datetime: Optional[str] = Field(None, alias="before_datetime")
    min_likes: Optional[int] = Field(None, alias="min_likes")
    max_likes: Optional[int] = Field(None, alias="max_likes")

    @_pre_validator("max_posts", "min_likes", "max_likes")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokProfileStats(BaseModel):
    videos_scanned: Optional[int] = Field(None, alias="videos_scanned")
    videos_matched: Optional[int] = Field(None, alias="videos_matched")
    pages_consumed: Optional[int] = Field(None, alias="pages_consumed")

    @_pre_validator("videos_scanned", "videos_matched", "pages_consumed")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokProfilePagination(BaseModel):
    limit: Optional[int] = None
    offset: Optional[int] = None
    total_items: Optional[int] = Field(None, alias="total_items")
    has_next: Optional[bool] = Field(None, alias="has_next")
    has_prev: Optional[bool] = Field(None, alias="has_prev")
    next_cursor: Optional[str] = Field(None, alias="next_cursor")
    prev_cursor: Optional[str] = Field(None, alias="prev_cursor")

    @_pre_validator("limit", "offset", "total_items")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokProfileTask(_TaskStatusMixin, BaseModel):
    task_id: Optional[str] = Field(None, alias="task_id")
    task_status: Optional[str] = Field(None, alias="task_status")
    profile_url: Optional[str] = Field(None, alias="profile_url")
    profile: Optional[Dict[str, Any]] = None
    filters: Optional[TikTokProfileFilters] = None
    stats: Optional[TikTokProfileStats] = None
    videos: Optional[List[TikTokVideo]] = None
    pagination: Optional[TikTokProfilePagination] = None
    download_url: Optional[str] = Field(None, alias="download_url")
    created_at: Optional[str] = Field(None, alias="created_at")
    completed_at: Optional[str] = Field(None, alias="completed_at")
    expires_at: Optional[str] = Field(None, alias="expires_at")
    error: Optional[AsyncJobError] = None
    webhook: Optional[AsyncJobWebhookStatus] = None


class TikTokSearchAuthor(BaseModel):
    id: Optional[str] = None
    unique_id: Optional[str] = Field(None, alias="unique_id")
    nickname: Optional[str] = None
    sec_uid: Optional[str] = Field(None, alias="sec_uid")


class TikTokSearchStats(BaseModel):
    views: Optional[int] = None
    likes: Optional[int] = None
    comments: Optional[int] = None
    shares: Optional[int] = None
    collects: Optional[int] = None

    @_pre_validator("views", "likes", "comments", "shares", "collects")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokSearchMusic(BaseModel):
    id: Optional[str] = None
    title: Optional[str] = None
    author_name: Optional[str] = Field(None, alias="author_name")
    duration: Optional[int] = None

    @_pre_validator("duration")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokSearchResult(BaseModel):
    id: Optional[str] = None
    item_type: Optional[int] = Field(None, alias="item_type")
    description: Optional[str] = None
    timestamp: Optional[int] = None
    published_at: Optional[datetime] = Field(None, alias="published_at")
    author: Optional[TikTokSearchAuthor] = None
    stats: Optional[TikTokSearchStats] = None
    music: Optional[TikTokSearchMusic] = None
    duration: Optional[int] = None
    hashtags: Optional[List[str]] = None
    url: Optional[str] = None

    @_pre_validator("item_type", "timestamp", "duration")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokSearchFilters(BaseModel):
    sort_by: Optional[str] = Field(None, alias="sort_by")
    published_within: Optional[str] = Field(None, alias="published_within")
    after_datetime: Optional[str] = Field(None, alias="after_datetime")
    before_datetime: Optional[str] = Field(None, alias="before_datetime")
    min_likes: Optional[int] = Field(None, alias="min_likes")
    max_likes: Optional[int] = Field(None, alias="max_likes")
    min_views: Optional[int] = Field(None, alias="min_views")
    max_views: Optional[int] = Field(None, alias="max_views")

    @_pre_validator("min_likes", "max_likes", "min_views", "max_views")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokSearchStatsSummary(BaseModel):
    pages_fetched: Optional[int] = Field(None, alias="pages_fetched")
    # Distinct videos TikTok returned, filtered-out ones included. For information:
    # billing follows ``results_count`` (one ``residential_request`` per 30, minimum 1
    # per search) and ``pages_fetched`` (at least one per 5).
    videos_fetched: Optional[int] = Field(None, alias="videos_fetched")
    results_count: Optional[int] = Field(None, alias="results_count")
    next_search_cursor: Optional[int] = Field(None, alias="next_search_cursor")
    parallel_search_slices: Optional[int] = Field(None, alias="parallel_search_slices")
    sort_by: Optional[str] = Field(None, alias="sort_by")
    published_within: Optional[str] = Field(None, alias="published_within")
    country: Optional[str] = None
    # Only when filters were set.
    items_examined: Optional[int] = Field(None, alias="items_examined")
    items_filtered_out: Optional[int] = Field(None, alias="items_filtered_out")
    # Only with parallel_search_slices > 1.
    items_deduplicated: Optional[int] = Field(None, alias="items_deduplicated")

    @_pre_validator("pages_fetched", "videos_fetched", "results_count", "next_search_cursor",
                    "parallel_search_slices", "items_examined", "items_filtered_out", "items_deduplicated")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokSearchTask(_TaskStatusMixin, BaseModel):
    task_id: Optional[str] = Field(None, alias="task_id")
    task_status: Optional[str] = Field(None, alias="task_status")
    query: Optional[str] = None
    # Country whose TikTok results the search returned (``ca`` by default).
    country: Optional[str] = None
    parallel_search_slices: Optional[int] = Field(None, alias="parallel_search_slices")
    filters: Optional[TikTokSearchFilters] = None
    stats: Optional[TikTokSearchStatsSummary] = None
    results: Optional[List[TikTokSearchResult]] = None
    pagination: Optional[TikTokProfilePagination] = None
    download_url: Optional[str] = Field(None, alias="download_url")
    created_at: Optional[str] = Field(None, alias="created_at")
    completed_at: Optional[str] = Field(None, alias="completed_at")
    expires_at: Optional[str] = Field(None, alias="expires_at")
    error: Optional[AsyncJobError] = None
    webhook: Optional[AsyncJobWebhookStatus] = None

    @_pre_validator("parallel_search_slices")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokLiveAuthor(BaseModel):
    id: Optional[str] = None
    unique_id: Optional[str] = Field(None, alias="unique_id")
    nickname: Optional[str] = None
    sec_uid: Optional[str] = Field(None, alias="sec_uid")
    followers: Optional[int] = None
    avatar_url: Optional[str] = Field(None, alias="avatar_url")

    @_pre_validator("followers")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokLiveStats(BaseModel):
    # Watching when the search ran.
    viewers: Optional[int] = None
    # Since the LIVE started.
    total_viewers: Optional[int] = Field(None, alias="total_viewers")
    likes: Optional[int] = None
    comments: Optional[int] = None
    shares: Optional[int] = None

    @_pre_validator("viewers", "total_viewers", "likes", "comments", "shares")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokLiveStreamUrls(BaseModel):
    """Playback URLs of a LIVE room. They stop working when the LIVE ends."""

    default_quality: Optional[str] = Field(None, alias="default_quality")
    # Keyed by quality: ``origin``, ``uhd``, ``hd``, ``sd``, ``ld`` (those the LIVE offers).
    flv: Dict[str, str] = Field(default_factory=dict)
    # Same keys, when TikTok provides HLS. Can be empty.
    hls: Dict[str, str] = Field(default_factory=dict)
    # HTTP-FLV URL of the audio-only stream.
    audio_only: Optional[str] = Field(None, alias="audio_only")
    expires_at: Optional[datetime] = Field(None, alias="expires_at")


class TikTokLiveRoom(BaseModel):
    """A TikTok LIVE room that was broadcasting when the search ran."""

    id: Optional[str] = None
    title: Optional[str] = None
    url: Optional[str] = None
    started_at: Optional[datetime] = Field(None, alias="started_at")
    author: Optional[TikTokLiveAuthor] = None
    stats: Optional[TikTokLiveStats] = None
    # ``#tags`` written in the title, without ``#``.
    hashtags: Optional[List[str]] = None
    # The LIVE's category on TikTok, e.g. ``"Gaming"``.
    category: Optional[str] = None
    game_tags: Optional[List[str]] = Field(None, alias="game_tags")
    cover_url: Optional[str] = Field(None, alias="cover_url")
    # Absent when the search was submitted with ``include_stream_urls=False``.
    stream_urls: Optional[TikTokLiveStreamUrls] = Field(None, alias="stream_urls")


class TikTokLiveRoomAuthor(TikTokLiveAuthor):
    """The streamer of a room fetched with ``get_tiktok_live_room``."""

    bio: Optional[str] = None
    # Accounts the streamer follows.
    following: Optional[int] = None

    @_pre_validator("followers", "following")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokLiveRoomStats(BaseModel):
    """A single room's counters. Likes, comments and shares come with LIVE search only."""

    # Watching now (0 once the LIVE has ended).
    viewers: Optional[int] = None
    # Since the LIVE started.
    total_viewers: Optional[int] = Field(None, alias="total_viewers")
    # Followers the streamer gained during this LIVE.
    new_followers: Optional[int] = Field(None, alias="new_followers")

    @_pre_validator("viewers", "total_viewers", "new_followers")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokLiveRoomDetail(TikTokLiveRoom):
    """One LIVE room, as ``get_tiktok_live_room`` returns it."""

    author: Optional[TikTokLiveRoomAuthor] = None
    stats: Optional[TikTokLiveRoomStats] = None
    # ``"live"`` while broadcasting, ``"ended"`` once finished.
    status: Optional[str] = None
    ended_at: Optional[datetime] = Field(None, alias="ended_at")
    # The room's share link; it can be passed back as ``url``.
    share_url: Optional[str] = Field(None, alias="share_url")
    age_restricted: Optional[bool] = Field(None, alias="age_restricted")
    subscribers_only: Optional[bool] = Field(None, alias="subscribers_only")
    chat_enabled: Optional[bool] = Field(None, alias="chat_enabled")
    # Products on sale in the LIVE.
    products: Optional[int] = None

    @property
    def is_live(self) -> bool:
        return self.status == "live"


class TikTokLiveComment(BaseModel):
    """A comment posted in a LIVE's chat."""

    id: Optional[str] = None
    text: Optional[str] = None
    # ISO 639-1 code TikTok detected, or None.
    language: Optional[str] = None
    created_at: Optional[datetime] = Field(None, alias="created_at")
    author: Optional[TikTokLiveAuthor] = None
    author_is_follower: Optional[bool] = Field(None, alias="author_is_follower")
    author_is_moderator: Optional[bool] = Field(None, alias="author_is_moderator")
    # A paying subscriber of the streamer.
    author_is_subscriber: Optional[bool] = Field(None, alias="author_is_subscriber")


class TikTokLiveTopViewer(BaseModel):
    """One of a LIVE's top viewers, ranked by the gifts they sent."""

    rank: Optional[int] = None
    score: Optional[int] = None
    user: Optional[TikTokLiveAuthor] = None


class TikTokLiveRoomData(BaseModel):
    room: TikTokLiveRoomDetail
    # The four below are present only with ``include_comments=True``.
    # Latest comments, newest first (TikTok keeps about the last 50).
    comments: Optional[List[TikTokLiveComment]] = None
    pinned_comment: Optional[TikTokLiveComment] = Field(None, alias="pinned_comment")
    intro: Optional[str] = None
    top_viewers: Optional[List[TikTokLiveTopViewer]] = Field(None, alias="top_viewers")


class TikTokLiveSearchStats(BaseModel):
    pages_fetched: Optional[int] = Field(None, alias="pages_fetched")
    # Distinct rooms TikTok returned, those past ``max_results`` included. For
    # information: billing follows ``results_count`` (one ``residential_request``
    # per 30, minimum 1 per search) and ``pages_fetched`` (at least one per 5).
    rooms_fetched: Optional[int] = Field(None, alias="rooms_fetched")
    results_count: Optional[int] = Field(None, alias="results_count")
    has_more: Optional[bool] = Field(None, alias="has_more")
    country: Optional[str] = None

    @_pre_validator("pages_fetched", "rooms_fetched", "results_count")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokLiveSearchTask(_TaskStatusMixin, BaseModel):
    task_id: Optional[str] = Field(None, alias="task_id")
    task_status: Optional[str] = Field(None, alias="task_status")
    query: Optional[str] = None
    country: Optional[str] = None
    stats: Optional[TikTokLiveSearchStats] = None
    results: Optional[List[TikTokLiveRoom]] = None
    pagination: Optional[TikTokProfilePagination] = None
    download_url: Optional[str] = Field(None, alias="download_url")
    created_at: Optional[str] = Field(None, alias="created_at")
    completed_at: Optional[str] = Field(None, alias="completed_at")
    expires_at: Optional[str] = Field(None, alias="expires_at")
    error: Optional[AsyncJobError] = None
    webhook: Optional[AsyncJobWebhookStatus] = None


# ---------------------------------------------------------------------------
# LIVE transcription in real time: TikTok and YouTube
# ---------------------------------------------------------------------------


class LiveTranscriptionError(BaseModel):
    """Why a LIVE transcription session failed.

    ``code`` is ``"transcription_unavailable"`` (the transcription could not go
    on), ``"stream_unavailable"`` (the sound of the LIVE could not be read) or
    ``"internal_error"``.
    """

    code: Optional[str] = None
    message: Optional[str] = None


class LiveTranscriptionRoom(BaseModel):
    """The LIVE a session transcribes or watches.

    TikTok: the room (``id`` the room ID, ``url`` ``https://www.tiktok.com/@username/live``,
    ``author`` the streamer: ``unique_id`` the username, ``nickname`` the display name).
    YouTube: the live video (``id`` the video ID, ``url`` its watch URL, ``author`` the
    channel: ``unique_id`` the channel ID ``UC...``, ``nickname`` the channel's name).
    """

    id: Optional[str] = None
    title: Optional[str] = None
    url: Optional[str] = None
    # Only ``unique_id`` and ``nickname`` are filled here.
    author: Optional[TikTokLiveAuthor] = None


class LiveTranscriptionSession(BaseModel):
    """A real-time transcription session on one LIVE: a TikTok LIVE room or a YouTube live.

    ``platform`` is ``"tiktok"`` or ``"youtube"``. ``status`` goes from
    ``"starting"`` to ``"listening"`` (a second or two later), then to
    ``"ended"`` (``end_reason`` says why: ``"live_ended"``, ``"stopped"``,
    ``"max_duration_reached"``, ``"insufficient_credits"`` or ``"no_reader"``:
    nobody followed the session for a while) or ``"failed"`` (``error`` says why).
    """

    id: Optional[str] = None
    # ``"tiktok"`` or ``"youtube"``: the platform the session was started on.
    platform: Optional[str] = None
    status: Optional[str] = None
    end_reason: Optional[str] = Field(None, alias="end_reason")
    error: Optional[LiveTranscriptionError] = None
    room: Optional[LiveTranscriptionRoom] = None
    # The ``language`` given when the session was started, if any.
    language: Optional[str] = None
    include_partials: Optional[bool] = Field(None, alias="include_partials")
    include_speakers: Optional[bool] = Field(None, alias="include_speakers")
    max_duration_minutes: Optional[int] = Field(None, alias="max_duration_minutes")
    created_at: Optional[datetime] = Field(None, alias="created_at")
    # When the session started listening.
    started_at: Optional[datetime] = Field(None, alias="started_at")
    ended_at: Optional[datetime] = Field(None, alias="ended_at")
    # Seconds of the LIVE transcribed so far.
    duration_seconds: Optional[float] = Field(None, alias="duration_seconds")
    # Final sentences so far: the ``seq`` of the last one.
    segments_count: Optional[int] = Field(None, alias="segments_count")
    # True once a stop was asked and until the session has ended.
    stop_requested: Optional[bool] = Field(None, alias="stop_requested")

    @property
    def is_active(self) -> bool:
        """True while the session is ``starting`` or ``listening``."""
        return self.status in ("starting", "listening")

    @property
    def is_finished(self) -> bool:
        """True once the session is over (``ended`` or ``failed``)."""
        return self.status in ("ended", "failed")


class LiveTranscriptSegment(BaseModel):
    """A final sentence of a LIVE transcription: it will not change."""

    # Number of the sentence in its session, from 1, without gaps.
    seq: Optional[int] = None
    # Seconds from the start of the session.
    start: Optional[float] = None
    end: Optional[float] = None
    text: str = ""
    # The language detected for this sentence, as a two-letter code.
    language: Optional[str] = None
    # Only with ``include_speakers``: a label (``A``, ``B``...) that tells the voices of the
    # session apart. It does not identify a person.
    speaker: Optional[str] = None
    # When the sentence started, to within a few seconds (UTC).
    timestamp: Optional[datetime] = None


class LiveTranscriptPartial(BaseModel):
    """The sentence being said: it can still change, and is replaced by the final sentence."""

    text: str = ""
    # Seconds from the start of the session.
    start: Optional[float] = None


class LiveTranscriptionEvent(BaseModel):
    """One event of the LIVE transcription event stream.

    ``event`` is ``"started"``, ``"final"``, ``"partial"`` or ``"ended"``.
    ``id`` is the number of the event, the one to resume after; a ``partial``
    has none. ``platform`` is the session's, ``"tiktok"`` or ``"youtube"``.
    ``data`` is the event's JSON object as the API sent it; a ``final`` also
    has its sentence as ``segment`` and a ``partial`` the sentence being said
    as ``partial``. An ``ended`` event's ``data`` holds ``status``,
    ``end_reason``, ``error``, ``duration_seconds``, ``segments_count`` and
    ``ended_at``.
    """

    event: str
    id: Optional[int] = None
    session_id: Optional[str] = Field(None, alias="session_id")
    platform: Optional[str] = None
    data: Dict[str, Any] = Field(default_factory=dict)
    segment: Optional[LiveTranscriptSegment] = None
    partial: Optional[LiveTranscriptPartial] = None


class LiveTranscriptionPagination(BaseModel):
    after_seq: Optional[int] = Field(None, alias="after_seq")
    # The ``seq`` of the last sentence returned (of the last scene, for a LIVE being watched):
    # the ``after_seq`` of the next call.
    next_after_seq: Optional[int] = Field(None, alias="next_after_seq")
    # True when sentences (or scenes) after ``next_after_seq`` already exist.
    has_more: Optional[bool] = Field(None, alias="has_more")


# ---------------------------------------------------------------------------
# LIVE watch in real time: TikTok and YouTube
# ---------------------------------------------------------------------------


class LiveWatchError(BaseModel):
    """Why a LIVE watch session failed.

    ``code`` is ``"stream_unavailable"`` (the picture of the LIVE could not be
    read), ``"description_unavailable"`` (the picture could not be described),
    ``"no_capacity"`` (no place was free to watch the LIVE, or to go on
    watching it) or ``"internal_error"``.
    """

    code: Optional[str] = None
    message: Optional[str] = None


class LiveWatchSession(BaseModel):
    """A session that watches one LIVE in real time: a TikTok LIVE room or a YouTube live.

    ``platform`` is ``"tiktok"`` or ``"youtube"``. ``status`` goes from
    ``"starting"`` to ``"watching"`` (a few seconds later), then to
    ``"ended"`` (``end_reason`` says why: ``"live_ended"``, ``"stopped"``,
    ``"max_duration_reached"``, ``"insufficient_credits"`` or ``"no_reader"``:
    nobody followed the session for a while) or ``"failed"`` (``error`` says why).
    """

    id: Optional[str] = None
    # ``"tiktok"`` or ``"youtube"``: the platform the session was started on.
    platform: Optional[str] = None
    status: Optional[str] = None
    end_reason: Optional[str] = Field(None, alias="end_reason")
    error: Optional[LiveWatchError] = None
    # The LIVE being watched, described as for a transcription.
    room: Optional[LiveTranscriptionRoom] = None
    max_duration_minutes: Optional[int] = Field(None, alias="max_duration_minutes")
    created_at: Optional[datetime] = Field(None, alias="created_at")
    # When the session started watching.
    started_at: Optional[datetime] = Field(None, alias="started_at")
    ended_at: Optional[datetime] = Field(None, alias="ended_at")
    # Seconds of the LIVE watched so far.
    duration_seconds: Optional[float] = Field(None, alias="duration_seconds")
    # Seconds of the LIVE described so far: ``duration_seconds`` without the passages that
    # were not described.
    billed_seconds: Optional[float] = Field(None, alias="billed_seconds")
    # Scenes so far: the ``seq`` of the last one.
    scenes_count: Optional[int] = Field(None, alias="scenes_count")
    # True once a stop was asked and until the session has ended.
    stop_requested: Optional[bool] = Field(None, alias="stop_requested")

    @property
    def is_active(self) -> bool:
        """True while the session is ``starting`` or ``watching``."""
        return self.status in ("starting", "watching")

    @property
    def is_finished(self) -> bool:
        """True once the session is over (``ended`` or ``failed``)."""
        return self.status in ("ended", "failed")


class LiveScene(BaseModel):
    """What a LIVE shows between ``start`` and ``end``: it will not change."""

    # Number of the scene in its session, from 1, without gaps.
    seq: Optional[int] = None
    # Seconds of LIVE watched since the start of the session. When the next scene starts
    # later than this one ends, the picture usually did not change in between.
    start: Optional[float] = None
    end: Optional[float] = None
    # What is visible: people, setting, action, objects. Not what is said.
    description: str = ""
    # The text readable on screen, verbatim. Empty when there is none.
    on_screen_text: str = Field("", alias="on_screen_text")
    # When the scene started on air, to within a few seconds (UTC).
    timestamp: Optional[datetime] = None


class LiveWatchEvent(BaseModel):
    """One event of the LIVE watch event stream.

    ``event`` is ``"started"``, ``"scene"`` or ``"ended"``. ``id`` is the number
    of the event, the one to resume after. ``platform`` is the session's,
    ``"tiktok"`` or ``"youtube"``. ``data`` is the event's JSON object as the
    API sent it; a ``scene`` also has its scene as ``scene``. An ``ended``
    event's ``data`` holds ``status``, ``end_reason``, ``error``,
    ``duration_seconds``, ``billed_seconds``, ``scenes_count`` and ``ended_at``.
    """

    event: str
    id: Optional[int] = None
    session_id: Optional[str] = Field(None, alias="session_id")
    platform: Optional[str] = None
    data: Dict[str, Any] = Field(default_factory=dict)
    scene: Optional[LiveScene] = None


class TweetStatementData(BaseModel):
    final_statement: Optional[str] = Field(None, alias="final_statement")
    statement_query: Optional[str] = Field(None, alias="statement_query")
    detailed_analysis: Optional[str] = Field(None, alias="detailed_analysis")
    topics: Optional[List[str]] = None
    entities: Optional[List[str]] = None
    claim_type: Optional[str] = Field(None, alias="claim_type")
    intent: Optional[str] = None
    tone: Optional[str] = None
    emotion: Optional[str] = None
    authority: Optional[str] = None
    tweet_text: Optional[str] = Field(None, alias="tweet_text")
    tweet_media_summary: Optional[str] = Field(None, alias="tweet_media_summary")
    quoted_tweet_text: Optional[str] = Field(None, alias="quoted_tweet_text")
    quoted_media_summary: Optional[str] = Field(None, alias="quoted_media_summary")
    # With include_scenes: the frames read to see what the post's videos show, and,
    # when a video's picture could not be read (that video is then used through
    # its transcript alone, when it has one), why.
    frames_analyzed: Optional[int] = Field(None, alias="frames_analyzed")
    scenes_error: Optional[ScenesError] = Field(None, alias="scenes_error")


class HealthEndpoint(BaseModel):
    path: Optional[str] = None
    method: Optional[str] = None
    description: Optional[str] = None
    auth_required: Optional[bool] = Field(None, alias="auth_required")


# ---------------------------------------------------------------------------
# Wrapper / response models
# ---------------------------------------------------------------------------


class TranscriptData(BaseModel):
    video_info: VideoInfo = Field(alias="video_info")
    transcript: Optional[TranscriptOutput] = None
    # Transcriptions only, when ``transcript`` is empty: the video has no sound, or nothing is said in it.
    transcript_error: Optional[WatchTranscriptError] = Field(None, alias="transcript_error")
    # Transcriptions asked with ``include_speakers`` only, when the speakers of the video could not be
    # told apart: ``transcript`` then comes without ``speaker`` labels.
    speakers_error: Optional[SpeakersError] = Field(None, alias="speakers_error")
    # Only with ``translate_to``: the transcript in that language or, when it could not be translated, why.
    translation: Optional[TranscriptTranslation] = None
    translation_error: Optional[TranslationError] = Field(None, alias="translation_error")


class TranscriptResponse(BaseModel):
    status: str
    data: TranscriptData
    usage: Optional[UsageBlock] = None


class VideoScene(BaseModel):
    """What a video shows between ``start`` and ``end`` (seconds from its beginning)."""

    start: float
    end: float
    description: str = ""
    # Text readable on screen (captions, titles, signs), verbatim; empty when there is none.
    on_screen_text: str = Field("", alias="on_screen_text")


class WatchData(BaseModel):
    """A watched video: its metadata, what it says and what it shows.

    ``transcript`` is ``None`` when the request set ``include_transcript=False``
    and empty when the video has none; ``transcript_error`` then says why. The
    scenes are returned in both cases.
    """

    video_info: VideoInfo = Field(alias="video_info")
    transcript: Optional[TranscriptOutput] = None
    transcript_error: Optional[WatchTranscriptError] = Field(None, alias="transcript_error")
    # Only with ``include_speakers``, when the speakers of the video could not be told apart:
    # ``transcript`` then comes without ``speaker`` labels.
    speakers_error: Optional[SpeakersError] = Field(None, alias="speakers_error")
    scenes: List[VideoScene] = Field(default_factory=list)
    frames_analyzed: Optional[int] = Field(None, alias="frames_analyzed")


class WatchResponse(BaseModel):
    status: str
    data: WatchData
    usage: Optional[UsageBlock] = None


class TranscribeAllVideosData(BaseModel):
    carousel_info: CarouselInfo = Field(alias="carousel_info")
    videos: List[CarouselVideoResult]


class TranscribeAllVideosResponse(BaseModel):
    status: str
    data: TranscribeAllVideosData
    usage: Optional[UsageBlock] = None


class YouTubeSearchAnalyzedData(BaseModel):
    # Ranked: the best matches first or, with focus="popularity", the videos that answer
    # the query, most viewed first.
    results: List[YouTubeAnalyzedVideo] = Field(default_factory=list)
    query: str
    # Number of results in this answer.
    total_found: int = Field(alias="total_found")
    # Pass it as ``cursor``, with ``analyze=True``, to analyse the next results; None when
    # YouTube has no more.
    next_cursor: Optional[str] = Field(None, alias="next_cursor")
    # Why the first video is the best match. Empty with focus="popularity".
    explanation: Optional[str] = None


class YouTubeSearchAnalyzedResponse(BaseModel):
    """YouTube's search results, each video analysed against the query (``search_youtube(..., analyze=True)``).

    ``status`` is ``"partial"`` when credits ran out mid-analysis: ``data`` then holds the
    videos found, with their analysis when it was done, and ``error_code`` is
    ``"insufficient_credits_video_search"``."""

    status: str
    data: YouTubeSearchAnalyzedData
    usage: Optional[UsageBlock] = None
    error_code: Optional[str] = Field(None, alias="error_code")
    message: Optional[str] = None


class YouTubeSearchListData(BaseModel):
    results: List[YouTubeListedVideo] = Field(default_factory=list)
    query: str
    # Number of results in this answer.
    total_found: int = Field(alias="total_found")
    # Pass it as ``cursor`` for the next results; None when YouTube has no more.
    next_cursor: Optional[str] = Field(None, alias="next_cursor")


class YouTubeSearchListResponse(BaseModel):
    """YouTube's own search results, without AI (``search_youtube`` without ``analyze``, ``list_youtube_search``),
    or the broadcasts live now (``list_youtube_live``)."""

    status: str
    data: YouTubeSearchListData
    usage: Optional[UsageBlock] = None


class YouTubeChannelVideosData(BaseModel):
    channel: YouTubeChannel
    videos: List[YouTubeListedVideo] = Field(default_factory=list)
    # Number of videos in this answer.
    total_found: int = Field(alias="total_found")
    # Pass it as ``cursor`` for the next videos; None at the end of the list.
    next_cursor: Optional[str] = Field(None, alias="next_cursor")


class YouTubeChannelVideosResponse(BaseModel):
    """A YouTube channel and the videos of its Videos tab (``list_youtube_channel_videos``)."""

    status: str
    data: YouTubeChannelVideosData
    usage: Optional[UsageBlock] = None


class YouTubeLiveInfoData(BaseModel):
    live: YouTubeLive
    # The two below are present only with ``include_comments=True``.
    # Latest chat messages, newest first (YouTube keeps about the last 70 available here).
    # Empty for a live that has ended or whose chat is off.
    comments: Optional[List[YouTubeLiveComment]] = None
    # None when no message is pinned.
    pinned_comment: Optional[YouTubeLivePinnedComment] = Field(None, alias="pinned_comment")


class YouTubeLiveInfoResponse(BaseModel):
    """One YouTube live, and with ``include_comments=True`` its latest chat messages (``get_youtube_live_info``)."""

    status: str
    data: YouTubeLiveInfoData
    usage: Optional[UsageBlock] = None


class SnapchatSearchData(BaseModel):
    query: str
    # Country of the results (ISO 3166-1 alpha-2, uppercase).
    country: Optional[str] = None
    videos: List[SnapchatVideo] = Field(default_factory=list)
    profiles: List[SnapchatProfileResult] = Field(default_factory=list)
    places: List[SnapchatPlace] = Field(default_factory=list)
    # Related hashtags, as ``get_snapchat_hashtag_videos`` takes them.
    related_hashtags: List[str] = Field(default_factory=list)
    # Number of videos in this answer.
    total_found: int = 0


class SnapchatSearchResponse(BaseModel):
    """Snapchat search results, without AI (``search_snapchat``)."""

    status: str
    data: SnapchatSearchData
    usage: Optional[UsageBlock] = None


class SnapchatHashtagData(BaseModel):
    hashtag: str
    videos: List[SnapchatVideo] = Field(default_factory=list)
    # Related topics, as ``get_snapchat_topic_videos`` takes them.
    related_topics: List[str] = Field(default_factory=list)
    total_found: int = 0


class SnapchatHashtagResponse(BaseModel):
    """The videos of a Snapchat hashtag (``get_snapchat_hashtag_videos``)."""

    status: str
    data: SnapchatHashtagData
    usage: Optional[UsageBlock] = None


class SnapchatTopicData(BaseModel):
    # The topic as Snapchat writes it in its address ("real-madrid").
    topic: str
    videos: List[SnapchatVideo] = Field(default_factory=list)
    related_topics: List[str] = Field(default_factory=list)
    total_found: int = 0


class SnapchatTopicResponse(BaseModel):
    """The videos of a Snapchat topic (``get_snapchat_topic_videos``)."""

    status: str
    data: SnapchatTopicData
    usage: Optional[UsageBlock] = None


class SnapchatTrendingData(BaseModel):
    country: Optional[str] = None
    videos: List[SnapchatVideo] = Field(default_factory=list)
    total_found: int = 0
    # Send it as ``cursor`` for the next videos; None at the end of the feed.
    next_cursor: Optional[str] = Field(None, alias="next_cursor")


class SnapchatTrendingResponse(BaseModel):
    """Snapchat's Spotlight feed for a country (``get_snapchat_trending_videos``)."""

    status: str
    data: SnapchatTrendingData
    usage: Optional[UsageBlock] = None


class SnapchatPlaceData(BaseModel):
    place: SnapchatPlace
    snaps: List[SnapchatPlaceSnap] = Field(default_factory=list)
    # Other places the name matches.
    other_places: List[SnapchatPlace] = Field(default_factory=list)
    total_found: int = 0


class SnapchatPlaceResponse(BaseModel):
    """The latest public snaps posted at a place (``get_snapchat_place_snaps``)."""

    status: str
    data: SnapchatPlaceData
    usage: Optional[UsageBlock] = None


class SnapchatProfileData(BaseModel):
    profile: SnapchatProfile
    spotlights: List[SnapchatVideo] = Field(default_factory=list)
    # The current story; None when there is none.
    story: Optional[SnapchatStory] = None
    # Stories saved on the profile.
    highlights: List[SnapchatStory] = Field(default_factory=list)


class SnapchatProfileResponse(BaseModel):
    """A public Snapchat profile, its Spotlights, story and highlights (``get_snapchat_profile``)."""

    status: str
    data: SnapchatProfileData
    usage: Optional[UsageBlock] = None


class SnapchatVideoData(BaseModel):
    video: SnapchatVideo


class SnapchatVideoResponse(BaseModel):
    """One Snapchat Spotlight video (``get_snapchat_video``)."""

    status: str
    data: SnapchatVideoData
    usage: Optional[UsageBlock] = None


class FacebookSearchData(BaseModel):
    query: str
    # "latest" or "top".
    sort: str
    # "broad" or "all_words".
    match: str
    # Country of the results (ISO 3166-1 alpha-2, uppercase).
    country: str
    posts: List[FacebookPost] = Field(default_factory=list)
    # Number of posts in this answer.
    total_found: int = 0
    # Send it as ``cursor`` for the next posts; None at the end of the list.
    next_cursor: Optional[str] = Field(None, alias="next_cursor")


class FacebookSearchResponse(BaseModel):
    """The public posts Facebook finds for a keyword (``search_facebook``)."""

    status: str
    data: FacebookSearchData
    usage: Optional[UsageBlock] = None


class FacebookPostsData(BaseModel):
    source: FacebookSource
    posts: List[FacebookPost] = Field(default_factory=list)
    # Number of posts in this answer.
    total_found: int = 0
    # Send it as ``cursor`` for the next posts; None at the end of the list.
    next_cursor: Optional[str] = Field(None, alias="next_cursor")


class FacebookPostsResponse(BaseModel):
    """The posts of a Facebook page, public profile or public group (``list_facebook_posts``)."""

    status: str
    data: FacebookPostsData
    usage: Optional[UsageBlock] = None


class FacebookPostData(BaseModel):
    post: FacebookPost


class FacebookPostResponse(BaseModel):
    """One Facebook post (``get_facebook_post``)."""

    status: str
    data: FacebookPostData
    usage: Optional[UsageBlock] = None


class FacebookCommentsData(BaseModel):
    post: FacebookCommentedPost
    # "top" or "latest".
    sort: str
    # Flat: each comment is followed by its replies (``depth``, ``parent_id``).
    comments: List[FacebookComment] = Field(default_factory=list)
    # Number of comments in this answer, replies included.
    total_found: int = 0
    # Send it as ``cursor`` for the next comments; None at the end of the list.
    next_cursor: Optional[str] = Field(None, alias="next_cursor")


class FacebookCommentsResponse(BaseModel):
    """The comments of a Facebook post and their replies (``list_facebook_comments``)."""

    status: str
    data: FacebookCommentsData
    usage: Optional[UsageBlock] = None


class InstagramSearchData(BaseModel):
    query: str
    mode: str
    posts: List[InstagramPost] = Field(default_factory=list)
    # Number of posts in this answer.
    total_found: int = 0
    # Send it as ``cursor`` for the next ones; None at the end of the list.
    next_cursor: Optional[str] = Field(None, alias="next_cursor")


class InstagramSearchResponse(BaseModel):
    """The popular Instagram reels of a keyword (``search_instagram``)."""

    status: str
    data: InstagramSearchData
    usage: Optional[UsageBlock] = None


class InstagramProfileData(BaseModel):
    profile: InstagramProfile


class InstagramProfileResponse(BaseModel):
    """One Instagram profile (``get_instagram_profile``)."""

    status: str
    data: InstagramProfileData
    usage: Optional[UsageBlock] = None


class InstagramPostsData(BaseModel):
    username: str
    posts: List[InstagramPost] = Field(default_factory=list)
    # Number of posts in this answer.
    total_found: int = 0
    # Send it as ``cursor`` for the next ones; None at the end of the list.
    next_cursor: Optional[str] = Field(None, alias="next_cursor")


class InstagramPostsResponse(BaseModel):
    """The posts of an Instagram profile, its pinned ones first (``list_instagram_posts``)."""

    status: str
    data: InstagramPostsData
    usage: Optional[UsageBlock] = None


class InstagramReelsData(BaseModel):
    username: str
    reels: List[InstagramPost] = Field(default_factory=list)
    # Number of reels in this answer.
    total_found: int = 0
    # Send it as ``cursor`` for the next ones; None at the end of the list.
    next_cursor: Optional[str] = Field(None, alias="next_cursor")


class InstagramReelsResponse(BaseModel):
    """The reels of an Instagram profile, the latest first (``list_instagram_reels``)."""

    status: str
    data: InstagramReelsData
    usage: Optional[UsageBlock] = None


class InstagramPostData(BaseModel):
    post: InstagramPost


class InstagramPostResponse(BaseModel):
    """One Instagram post or reel (``get_instagram_post``)."""

    status: str
    data: InstagramPostData
    usage: Optional[UsageBlock] = None


class InstagramCommentsData(BaseModel):
    post: InstagramCommentedPost
    comments: List[InstagramComment] = Field(default_factory=list)
    # Number of comments in this answer.
    total_found: int = 0
    # Send it as ``cursor`` for the next ones; None at the end of the list.
    next_cursor: Optional[str] = Field(None, alias="next_cursor")


class InstagramCommentsResponse(BaseModel):
    """The comments of an Instagram post or reel, in Instagram's order (``list_instagram_comments``)."""

    status: str
    data: InstagramCommentsData
    usage: Optional[UsageBlock] = None


class FileSearchData(BaseModel):
    results: List[FileSearchResult]
    query: str
    total_found: int = Field(alias="total_found")
    explanation: Optional[str] = None


class FileSearchResponse(BaseModel):
    status: str
    data: FileSearchData
    usage: Optional[UsageBlock] = None


class FilesListData(BaseModel):
    files: List[FileInfo]
    total_count: int = Field(alias="total_count")
    limit: int
    offset: int
    has_more: bool = Field(alias="has_more")


class FilesListResponse(BaseModel):
    status: str
    data: FilesListData


class FileResponseData(BaseModel):
    """A file: its details, its transcript and, once ``file_info.scenes_status`` is ``"completed"``, its scenes."""

    file_info: FileInfo = Field(alias="file_info")
    transcript: Optional[TranscriptOutput] = None
    # Set when the file is completed and ``transcript`` is empty: no sound, or nothing is said in it.
    transcript_error: Optional[WatchTranscriptError] = Field(None, alias="transcript_error")
    # Only on a file uploaded with ``include_speakers``, or from the web app, when its speakers could
    # not be told apart: ``transcript`` then comes without ``speaker`` labels.
    speakers_error: Optional[SpeakersError] = Field(None, alias="speakers_error")
    scenes: Optional[List[VideoScene]] = None
    # The API sends it as ``file_info.frames_analyzed``; kept here for existing callers.
    frames_analyzed: Optional[int] = Field(None, alias="frames_analyzed")

    @_pre_model_validator()
    @classmethod
    def _frames_analyzed_from_file_info(cls, values):
        if isinstance(values, dict) and values.get("frames_analyzed") is None:
            file_info = values.get("file_info")
            if isinstance(file_info, dict):
                frames = file_info.get("frames_analyzed")
            else:
                frames = getattr(file_info, "frames_analyzed", None)
            if frames is not None:
                values = {**values, "frames_analyzed": frames}
        return values


class FileResponse(BaseModel):
    status: str
    data: FileResponseData


class FileScenesData(BaseModel):
    """Where the scene analysis of a file stands after ``watch_file``."""

    file_id: Optional[str] = Field(None, alias="file_id")
    # "processing" (started, or already running) or "completed" (the scenes were already there).
    scenes_status: Optional[str] = Field(None, alias="scenes_status")
    message: Optional[str] = None


class FileScenesResponse(BaseModel):
    status: str
    data: FileScenesData


class NamespaceListResponse(BaseModel):
    status: str
    data: List[Namespace]


class NamespaceResponse(BaseModel):
    status: str
    data: Namespace


class FieldEvidence(BaseModel):
    """A moment an extracted value was taken from.

    ``in_`` (JSON key ``in``) is ``"speech"`` (said in the video), ``"picture"`` (shown or written on
    screen) or ``"post"`` (the post's own text: title, channel, description; no ``start``/``end`` then).
    """

    start: Optional[float] = None
    end: Optional[float] = None
    in_: Optional[str] = Field(None, alias="in")


class ExtractionApiResponse(BaseModel):
    """Extracted fields in ``data``. With ``include_scenes=True``, ``frames_analyzed`` is the number of
    frames read; ``scenes_error`` or ``transcript_error`` is set when one of the two sources was missing."""

    status: str
    data: Dict[str, Any]
    video_info: Optional[VideoInfo] = Field(None, alias="video_info")
    file_info: Optional[FileInfo] = Field(None, alias="file_info")
    frames_analyzed: Optional[int] = Field(None, alias="frames_analyzed")
    scenes_error: Optional[ScenesError] = Field(None, alias="scenes_error")
    transcript_error: Optional[WatchTranscriptError] = Field(None, alias="transcript_error")
    # The schema written from ``what_to_extract`` when the request had none (a JSON Schema,
    # JSON key ``schema``): pass it as ``schema`` in later requests to get the same fields.
    extraction_schema: Optional[Dict[str, Any]] = Field(None, alias="schema")
    # For each field of ``data`` that has a value, the moments of the video it comes from.
    evidence: Optional[Dict[str, List[FieldEvidence]]] = None
    usage: Optional[UsageBlock] = None


class TikTokProfileSubmitData(BaseModel):
    task_id: Optional[str] = Field(None, alias="task_id")
    task_status: Optional[str] = Field(None, alias="task_status")
    profile_url: Optional[str] = Field(None, alias="profile_url")
    expires_at: Optional[str] = Field(None, alias="expires_at")
    check_status_url: Optional[str] = Field(None, alias="check_status_url")
    webhook_url: Optional[str] = Field(None, alias="webhook_url")
    message: Optional[str] = None


class TikTokProfileSubmitResponse(BaseModel):
    status: str
    data: TikTokProfileSubmitData


class TikTokProfileResponse(BaseModel):
    status: str
    data: TikTokProfileTask
    usage: Optional[UsageBlock] = None


class TikTokSearchSubmitData(BaseModel):
    task_id: Optional[str] = Field(None, alias="task_id")
    task_status: Optional[str] = Field(None, alias="task_status")
    query: Optional[str] = None
    country: Optional[str] = None
    max_results: Optional[int] = Field(None, alias="max_results")
    parallel_search_slices: Optional[int] = Field(None, alias="parallel_search_slices")
    filters: Optional[TikTokSearchFilters] = None
    expires_at: Optional[str] = Field(None, alias="expires_at")
    check_status_url: Optional[str] = Field(None, alias="check_status_url")
    webhook_url: Optional[str] = Field(None, alias="webhook_url")
    message: Optional[str] = None

    @_pre_validator("max_results", "parallel_search_slices")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokSearchSubmitResponse(BaseModel):
    status: str
    data: TikTokSearchSubmitData


class TikTokSearchResponse(BaseModel):
    status: str
    data: TikTokSearchTask
    usage: Optional[UsageBlock] = None


class TikTokLiveSearchSubmitData(BaseModel):
    task_id: Optional[str] = Field(None, alias="task_id")
    task_status: Optional[str] = Field(None, alias="task_status")
    query: Optional[str] = None
    country: Optional[str] = None
    max_results: Optional[int] = Field(None, alias="max_results")
    include_stream_urls: Optional[bool] = Field(None, alias="include_stream_urls")
    expires_at: Optional[str] = Field(None, alias="expires_at")
    check_status_url: Optional[str] = Field(None, alias="check_status_url")
    webhook_url: Optional[str] = Field(None, alias="webhook_url")
    message: Optional[str] = None

    @_pre_validator("max_results")
    @classmethod
    def _coerce_int_fields(cls, v):
        return _coerce_optional_int(v)


class TikTokLiveSearchSubmitResponse(BaseModel):
    status: str
    data: TikTokLiveSearchSubmitData


class TikTokLiveSearchResponse(BaseModel):
    status: str
    data: TikTokLiveSearchTask
    usage: Optional[UsageBlock] = None


class TikTokLiveRoomResponse(BaseModel):
    status: str
    data: TikTokLiveRoomData
    usage: Optional[UsageBlock] = None


class LiveTranscriptionStartData(BaseModel):
    session: LiveTranscriptionSession
    # The event stream of this session: ``/v1/tiktok/live/transcribe/events?session_id=<id>``
    # (``/v1/youtube/...`` for a YouTube live).
    events_url: Optional[str] = Field(None, alias="events_url")
    # The session and its final sentences: ``/v1/tiktok/live/transcribe/<id>`` (``/v1/youtube/...``).
    check_status_url: Optional[str] = Field(None, alias="check_status_url")


class LiveTranscriptionStartResponse(BaseModel):
    """A session just started, or the running one when the organization already transcribes the LIVE."""

    status: str
    data: LiveTranscriptionStartData


class LiveTranscriptionListData(BaseModel):
    sessions: List[LiveTranscriptionSession] = Field(default_factory=list)


class LiveTranscriptionListResponse(BaseModel):
    status: str
    data: LiveTranscriptionListData


class LiveTranscriptionData(BaseModel):
    """A session and a page of its final sentences, in order."""

    session: LiveTranscriptionSession
    segments: List[LiveTranscriptSegment] = Field(default_factory=list)
    # For a session started with ``include_partials``; None between two sentences.
    partial: Optional[LiveTranscriptPartial] = None
    pagination: Optional[LiveTranscriptionPagination] = None


class LiveTranscriptionResponse(BaseModel):
    status: str
    data: LiveTranscriptionData


class LiveTranscriptionStopData(BaseModel):
    session: LiveTranscriptionSession


class LiveTranscriptionStopResponse(BaseModel):
    """The session, stopped or being stopped (``stop_requested`` is then True)."""

    status: str
    data: LiveTranscriptionStopData


class LiveWatchStartData(BaseModel):
    session: LiveWatchSession
    # The event stream of this session: ``/v1/tiktok/live/watch/events?session_id=<id>``
    # (``/v1/youtube/...`` for a YouTube live).
    events_url: Optional[str] = Field(None, alias="events_url")
    # The session and its scenes: ``/v1/tiktok/live/watch/<id>`` (``/v1/youtube/...``).
    check_status_url: Optional[str] = Field(None, alias="check_status_url")


class LiveWatchStartResponse(BaseModel):
    """A session just started, or the running one when the organization already watches the LIVE."""

    status: str
    data: LiveWatchStartData


class LiveWatchListData(BaseModel):
    sessions: List[LiveWatchSession] = Field(default_factory=list)


class LiveWatchListResponse(BaseModel):
    status: str
    data: LiveWatchListData


class LiveWatchData(BaseModel):
    """A session and a page of its scenes, in order."""

    session: LiveWatchSession
    scenes: List[LiveScene] = Field(default_factory=list)
    pagination: Optional[LiveTranscriptionPagination] = None


class LiveWatchResponse(BaseModel):
    status: str
    data: LiveWatchData


class LiveWatchStopData(BaseModel):
    session: LiveWatchSession


class LiveWatchStopResponse(BaseModel):
    """The session, stopped or being stopped (``stop_requested`` is then True)."""

    status: str
    data: LiveWatchStopData


class TweetStatementResponse(BaseModel):
    status: str
    data: TweetStatementData
    usage: Optional[UsageBlock] = None


# --- Async job results ---


class TranscribeJob(_AsyncJobBase):
    """Body of ``GET /transcribe/{task_id}``.

    Once completed, ``result`` is exactly the ``data`` block of the synchronous
    :meth:`~vidnavigator.VidNavigatorClient.transcribe_video` response: a
    :class:`TranscriptData`, or :class:`TranscribeAllVideosData` for carousel
    jobs submitted with ``all_videos=True``.
    """

    result: Optional[Union[TranscribeAllVideosData, TranscriptData]] = None

    @_pre_validator("result")
    @classmethod
    def _pick_result_model(cls, v):
        if isinstance(v, dict):
            if "videos" in v or "carousel_info" in v:
                return _parse_nested(TranscribeAllVideosData, v)
            return _parse_nested(TranscriptData, v)
        return v


class ExtractVideoJob(_AsyncJobBase):
    """Body of ``GET /extract/{task_id}``.

    Once completed, ``result`` holds the extracted data, matching the ``data``
    field of the synchronous :meth:`~vidnavigator.VidNavigatorClient.extract_video_data`,
    and ``video_info`` the metadata of the video it was extracted from.
    """

    result: Optional[Dict[str, Any]] = None
    video_info: Optional[VideoInfo] = Field(None, alias="video_info")
    # With include_scenes: the frames read, and what was missing if one of the two sources was.
    frames_analyzed: Optional[int] = Field(None, alias="frames_analyzed")
    scenes_error: Optional[ScenesError] = Field(None, alias="scenes_error")
    transcript_error: Optional[WatchTranscriptError] = Field(None, alias="transcript_error")
    # The schema written from ``what_to_extract`` when the request had none (a JSON Schema,
    # JSON key ``schema``): pass it as ``schema`` in later requests to get the same fields.
    extraction_schema: Optional[Dict[str, Any]] = Field(None, alias="schema")
    # For each field of ``result`` that has a value, the moments of the video it comes from.
    evidence: Optional[Dict[str, List[FieldEvidence]]] = None


class TweetStatementJob(_AsyncJobBase):
    """Body of ``GET /tweet/statement/{task_id}``; ``result`` mirrors the sync ``data`` block."""

    result: Optional[TweetStatementData] = None


class WatchJob(_AsyncJobBase):
    """Body of ``GET /watch/{task_id}``; ``result`` mirrors the ``data`` block of ``POST /watch``."""

    result: Optional[WatchData] = None


class TranscribeJobResponse(BaseModel):
    status: str
    data: TranscribeJob
    usage: Optional[UsageBlock] = None


class WatchJobResponse(BaseModel):
    status: str
    data: WatchJob
    usage: Optional[UsageBlock] = None


class ExtractVideoJobResponse(BaseModel):
    status: str
    data: ExtractVideoJob
    usage: Optional[UsageBlock] = None


class TweetStatementJobResponse(BaseModel):
    status: str
    data: TweetStatementJob
    usage: Optional[UsageBlock] = None


# --- Webhooks ---


class WebhookEventData(BaseModel):
    task_id: Optional[str] = Field(None, alias="task_id")
    task_status: Optional[str] = Field(None, alias="task_status")
    job_type: Optional[str] = Field(None, alias="job_type")
    check_status_url: Optional[str] = Field(None, alias="check_status_url")
    # For TikTok events this is a summary, not the videos:
    # ``{"stats": {...}, "download_url_available": bool}``.
    result: Optional[Dict[str, Any]] = None
    result_truncated: Optional[bool] = Field(None, alias="result_truncated")
    # ``extract_video.completed`` only; sent even when ``result_truncated`` is true.
    video_info: Optional[Dict[str, Any]] = Field(None, alias="video_info")
    # ``extract_video.completed`` only, when the request had no schema.
    extraction_schema: Optional[Dict[str, Any]] = Field(None, alias="schema")
    # ``extract_video.completed`` only: the moments each value of ``result`` comes from.
    evidence: Optional[Dict[str, List[FieldEvidence]]] = None
    error: Optional[AsyncJobError] = None


class WebhookEvent(BaseModel):
    """JSON body POSTed to your ``webhook_url`` when a job reaches a terminal state.

    ``type`` is e.g. ``"transcribe.completed"`` or ``"tiktok_search.failed"``.
    When ``data.result_truncated`` is true (result over 256 KB), fetch the
    result by polling ``data.task_id`` instead. TikTok events only carry a
    summary in ``data.result`` (``stats`` and ``download_url_available``); read
    the videos with the job handle.
    """

    id: Optional[str] = None
    type: Optional[str] = None
    created_at: Optional[str] = Field(None, alias="created_at")
    api_version: Optional[str] = Field(None, alias="api_version")
    data: Optional[WebhookEventData] = None


class LiveTranscriptionWebhookData(BaseModel):
    """``data`` of a LIVE transcription webhook event.

    ``tiktok_live_transcribe.segments`` (``youtube_live_transcribe.segments``)
    carries ``session_id``, ``platform`` and ``segments``;
    ``tiktok_live_transcribe.ended`` (``youtube_live_transcribe.ended``) carries
    ``session_id``, ``platform`` and the closing state of the session.
    """

    session_id: Optional[str] = Field(None, alias="session_id")
    # ``"tiktok"`` or ``"youtube"``: the session's platform.
    platform: Optional[str] = None
    # ``segments`` events: the final sentences since the previous delivery, in order.
    segments: Optional[List[LiveTranscriptSegment]] = None
    # ``ended`` events: ``"ended"`` or ``"failed"``.
    status: Optional[str] = None
    end_reason: Optional[str] = Field(None, alias="end_reason")
    error: Optional[LiveTranscriptionError] = None
    duration_seconds: Optional[float] = Field(None, alias="duration_seconds")
    segments_count: Optional[int] = Field(None, alias="segments_count")
    ended_at: Optional[datetime] = Field(None, alias="ended_at")


class LiveTranscriptionWebhookEvent(WebhookEvent):
    """JSON body POSTed to the ``webhook_url`` of a LIVE transcription session.

    ``type`` is ``"tiktok_live_transcribe.segments"`` (the final sentences
    since the previous delivery) or ``"tiktok_live_transcribe.ended"`` (sent
    once, when the session is over); ``"youtube_live_transcribe.segments"``
    and ``"youtube_live_transcribe.ended"`` for a YouTube live. Signed like
    every webhook; the ``X-VidNavigator-Task-Id`` header holds the session id.
    :func:`~vidnavigator.construct_webhook_event` returns this class for these
    four types.
    """

    data: Optional[LiveTranscriptionWebhookData] = None  # type: ignore[assignment]


class LiveWatchWebhookData(BaseModel):
    """``data`` of a LIVE watch webhook event.

    ``tiktok_live_watch.scenes`` (``youtube_live_watch.scenes``) carries
    ``session_id``, ``platform`` and ``scenes``; ``tiktok_live_watch.ended``
    (``youtube_live_watch.ended``) carries ``session_id``, ``platform`` and the
    closing state of the session.
    """

    session_id: Optional[str] = Field(None, alias="session_id")
    # ``"tiktok"`` or ``"youtube"``: the session's platform.
    platform: Optional[str] = None
    # ``scenes`` events: the scenes since the previous delivery, in order.
    scenes: Optional[List[LiveScene]] = None
    # ``ended`` events: ``"ended"`` or ``"failed"``.
    status: Optional[str] = None
    end_reason: Optional[str] = Field(None, alias="end_reason")
    error: Optional[LiveWatchError] = None
    duration_seconds: Optional[float] = Field(None, alias="duration_seconds")
    billed_seconds: Optional[float] = Field(None, alias="billed_seconds")
    scenes_count: Optional[int] = Field(None, alias="scenes_count")
    ended_at: Optional[datetime] = Field(None, alias="ended_at")


class LiveWatchWebhookEvent(WebhookEvent):
    """JSON body POSTed to the ``webhook_url`` of a LIVE watch session.

    ``type`` is ``"tiktok_live_watch.scenes"`` (the scenes since the previous
    delivery) or ``"tiktok_live_watch.ended"`` (sent once, when the session is
    over); ``"youtube_live_watch.scenes"`` and ``"youtube_live_watch.ended"``
    for a YouTube live. Signed like every webhook; the
    ``X-VidNavigator-Task-Id`` header holds the session id.
    :func:`~vidnavigator.construct_webhook_event` returns this class for these
    four types.
    """

    data: Optional[LiveWatchWebhookData] = None  # type: ignore[assignment]


class FileNamespacesData(BaseModel):
    namespace_ids: Optional[List[str]] = Field(None, alias="namespace_ids")
    namespaces: Optional[List[NamespaceRef]] = None


class FileNamespacesResponse(BaseModel):
    """Response from PUT /file/{file_id}/namespaces with updated assignments."""

    status: str
    message: Optional[str] = None
    data: Optional[FileNamespacesData] = None


class MessageResponse(BaseModel):
    """Generic success responses with status + message (namespaces rename/delete)."""

    status: str
    message: Optional[str] = None


# --- Usage Schemas ---


class ActivityCount(BaseModel):
    used: float
    unit: Optional[str] = None


class CreditsInfo(BaseModel):
    monthly_total: Union[float, str]
    monthly_remaining: Union[float, str]
    purchased: float


class CapacityMetric(BaseModel):
    used: int
    limit: Union[int, str]
    remaining: Union[int, str]
    percentage: float


class StorageUsage(BaseModel):
    used_bytes: int
    used_formatted: str
    limit_bytes: Union[int, str]
    limit_formatted: str
    remaining_bytes: Union[int, str]
    remaining_formatted: str
    percentage: float


class UsagePeriod(BaseModel):
    # None when the account has no subscription period.
    start: Optional[str] = None
    end: Optional[str] = None


class BillingPeriod(BaseModel):
    # None when the account has no subscription period.
    start: Optional[str] = None
    end: Optional[str] = None
    interval: Optional[str] = None


class Subscription(BaseModel):
    plan_id: Optional[str] = None
    plan_name: Optional[str] = None
    interval: Optional[str] = None
    status: Optional[str] = None
    cancel_at_period_end: Optional[bool] = None


class UsageDetails(BaseModel):
    standard_request: Optional[ActivityCount] = None
    residential_request: Optional[ActivityCount] = None
    search_request: Optional[ActivityCount] = None
    analysis_request: Optional[ActivityCount] = None
    transcription_hour: Optional[ActivityCount] = None
    # Hours of video watched by watch_video and by include_scenes (unit "hours").
    watch_hour: Optional[ActivityCount] = None
    # Frames analyzed (unit "frames"): the former unit of watch_video, replaced by
    # watch_hour; past charges of the current period still carry it.
    frame_analysis: Optional[ActivityCount] = None
    # Hours of video whose scenes were analysed (unit "hours").
    scene_analysis_hour: Optional[ActivityCount] = None
    # Hours of TikTok and YouTube LIVE transcribed in real time (unit "hours").
    live_transcription_hour: Optional[ActivityCount] = None
    # Hours of TikTok and YouTube LIVE watched in real time (unit "hours").
    live_watch_hour: Optional[ActivityCount] = None


class UsageData(BaseModel):
    usage_period: Optional[UsagePeriod] = None
    billing_period: Optional[BillingPeriod] = None
    subscription: Optional[Subscription] = None
    credits: Optional[CreditsInfo] = None
    usage: Optional[UsageDetails] = None
    channels_indexed: Optional[CapacityMetric] = Field(None, alias="channels_indexed")
    storage: Optional[StorageUsage] = None
    generated_at: Optional[str] = None


class UsageResponse(BaseModel):
    status: str
    data: UsageData


class HealthResponse(BaseModel):
    status: str
    message: Optional[str] = None
    version: Optional[str] = None
    endpoints: Optional[List[HealthEndpoint]] = None
