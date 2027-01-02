# VidNavigator Python SDK

The official Python client for the [VidNavigator Developer API](https://docs.vidnavigator.com): transcribe, watch, search, and extract structured data from video and audio at scale.

[![PyPI version](https://img.shields.io/pypi/v/vidnavigator)](https://pypi.org/project/vidnavigator/)
[![Python](https://img.shields.io/pypi/pyversions/vidnavigator)](https://pypi.org/project/vidnavigator/)
[![License](https://img.shields.io/pypi/l/vidnavigator)](https://github.com/vidnavigator/vidnavigator-python/blob/main/LICENSE)

---

## Contents

- [Installation](#installation) · [Authentication](#authentication) · [Quick start](#quick-start) · [Which method should I use?](#which-method-should-i-use)
- **Online videos:** [Transcripts](#transcripts) · [Watch](#watch) · [Structured extraction](#structured-extraction) · [Tweet claim analysis](#tweet-claim-analysis)
- **Long-running work:** [Background jobs](#background-jobs) · [Recipes](#recipes) · [Async client](#async-client) · [Webhooks](#webhooks)
- **YouTube:** [Search results, live broadcasts and channel videos, without AI](#youtube-lists) · [One live and its chat](#youtube-live-info) · [Search with AI analysis (`analyze=True`)](#search-youtube) · [LIVE transcription](#youtube-live-transcription) · [LIVE watch](#youtube-live-watch)
- **Snapchat:** [Search, hashtags, topics, trending, places, profiles and videos](#snapchat)
- **Facebook:** [Search, posts of a page or a group, one post, comments](#facebook)
- **Instagram:** [Profile, posts, reels, one post, comments, popular reels](#instagram)
- **TikTok:** [Profile videos](#tiktok-profile-videos) · [Keyword search](#tiktok-keyword-search) · [LIVE search](#tiktok-live-search) · [LIVE room](#tiktok-live-room) · [LIVE transcription](#tiktok-live-transcription) · [LIVE watch](#tiktok-live-watch)
- **Your own files:** [Semantic search](#semantic-search) · [File uploads](#file-uploads) · [Namespaces](#namespaces)
- **Reference:** [Per-call usage](#per-call-usage) · [Usage & billing](#usage--billing) · [Error handling](#error-handling) · [Configuration](#configuration) · [Upgrading to 5.0](#whats-new-in-500) · [Upgrading to 4.0](#whats-new-in-400) · [Upgrading to 3.0](#upgrading-to-30) · [Upgrading from 1.x](#upgrading-from-1x)

---

## What You Can Do

| Capability | Online Videos | Uploaded Files |
|---|:---:|:---:|
| Transcripts (segments with timestamps or plain text) | Yes | Yes |
| Scenes: what a video shows, with the text on screen | Yes | Yes |
| Structured data extraction: a summary, answers to questions, or the fields of your JSON Schema | Yes | Yes |
| Semantic search across content | Yes (YouTube) | Yes |
| YouTube search results, broadcasts live now and a channel's videos, as YouTube lists them | Yes | -- |
| One YouTube live: live or not, its viewers, and the latest messages of its chat | Yes | -- |
| File upload, storage, and management | -- | Yes |
| Namespace organization and scoped search | -- | Yes |
| Snapchat Spotlight videos, profiles and places, without AI | Yes | -- |
| Facebook public posts (search, pages, groups) and their comments, without AI | Yes | -- |
| Instagram profiles, their posts and reels, comments, and the popular reels of a keyword, without AI | Yes | -- |
| TikTok profile videos, keyword search and LIVE search | Yes | -- |
| TikTok and YouTube LIVE transcription in real time | Yes | -- |
| TikTok and YouTube LIVE watch in real time: scenes, with the text on screen | Yes | -- |
| Tweet claim analysis | Yes | -- |
| Background jobs for long media, with optional signed webhooks | Yes | -- |

## Supported Platforms

| Platform | Transcript | Transcribe (speech-to-text) | Watch (scenes) | Carousel |
|----------|:----------:|:---------------------------:|:--------------:|:--------:|
| YouTube | Yes | Yes | Yes | - |
| Instagram Reels | - | Yes | Yes | Yes |
| Instagram Posts | - | Yes | Yes | Yes (`all_videos`) |
| TikTok | Yes | Yes | Yes | - |
| X / Twitter | Yes | Yes | Yes | - |
| Vimeo | Yes | Yes | Yes | - |
| Facebook | Yes | Yes | Yes | - |
| Dailymotion | Yes | Yes | Yes | - |
| Loom | Yes | Yes | Yes | - |
| Snapchat | Yes, when Snapchat has a transcript | Yes | Yes | Yes (highlights: `img_index`, `all_videos`) |
| Rumble | Yes | Yes | Yes | - |
| Uploaded files | Yes | Yes | Yes, for a video file ([`watch_file`](#scenes-of-a-file)) | - |
| Direct link to a public audio or video file | - | Yes | Yes, for a video file | - |

> **Transcript** = fast extraction of the platform's own captions, via `get_transcript`. **Transcribe** = speech-to-text by AI models, via `transcribe_video`. Use it when captions are unavailable. **Watch** = what the video shows, scene by scene, next to its transcript, via `watch_video`.

A direct link to a file, such as `https://example.com/recordings/meeting.mp4`, is passed as `video_url`, like the URL of any other video. `extract_video_data` takes it too. To have the file among [your own files](#upload-from-a-link), give its link to `upload_file` instead.

**Supported upload formats:** mp4, webm, mov, avi, wmv, flv, mkv, m4a, mp3, mpeg, mpga, wav.

**Fully typed:** every response is a Pydantic model with IDE autocompletion. Compatible with both Pydantic v1 and v2.

---

## Installation

```bash
pip install vidnavigator
```

For the [asyncio client](#async-client), install the `async` extra, which adds [`httpx`](https://pypi.org/project/httpx/):

```bash
pip install "vidnavigator[async]"
```

Requires Python 3.8+.

---

## Authentication

```python
from vidnavigator import VidNavigatorClient

# Pass your API key directly
client = VidNavigatorClient(api_key="YOUR_API_KEY")

# Or set the environment variable and the client picks it up automatically
# export VIDNAVIGATOR_API_KEY=your_key_here
client = VidNavigatorClient()
```

Get your API key at [vidnavigator.com](https://vidnavigator.com).

---

## Quick Start

```python
from vidnavigator import VidNavigatorClient

client = VidNavigatorClient()

# 1. Captions of a YouTube video
resp = client.get_transcript(video_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ", transcript_text=True)
print(resp.data.transcript)

# 2. Speech-to-text for a video without captions (any length)
resp = client.transcribe_video(video_url="https://www.instagram.com/reel/C86ZvEaqRmo/", transcript_text=True)
print(resp.data.transcript)

# 3. Structured data from a video (a JSON Schema, or just what_to_extract="...")
resp = client.extract_video_data(
    video_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    schema={"type": "object", "properties": {"mood": {"type": "string", "description": "Overall mood in one word"}}},
)
print(resp.data)  # {"mood": "upbeat"}

# 4. What a video shows, scene by scene, next to what it says
resp = client.watch_video(video_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ")
for scene in resp.data.scenes:
    print(scene.start, scene.end, scene.description, scene.on_screen_text)
```

---

## Which Method Should I Use?

| I want to... | Use | Returns |
|---|---|---|
| Get the captions of a video (fast, cheap) | `get_transcript` | immediately |
| Transcribe audio when there are no captions (Instagram, TikTok, ...) | `transcribe_video` | when the job finishes |
| Get a transcript in another language | `get_transcript(..., translate_to="fr")` or `transcribe_video(..., translate_to="fr")` | as the method |
| See what a video shows, scene by scene, with its transcript | `watch_video` | when the job finishes |
| Summarize a video or ask a question about it | `extract_video_data(..., what_to_extract="...")` | when the job finishes |
| Answer from what a video shows as well (text on screen, little or no speech) | `extract_video_data(..., include_scenes=True)` | when the job finishes |
| Pull specific fields out of a video into a `dict` | `extract_video_data` | when the job finishes |
| Analyze the claim made in a tweet | `get_tweet_statement` | when the job finishes |
| List a TikTok profile's videos | `scrape_tiktok_profile` | when the job finishes |
| Search TikTok by keyword | `search_tiktok` | when the job finishes |
| Find TikTok LIVE rooms broadcasting now, with their stream URLs | `search_tiktok_live` | when the job finishes |
| Check one TikTok LIVE room or streamer, with its latest comments | `get_tiktok_live_room` | immediately |
| Transcribe a TikTok LIVE while it is on air | `start_tiktok_live_transcription`, then `stream_tiktok_live_transcription_events` | each sentence as it is said |
| Transcribe a YouTube live while it is on air | `start_youtube_live_transcription`, then `stream_youtube_live_transcription_events` | each sentence as it is said |
| Know what a TikTok LIVE shows while it is on air | `start_tiktok_live_watch`, then `stream_tiktok_live_watch_events` | each scene as it is written |
| Know what a YouTube live shows while it is on air | `start_youtube_live_watch`, then `stream_youtube_live_watch_events` | each scene as it is written |
| Search YouTube: its own results, without AI, page by page | `search_youtube` | immediately |
| The same YouTube search, each video found analysed against your query and ranked | `search_youtube(..., analyze=True)` | immediately |
| List the YouTube broadcasts live now for a keyword | `list_youtube_live` | immediately |
| Check one YouTube live or channel, with the latest messages of its chat | `get_youtube_live_info` | immediately |
| Search Snapchat, or read a hashtag, topic, trending feed, place, profile or Spotlight video | `search_snapchat`, `get_snapchat_hashtag_videos`, `get_snapchat_topic_videos`, `get_snapchat_trending_videos`, `get_snapchat_place_snaps`, `get_snapchat_profile`, `get_snapchat_video` | immediately |
| Search Facebook's public posts by keyword | `search_facebook` | immediately |
| List the posts of a Facebook page, public profile or public group | `list_facebook_posts` | immediately |
| Get one Facebook post, or its comments with their replies | `get_facebook_post`, `list_facebook_comments` | immediately |
| Get an Instagram profile, or list its posts or its reels | `get_instagram_profile`, `list_instagram_posts`, `list_instagram_reels` | immediately |
| Get one Instagram post or reel, or its comments | `get_instagram_post`, `list_instagram_comments` | immediately |
| Find the popular Instagram reels of a keyword | `search_instagram` | immediately |
| List the videos of a YouTube channel | `list_youtube_channel_videos` | immediately |
| Work with your own audio/video files | `upload_file`, then `get_file`, `watch_file`, `extract_file_data`, `search_files` | immediately |
| Process **many** videos at once | the `submit_*` version of a job method | a job handle, right away |
| Call the API from asyncio code (FastAPI, aiohttp, bots, agents) | [`AsyncVidNavigatorClient`](#async-client) | the same results, awaited |

"When the job finishes" methods run as [background jobs](#background-jobs). They block until the result is ready, however long the media is. Each one also has a `submit_*` version that returns immediately.

---

## Transcripts

### Captions from any supported platform

A single `get_transcript` method handles every supported platform (YouTube, Vimeo, X/Twitter, TikTok, Facebook, Dailymotion, Loom, Snapchat, etc.). The API detects the platform from the URL. **Note:** Instagram has no captions, so use `transcribe_video` instead.

```python
resp = client.get_transcript(
    video_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
)

print(resp.data.video_info.title)
# "Rick Astley - Never Gonna Give You Up (Official Music Video)"

for segment in resp.data.transcript:
    print(f"[{segment.start:.1f}s] {segment.text}")
# [0.0s] We're no strangers to love
# [3.2s] You know the rules and so do I
# ...
```

Pass `transcript_text=True` to get one plain string instead of segments:

```python
resp = client.get_transcript(video_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ", transcript_text=True)
print(resp.data.transcript)
# "We're no strangers to love. You know the rules and so do I..."
```

`get_transcript` parameters:

| Parameter | Type | Description |
|---|---|---|
| `video_url` | `str` | URL of the video |
| `language` | `str` | ISO 639-1 language code (e.g. `"en"`, `"fr"`) |
| `transcript_text` | `bool` | Return the transcript as a single string instead of segments |
| `translate_to` | `str` | Also return the transcript in this language, in `translation` (2-letter code, such as `"fr"`). See [Translate a transcript](#translate-a-transcript). |
| `metadata_only` | `bool` | Return only video metadata, no transcript |
| `fallback_to_metadata` | `bool` | Return metadata with an empty transcript instead of raising `NotFoundError` when no captions exist |
| `include_usage` | `bool` | Attach a per-call `usage` block (see [Per-call usage](#per-call-usage)) |

### Speech-to-text

For videos without captions, `transcribe_video` runs speech-to-text. It runs as a [background job](#background-jobs): the call submits the video, waits until the transcript is ready, and returns it. Long videos work the same way as short ones.

```python
resp = client.transcribe_video(video_url="https://www.instagram.com/reel/C86ZvEaqRmo/")

print(resp.data.video_info.title)
for segment in resp.data.transcript:
    print(f"[{segment.start:.1f}s] {segment.text}")
```

For Instagram carousel posts, pick one video with `?img_index=N` in the URL, or transcribe all of them:

```python
resp = client.transcribe_video(
    video_url="https://www.instagram.com/p/ABC123/",
    all_videos=True,
)

print(resp.data.carousel_info.video_count)
for video in resp.data.videos:
    print(f"Video {video.index} ({video.status}): {video.transcript}")
```

To know which voice says what, pass `include_speakers=True`: each segment then has a `speaker` label.

```python
resp = client.transcribe_video(
    video_url="https://www.tiktok.com/@example_user/video/7300000000000000000",
    include_speakers=True,
)

for segment in resp.data.transcript:
    print(f"{segment.speaker}: {segment.text}")
# A: Welcome back. Who is with us today?
# B: Hi, thanks for having me.
```

When the speakers could not be told apart, the transcript comes without labels and `resp.data.speakers_error` is set (`speakers_not_available`).

`transcribe_video` parameters:

| Parameter | Type | Description |
|---|---|---|
| `video_url` | `str` | URL of the video (`?img_index=N` selects one video of an Instagram carousel) |
| `transcript_text` | `bool` | Return the transcript as a single string instead of segments |
| `all_videos` | `bool` | Carousel posts only: transcribe every video. Returns `carousel_info` and `videos` instead of `video_info` and `transcript`. |
| `include_speakers` | `bool` | Add a `speaker` label (`A`, `B`...) to each segment. It tells voices apart, it does not identify people. With `transcript_text`, the text has one line per speaker turn, each starting with its label (`A: ...`). |
| `translate_to` | `str` | Also return the transcript in this language, in `translation` (2-letter code, such as `"fr"`). See [Translate a transcript](#translate-a-transcript). |
| `include_usage` | `bool` | Attach a `usage` block to the result |
| `webhook_url` | `str` | Optional; see [Webhooks](#webhooks) |
| `timeout` | `float` | Seconds to wait for the job (default 3600; `None` waits indefinitely). See [Timeouts](#timeouts-never-lose-the-task_id). |

### Translate a transcript

Pass `translate_to` to `get_transcript` or `transcribe_video` to also get the transcript in another language. `transcript` stays in the language of the video, and `translation` holds the other one:

```python
resp = client.get_transcript(video_url="https://www.youtube.com/watch?v=VIDEO_ID", translate_to="fr")

if resp.data.translation:
    for segment in resp.data.translation.transcript:
        print(f"[{segment.start:.1f}s] {segment.text}")
    # [0.0s] Bonjour à tous.
elif resp.data.translation_error:
    print(resp.data.translation_error.error)  # e.g. "translation_not_available"
```

- **One segment for each segment:** the translation has the times and the `speaker` of the original, so it can be used as subtitles. With `transcript_text=True`, both are one text.
- **`translation.source_language`** is the main language of the video, `None` when it could not be told. When it is the language you ask for, `translation` holds the words of the video as they are.
- **A translation never costs you the transcript.** When it could not be made, the call succeeds, `translation` is `None` and `translation_error` says why: `translation_not_available` (try again later) or `insufficient_credits`.
- **All the videos of a post:** with `all_videos=True`, each video has its own `translation`.
- **Languages:** `ar`, `bg`, `bn`, `ca`, `cs`, `da`, `de`, `el`, `en`, `es`, `fa`, `fi`, `fr`, `gu`, `he`, `hi`, `hr`, `hu`, `id`, `it`, `ja`, `kn`, `ko`, `ml`, `mr`, `ms`, `nl`, `no`, `pa`, `pl`, `pt`, `ro`, `ru`, `sk`, `sv`, `sw`, `ta`, `te`, `th`, `tl`, `tr`, `uk`, `ur`, `vi`, `zh`. Another code raises `BadRequestError` with `error_code == "invalid_translate_to"`, and nothing is billed.

What a translation is billed: see the [documentation](https://docs.vidnavigator.com/api-reference/usage-costs).

### Captions first, speech-to-text as a fallback

Captions are faster and cheaper than speech-to-text, so a common pattern is to try them first:

```python
from vidnavigator import BadRequestError, NotFoundError

def best_transcript(url):
    try:
        return client.get_transcript(video_url=url, transcript_text=True).data.transcript
    except (NotFoundError, BadRequestError):  # no captions, or a platform without captions
        return client.transcribe_video(video_url=url, transcript_text=True).data.transcript
```

---

## Watch

`watch_video` reads what a video **shows**, next to what it says. The result holds the transcript and a list of scenes: for each one, when it starts and ends, a description of the picture, and the text readable on screen. It works with every platform `get_transcript` and `transcribe_video` support, and runs as a [background job](#background-jobs).

```python
resp = client.watch_video(video_url="https://www.tiktok.com/@nasa/video/7300000000000000000")

for scene in resp.data.scenes:
    print(f"[{scene.start:.0f}s - {scene.end:.0f}s] {scene.description}")
    if scene.on_screen_text:
        print(f"    on screen: {scene.on_screen_text}")
# [4s - 12s] A presenter stands in front of a world map and points at Europe.
#     on screen: BREAKING NEWS

for segment in resp.data.transcript or []:
    print(f"[{segment.start:.1f}s] {segment.text}")

print(resp.data.frames_analyzed)  # number of frames that were analyzed
```

The transcript comes from the platform's captions when it has them, and from speech-to-text otherwise. A YouTube video without captions is transcribed from its audio, like the others. A video without speech is not an error: `transcript` is empty, `transcript_error` says why, and the scenes are returned.

```python
resp = client.watch_video(video_url=url)
if resp.data.transcript_error:
    print(resp.data.transcript_error.error)  # e.g. "transcript_not_available"
print(len(resp.data.scenes), "scenes")
```

To know which voice says what, pass `include_speakers=True`: each segment of the transcript then has a `speaker` label. The scenes are not changed.

```python
resp = client.watch_video(
    video_url="https://www.tiktok.com/@example_user/video/7300000000000000000",
    include_speakers=True,
)

for segment in resp.data.transcript:
    print(f"{segment.speaker}: {segment.text}")
# A: Welcome back. Who is with us today?
# B: Hi, thanks for having me.
```

The transcript then always comes from speech-to-text, even when the video has captions. When the speakers could not be told apart, the transcript comes without labels and `resp.data.speakers_error` is set (`speakers_not_available`).

`watch_video` parameters:

| Parameter | Type | Description |
|---|---|---|
| `video_url` | `str` | URL of the video (`?img_index=N` selects one video of an Instagram carousel or a Snapchat highlight) |
| `include_transcript` | `bool` | Default `True`. `False` returns the scenes only (`transcript` is `None`). |
| `transcript_text` | `bool` | Return the transcript as a single string instead of segments |
| `include_speakers` | `bool` | Add a `speaker` label (`A`, `B`...) to each segment of the transcript. It tells voices apart, it does not identify people. The transcript then always comes from speech-to-text. With `transcript_text`, the text has one line per speaker turn, each starting with its label (`A: ...`). Ignored with `include_transcript=False`. |
| `include_usage` | `bool` | Attach a `usage` block to the result; the hours of video watched are its `watch_hour` charge. Prices: see the [documentation](https://docs.vidnavigator.com/api-reference/usage-costs). |
| `webhook_url` | `str` | Optional; see [Webhooks](#webhooks) |
| `timeout` | `float` | Seconds to wait for the job (default 3600; `None` waits indefinitely). See [Timeouts](#timeouts-never-lose-the-task_id). |

To start it without waiting, use the handle, as for any background job:

```python
job = client.watch.submit(video_url=url)                  # or client.submit_watch_video(...)
print(job.task_id)

resp = job.result(include_usage=True)                     # waits if needed
print(resp.usage.charge_for("watch_hour").quantity)       # hours of video charged

job = client.watch.resume(saved_task_id)                  # the same handle, later
```

Errors worth handling: `NotFoundError` with `error_code == "frames_not_available"` (a live stream, or a clip of a few seconds, has no picture to read; for a LIVE that is on air, see [TikTok](#tiktok-live-watch) and [YouTube](#youtube-live-watch) LIVE watch) and `BadRequestError` with `error_code == "video_too_long"` (videos longer than 2 hours are not accepted, except on YouTube).

---

## Structured Extraction

Say what you want from a video, in plain words with `what_to_extract`, as a standard JSON Schema, or both, and the API fills it in from what the video says and, with `include_scenes=True`, what it shows. Use it for a summary or the answer to a question as much as for building pipelines, populating databases, or feeding downstream systems.

### Summarize a video or ask a question about it

```python
resp = client.extract_video_data(
    video_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    what_to_extract="A three-sentence summary and the answer to: what is the main message of this song?",
)
print(resp.data)
# e.g. {"summary": "The song is a declaration of unwavering commitment...",
#       "main_message": "A promise to never give up on someone..."}
```

The fields are named for you, and `resp.extraction_schema` holds the schema written for them (see [Without a schema](#without-a-schema)). To get the same fields every time, name them in a schema, with what you want in each `description`:

```python
resp = client.extract_video_data(
    video_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    schema={
        "type": "object",
        "properties": {
            "summary": {"type": "string", "description": "A three-sentence summary of the video"},
            "answer": {"type": "string", "description": "The answer to: what is the main message of this song?"},
            "people": {
                "type": "array",
                "description": "The people who appear or are mentioned, each with their role",
                "items": {"type": "string"},
            },
            "key_subjects": {
                "type": "array",
                "description": "The main subjects of the video",
                "items": {"type": "string"},
            },
        },
    },
)
print(resp.data["summary"])
print(resp.data["answer"])
```

### From an online video

```python
resp = client.extract_video_data(
    video_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    schema={
        "type": "object",
        "properties": {
            "mood": {"type": "string", "description": "Overall mood of the video in one word"},
            "main_topics": {
                "type": "array",
                "description": "List of main topics discussed",
                "items": {"type": "string"},
            },
            "has_spoken_lyrics": {
                "type": "boolean",
                "description": "Whether the video contains spoken or sung lyrics",
            },
        },
    },
    what_to_extract="Focus on the tone and content of the lyrics.",
)

print(resp.data)
# {"mood": "upbeat", "main_topics": ["love", "commitment"], "has_spoken_lyrics": True}
```

`extract_video_data` runs as a [background job](#background-jobs). With `transcribe=True` (the default), a video without captions (Instagram, TikTok, Facebook, ...) is transcribed first, however long it is. YouTube videos rely on their captions. Set `transcribe=False` to never run speech-to-text.

The extracted fields are in `resp.data`, and the video's metadata in `resp.video_info`.

With `include_scenes=True` the fields can also be filled from what the video shows, not only from what is said:

```python
resp = client.extract_video_data(
    video_url="https://www.dailymotion.com/video/x84243e",
    schema={
        "type": "object",
        "properties": {
            "dish": {"type": "string", "description": "Name of the dish"},
            "ingredients": {
                "type": "array",
                "description": "Every ingredient, with its quantity",
                "items": {"type": "string"},
            },
        },
    },
    include_scenes=True,
)
print(resp.data["ingredients"])  # read from the text on screen: this video only has music
print(resp.frames_analyzed)      # 30
```

Ask for the scenes when the answer may be on screen rather than spoken (the quantities of a recipe, a price, a slide, a caption), or when the video has little or no speech. When the video has no transcript, or no picture to read, the fields are extracted from the other source and `resp.transcript_error` or `resp.scenes_error` says why.

Add `include_transcript=False` when only what is shown matters: the fields are then extracted from the scenes alone, and what is said is neither fetched nor transcribed. A picture that cannot be read then raises the error `watch_video` raises.

What the scenes are billed: see the [documentation](https://docs.vidnavigator.com/api-reference/usage-costs).

### Schema format

`schema` is a standard JSON Schema whose root is an object. Give each property a `type` and a `description` (what to put in it). A schema can have at most 10 fields per level and 3 levels of nesting.

| `type` | Extra keys | Example value |
|---|---|---|
| `string`, `number`, `integer`, `boolean` | -- | `"upbeat"`, `4.5`, `3`, `True` |
| any of them with `enum` | `enum`: the allowed values | `"positive"` |
| `array` | `items`: the schema of one element | `["love", "commitment"]` |
| `object` | `properties`: the sub-fields | `{"name": "Rick", "role": "singer"}` |

```python
schema = {
    "type": "object",
    "properties": {
        "sentiment": {
            "type": "string",
            "description": "Overall sentiment of the video",
            "enum": ["positive", "negative", "neutral"],
        },
        "speaker": {
            "type": "object",
            "description": "The main speaker or singer",
            "properties": {
                "name": {"type": "string", "description": "Their name"},
                "role": {"type": "string", "description": "Their role in the video"},
            },
        },
        "key_takeaway": {"type": "string", "description": "The single most important takeaway"},
    },
}
```

A Pydantic model works as it is: pass `schema=MyModel.model_json_schema()` (its `$defs` and nullable fields are understood). `required` and `additionalProperties` change nothing: a field the video does not give comes back as `None`.

An invalid schema raises `BadRequestError` with `error_code == "invalid_schema"` **before** anything is transcribed or billed.

### Without a schema

Say what you want in plain words with `what_to_extract` alone. The schema is written for you and comes back on `resp.extraction_schema`: pass it as `schema` next time to get the same fields.

```python
resp = client.extract_video_data(
    video_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    what_to_extract="The mood of the song and every topic it touches on",
)
print(resp.data)               # {"mood": "upbeat", "topics": ["love", "commitment"]}
print(resp.extraction_schema)  # {"type": "object", "properties": {"mood": {...}, "topics": {...}}, ...}
```

### Where each value comes from

Every extraction says, beside `data`, the moments of the video each value was taken from: `resp.evidence` maps a field to its moments, each with `start` and `end` in seconds and `in_` (JSON key `in`): `"speech"` (said), `"picture"` (shown or written on screen, with `include_scenes=True`) or `"post"` (the post's own text, without times). A field left empty has no entry.

```python
for moment in resp.evidence.get("topics", []):
    print(moment.in_, moment.start, moment.end)   # speech 12.5 31.0
```

### From a schema file

Keep schemas in JSON or YAML files and pass `schema_file` instead of `schema`:

```yaml
# meeting-schema.yaml
type: object
properties:
  action_items:
    type: array
    description: Action items mentioned in the meeting
    items:
      type: string
  decisions_made:
    type: array
    description: Key decisions that were agreed upon
    items:
      type: string
```

```python
resp = client.extract_video_data(video_url="...", schema_file="./meeting-schema.yaml")
```

### From an uploaded file

```python
resp = client.extract_file_data(
    file_id="your_file_id",
    schema_file="./meeting-schema.yaml",  # or schema={...}
    what_to_extract="Extract action items and deadlines.",
)
print(resp.data)
```

`what_to_extract` alone summarizes a file or answers a question about it, as for a video:

```python
resp = client.extract_file_data(
    file_id="your_file_id",
    what_to_extract="A short summary and the answer to: what are the key action items of this meeting?",
)
```

`include_scenes=True` also uses what the file shows, once its scenes have been analyzed: see [Scenes of a file](#scenes-of-a-file). Add `include_transcript=False` to extract from the scenes alone.

### Token usage

```python
resp = client.extract_video_data(
    video_url="...",
    schema={"type": "object", "properties": {"summary": {"type": "string", "description": "One-line summary"}}},
    include_usage=True,
)
tokens = resp.usage.analysis_tokens
print(f"LLM tokens: {tokens.total_tokens} (prompt {tokens.prompt_tokens}, completion {tokens.completion_tokens})")
```

---

## Tweet Claim Analysis

```python
resp = client.get_tweet_statement(tweet_id="1585841080431321088")

print(resp.data.final_statement)    # the core claim, in the author's voice
print(resp.data.detailed_analysis)  # claim, context, evidence and stance
print(resp.data.claim_type, resp.data.intent, resp.data.tone)
print(resp.data.topics, resp.data.entities)
print(resp.data.tweet_media_summary)  # summary of attached video/images, if any
```

Videos attached to the tweet (or to the tweet it quotes) are transcribed in full, so this runs as a [background job](#background-jobs) too. `claim_type`, `intent`, `tone`, `emotion` and `authority` are based on the original tweet text only.

With `include_scenes=True`, what the tweet's video and the quoted tweet's video **show** (their scenes, with the text readable on screen) is read as well and used with their transcripts, so a video without speech is summarized from its picture:

```python
resp = client.get_tweet_statement(tweet_id="1585841080431321088", include_scenes=True)

print(resp.data.tweet_media_summary)
print(resp.data.frames_analyzed)       # frames read for the scenes
if resp.data.scenes_error:             # a video's picture could not be read:
    print(resp.data.scenes_error.error)  # it was summarized from its transcript alone
```

`include_scenes` is also accepted by `submit_tweet_statement` and `client.tweet_statement.submit(...)`.

---

## Background Jobs

Speech-to-text, watch and TikTok operations run as **background jobs** on the API: submitting one returns a `task_id` immediately, and the result is read by polling. The work happens on VidNavigator's servers, not in your process. The SDK only uses these job endpoints, so media of any length works without special handling.

Each job operation comes in two shapes:

| Operation | Blocking: wait and return the result | Non-blocking: return a job handle |
|---|---|---|
| Speech-to-text | `transcribe_video(...)` | `submit_transcribe_video(...)` |
| Watch (scenes and transcript) | `watch_video(...)` | `submit_watch_video(...)` |
| Structured extraction | `extract_video_data(...)` | `submit_extract_video_data(...)` |
| Tweet claim analysis | `get_tweet_statement(...)` | `submit_tweet_statement(...)` |
| TikTok profile videos | `scrape_tiktok_profile(...)` | `submit_tiktok_profile_scrape(...)` |
| TikTok keyword search | `search_tiktok(...)` | `submit_tiktok_search(...)` |
| TikTok LIVE search | `search_tiktok_live(...)` | `submit_tiktok_live_search(...)` |

Both shapes take the same parameters, except that `include_usage`, `timeout` and (for TikTok) `limit` are passed to `result()` on a handle.

### Operation objects

Each operation is also an object, as in the JavaScript SDK. Call it to wait for the result, use `.submit(...)` for a handle, and `.resume(task_id)` to rebuild a handle later:

```python
result = client.tiktok_search(query="grève", country="fr")      # waits, every result
job = client.tiktok_search.submit(query="grève", country="fr")  # returns a Job right away
job = client.tiktok_search.resume(saved_task_id)                # same handle, later
```

The objects are `client.transcribe`, `client.watch`, `client.extract_video`, `client.tweet_statement`, `client.tiktok_profile`, `client.tiktok_search` and `client.tiktok_live_search`. They take the same parameters as the methods in the table above, and the async client has the same ones (`await client.tiktok_search(...)`).

### Blocking: one call, one result

```python
resp = client.transcribe_video(video_url="https://www.instagram.com/reel/C86ZvEaqRmo/")
print(resp.data.transcript)
```

The call submits the job, polls it until it finishes, and returns the result, raising an exception if the job failed.

### Non-blocking: submit now, collect later

`submit_*` methods return a `Job` handle as soon as the job is accepted:

```python
job = client.submit_transcribe_video(video_url="https://www.instagram.com/reel/C86ZvEaqRmo/")
print(job.task_id)   # "550e8400-e29b-41d4-a716-446655440000", save it
print(job.status())  # "processing"

# ... do other work ...

resp = job.result()  # waits if needed, then returns the same TranscriptResponse as transcribe_video
```

| Member | Description |
|---|---|
| `task_id` | The job's id. Keep it; see [Timeouts](#timeouts-never-lose-the-task_id). |
| `job_type` | `"transcribe"`, `"watch"`, `"extract_video"`, `"tweet_statement"`, `"tiktok_profile"`, `"tiktok_search"` or `"tiktok_live_search"` |
| `status()` | Polls once and returns the `task_status` (`"processing"`, `"completed"` or `"failed"`) |
| `done()` | Polls once; `True` when the job is `completed` or `failed` |
| `result(...)` | Waits, then returns the same object as the blocking method; raises if the job failed |
| `wait(...)` | Waits, then returns the raw poll response: job metadata, the `request` you sent, `webhook` delivery status |
| `refresh()` | Polls once and returns the raw poll response |
| `webhook_url`, `check_status_url`, `data` | What the API returned when the job was submitted |

`result()` and `wait()` accept:

| Argument | Default | Description |
|---|---|---|
| `timeout` | `3600` | Seconds to wait; `None` waits indefinitely |
| `include_usage` | `False` | Attach the job's `usage` block (available once completed) |
| `poll_interval` | `3` | Seconds between polls |
| `fast_start` | `True` | Poll every second for the first 10 seconds, so short clips return quickly |
| `limit`, `cursor` | -- | TikTok jobs only: which page of results to return |
| `raise_on_failure` | `True` | `wait()` only: pass `False` to get a failed job back instead of an exception |

### How polling works

1. **Submit.** One POST; the API answers with a `task_id`. Errors such as insufficient credit are raised here, before any polling.
2. **Poll.** The SDK fetches the job right away, then every second for 10 seconds, then every 3 seconds. It keeps polling until the status is `completed` or `failed`.
3. **Finish.** A completed job is turned into the typed result; a failed job raises the matching exception.

Polling is free. Rate limits: see the [documentation](https://docs.vidnavigator.com/api-reference/rate-limiting). A job's result stays readable for **1 hour after it finishes**, and reading it does not consume it.

### Timeouts: never lose the `task_id`

Blocking calls and `result()` wait up to `timeout` seconds (default one hour). When the timeout passes, they raise `TaskTimeoutError`, but the job **keeps running on the server**. The error carries the `task_id` and a ready-to-use handle:

```python
from vidnavigator import TaskTimeoutError

try:
    resp = client.transcribe_video(video_url=url, timeout=600)
except TaskTimeoutError as exc:
    print("Still running:", exc.task_id)
    resp = exc.job.result()  # keep waiting on the same job
```

Later, or from another process, rebuild the handle from a saved id with `resume_job`:

```python
job = client.resume_job("transcribe", task_id)
if job.done():
    resp = job.result()
```

### Failures

A failed job reports an `error` object with an `error` code, a `message` and an `http_status`. The SDK raises the exception matching that status, so the same `except` clauses work everywhere:

```python
from vidnavigator import BadRequestError, InsufficientCreditsError, VidNavigatorError

try:
    resp = client.transcribe_video(video_url=url)
except InsufficientCreditsError:
    print("Out of transcription credit")
except BadRequestError as exc:
    print(exc.error_code, exc)  # e.g. "unsupported_platform"
except VidNavigatorError as exc:
    print("Job failed:", exc)
```

To inspect a failure without an exception, use `job.wait(raise_on_failure=False)` and read `resp.data.error`. What a failed job is billed: see the [documentation](https://docs.vidnavigator.com/api-reference/usage-costs).

### Submit-time errors

Some errors happen before a job exists. No task is created, so there is nothing to poll:

| Exception | Status | When |
|---|---|---|
| `InsufficientCreditsError` (a `PaymentRequiredError`) | 402 | Not enough credit to start the job (`insufficient_credits`). It can also be raised by `result()` or a blocking call when the job runs out of credit while running. |
| `TooManyActiveJobsError` (subclass of `RateLimitExceededError`) | 429 | Too many jobs already running for your account; retry once some finish ([recipe](#stay-under-the-running-job-limit)) |
| `BadRequestError` | 400 | Invalid parameters, an invalid extraction schema, or a non-public `webhook_url` |

### Result types

| Operation | Returned by the blocking method and by `result()` |
|---|---|
| Transcribe | `TranscriptResponse` (`data.video_info`, `data.transcript`), or `TranscribeAllVideosResponse` with `all_videos=True` |
| Watch | `WatchResponse` (`data.video_info`, `data.transcript`, `data.scenes`, `data.frames_analyzed`) |
| Extract | `ExtractionApiResponse` (`data` is a `dict` matching your schema; `extraction_schema` is the schema written when you gave none) |
| Tweet | `TweetStatementResponse` (`data.final_statement`, `data.detailed_analysis`, ...) |
| TikTok profile / search / LIVE search | `TikTokProfileResponse` / `TikTokSearchResponse` / `TikTokLiveSearchResponse`, with every video / result / room (all pages merged), or one page when you pass `limit` |

---

## Recipes

### Process many videos at once

Submit every job first, then collect the results. Submitting takes a fraction of a second per job, and all the jobs then run **at the same time on the server**:

```python
urls = [
    "https://www.tiktok.com/@a/video/1",
    "https://www.tiktok.com/@b/video/2",
    "https://www.tiktok.com/@c/video/3",
]

jobs = [client.submit_transcribe_video(video_url=url, transcript_text=True) for url in urls]
results = [job.result() for job in jobs]

for url, resp in zip(urls, results):
    print(url, resp.data.transcript[:80])
```

Collecting the results one after the other doesn't slow things down: while you wait on the first job, the others keep running. With jobs that take 60 s, 40 s and 90 s, the whole batch takes about **90 s, the slowest job**. Calling the blocking `transcribe_video` in a loop would take 60 + 40 + 90 = 190 s, because each job would only start after the previous one finished.

If one job may fail without stopping the batch, catch errors per job:

```python
from vidnavigator import VidNavigatorError

for url, job in zip(urls, jobs):
    try:
        print(url, job.result().data.transcript[:80])
    except VidNavigatorError as exc:
        print(url, "failed:", exc.error_code, exc)
```

### Handle results as soon as they finish

`[job.result() for job in jobs]` returns results in submission order. To act on each job the moment it finishes, check them in turn:

```python
import time

pending = list(jobs)
while pending:
    for job in list(pending):
        if job.done():            # one free poll
            handle(job.result())  # already finished: returns immediately
            pending.remove(job)
    time.sleep(3)
```

### Stay under the running-job limit

Your account can only run a certain number of jobs at once. Past that limit, a submit raises `TooManyActiveJobsError` and no task is created. For large batches, keep a bounded number of jobs running and submit the next one when a slot frees up:

```python
import time
from vidnavigator import TooManyActiveJobsError, VidNavigatorError

MAX_RUNNING = 5
queue = list(urls)
running = []  # (url, job) pairs
results, errors = {}, {}

while queue or running:
    # Fill free slots
    while queue and len(running) < MAX_RUNNING:
        try:
            running.append((queue[0], client.submit_transcribe_video(video_url=queue[0])))
            queue.pop(0)
        except TooManyActiveJobsError:
            break  # the account is at its limit; retry after some jobs finish

    # Collect finished jobs
    for url, job in list(running):
        if job.done():
            try:
                results[url] = job.result()
            except VidNavigatorError as exc:
                errors[url] = exc
            running.remove((url, job))

    time.sleep(3)
```

### Survive a restart

A job keeps running if your process stops, and its result stays readable for 1 hour after it finishes. Save the `task_id` when you submit, and resume with `resume_job`:

```python
import json

job = client.submit_extract_video_data(video_url=url, schema=schema)
with open("jobs.json", "w") as f:
    json.dump({"job_type": job.job_type, "task_id": job.task_id}, f)

# ... after a restart ...
with open("jobs.json") as f:
    saved = json.load(f)
resp = client.resume_job(saved["job_type"], saved["task_id"]).result()
```

### Transcribe every video of a TikTok profile

```python
profile = client.scrape_tiktok_profile(profile_url="https://www.tiktok.com/@tiktok", max_posts=20, limit=20)

jobs = [
    client.submit_transcribe_video(video_url=video.url, transcript_text=True)
    for video in profile.data.videos or []
    if video.url
]
for job in jobs:
    print(job.result().data.transcript[:80])
```

### Get notified instead of polling

Pass a `webhook_url` and let VidNavigator call your server when each job finishes. See [Webhooks](#webhooks).

### Run many jobs from asyncio code

With the [async client](#async-client), `asyncio.gather` submits and waits for all jobs concurrently in a single thread:

```python
results = await asyncio.gather(*(client.transcribe_video(video_url=url) for url in urls))
```

---

## Async Client

`AsyncVidNavigatorClient` has the same methods, arguments and return types as `VidNavigatorClient`, as coroutines. Use it from asyncio code such as FastAPI, aiohttp, Discord bots or agent frameworks: while a job is running, waiting uses `asyncio.sleep`, so the event loop keeps serving other work. It needs the `async` extra (`pip install "vidnavigator[async]"`).

```python
import asyncio
from vidnavigator import AsyncVidNavigatorClient

async def main():
    async with AsyncVidNavigatorClient() as client:  # reads VIDNAVIGATOR_API_KEY
        resp = await client.transcribe_video(video_url="https://www.instagram.com/reel/C86ZvEaqRmo/")
        print(resp.data.transcript)

asyncio.run(main())
```

### Many jobs at once

`asyncio.gather` runs every call concurrently. Each job is submitted immediately and polled in the background of the same event loop:

```python
async with AsyncVidNavigatorClient() as client:
    results = await asyncio.gather(
        *(client.transcribe_video(video_url=url, transcript_text=True) for url in urls),
        return_exceptions=True,  # one failed job doesn't cancel the others
    )

for url, resp in zip(urls, results):
    if isinstance(resp, Exception):
        print(url, "failed:", resp)
    else:
        print(url, resp.data.transcript[:80])
```

To cap how many jobs run at once (see [the running-job limit](#stay-under-the-running-job-limit)), wrap each call in an `asyncio.Semaphore`:

```python
limit = asyncio.Semaphore(5)

async def transcribe(url):
    async with limit:
        return await client.transcribe_video(video_url=url)

results = await asyncio.gather(*(transcribe(url) for url in urls))
```

### Job handles

`submit_*` methods return an `AsyncJob`: the same members as [`Job`](#non-blocking-submit-now-collect-later), with `status()`, `done()`, `refresh()`, `wait()` and `result()` as coroutines.

```python
job = await client.submit_extract_video_data(video_url=url, schema=schema)
print(job.task_id)

if not await job.done():
    ...  # do other work
resp = await job.result()
```

Timeouts work as in the sync client: `TaskTimeoutError` carries the `task_id` and an `AsyncJob` handle, so `await exc.job.result()` resumes waiting, and `client.resume_job(job_type, task_id)` rebuilds a handle later.

### In a FastAPI app

Create one client for the app's lifetime and share it across requests:

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
from vidnavigator import AsyncVidNavigatorClient

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.vidnavigator = AsyncVidNavigatorClient()
    yield
    await app.state.vidnavigator.aclose()

app = FastAPI(lifespan=lifespan)

@app.post("/jobs")
async def start_transcription(video_url: str):
    job = await app.state.vidnavigator.submit_transcribe_video(video_url=video_url)
    return {"task_id": job.task_id}

@app.get("/jobs/{task_id}")
async def job_status(task_id: str):
    job = app.state.vidnavigator.resume_job("transcribe", task_id)
    resp = await job.refresh()
    return {"status": resp.data.task_status}
```

### Configuration

```python
import httpx

client = AsyncVidNavigatorClient(
    api_key="YOUR_API_KEY",   # or set VIDNAVIGATOR_API_KEY
    base_url="https://...",   # override for staging / self-hosted
    timeout=60,               # per HTTP request, in seconds (default: 30)
    http_client=httpx.AsyncClient(limits=httpx.Limits(max_connections=20)),  # optional; you close it yourself
)
```

Close the client with `await client.aclose()`, or use `async with`. A client you pass as `http_client` is not closed for you. The [webhook helpers](#webhooks) are plain functions and work unchanged in async code.

---

## Webhooks

A background job can call your server when it finishes. Every job method, blocking or `submit_*`, accepts a `webhook_url` and passes it through to the API unchanged. **Webhooks are optional:** polling always works, whether or not a webhook is configured.

```python
job = client.submit_extract_video_data(
    video_url="https://www.tiktok.com/@user/video/1234567890",
    schema={"type": "object", "properties": {"summary": {"type": "string", "description": "One-line summary"}}},
    webhook_url="https://example.com/hooks/vidnavigator",
)
```

- The URL must be a publicly reachable `https` address. Private, loopback and link-local hosts are rejected with `BadRequestError`.
- You can also set an account-level default webhook in **Studio → API**. A per-request `webhook_url` overrides it, and `webhook_url=""` opts a single job out of it.
- `job.webhook_url` shows which webhook the job will call (`None` if none).
- For TikTok jobs, the event is only a notification: `event.data.result` holds `stats` and `download_url_available`, and you read the videos with the job handle (`client.resume_job("tiktok_search", event.data.task_id).result()`).
- If a result is larger than 256 KB, it is left out of the event (`data.result_truncated` is `True`).

### Receive and verify deliveries

Deliveries are signed with HMAC-SHA256 using your signing secret. `construct_webhook_event` checks the signature and the timestamp, then returns a typed `WebhookEvent`. Always pass the **raw** request body, not re-serialized JSON:

```python
from flask import Flask, request
from vidnavigator import VidNavigatorClient, WebhookSignatureError, construct_webhook_event

app = Flask(__name__)
client = VidNavigatorClient()
WEBHOOK_SECRET = "your_signing_secret"

@app.post("/hooks/vidnavigator")
def vidnavigator_webhook():
    try:
        event = construct_webhook_event(
            request.get_data(),
            request.headers.get("X-VidNavigator-Signature"),
            WEBHOOK_SECRET,
        )
    except WebhookSignatureError:
        return "invalid signature", 400

    delivery_id = request.headers.get("X-VidNavigator-Delivery")  # stable across retries
    if already_processed(delivery_id):
        return "", 200

    if event.type == "transcribe.completed":
        # The job handle gives the typed result, even when the event omits it
        resp = client.resume_job("transcribe", event.data.task_id).result()
        save_transcript(event.data.task_id, resp.data.transcript)
    elif event.type.endswith(".failed"):
        print(event.data.task_id, event.data.error.error, event.data.error.message)

    return "", 200
```

`event.data.result` also holds the result as a plain `dict` (unless it was truncated), if you'd rather skip the extra request.

| Event types | Sent when |
|---|---|
| `transcribe.completed` / `transcribe.failed` | A speech-to-text job finishes |
| `watch.completed` / `watch.failed` | A watch job finishes |
| `extract_video.completed` / `extract_video.failed` | An extraction job finishes |
| `tweet_statement.completed` / `tweet_statement.failed` | A tweet analysis finishes |
| `tiktok_profile.completed` / `tiktok_profile.failed` | A TikTok profile job finishes |
| `tiktok_search.completed` / `tiktok_search.failed` | A keyword search finishes |
| `tiktok_live_search.completed` / `tiktok_live_search.failed` | A LIVE search finishes |
| `tiktok_live_transcribe.segments` / `tiktok_live_transcribe.ended` | A [LIVE transcription](#tiktok-live-transcription) started with a `webhook_url` has new final sentences, or is over. The event is a `LiveTranscriptionWebhookEvent`: `event.data.session_id`, `event.data.platform`, `event.data.segments` |
| `youtube_live_transcribe.segments` / `youtube_live_transcribe.ended` | The same for a [YouTube LIVE transcription](#youtube-live-transcription) |
| `tiktok_live_watch.scenes` / `tiktok_live_watch.ended` | A [LIVE watch](#tiktok-live-watch) started with a `webhook_url` has new scenes, or is over. The event is a `LiveWatchWebhookEvent`: `event.data.session_id`, `event.data.platform`, `event.data.scenes` |
| `youtube_live_watch.scenes` / `youtube_live_watch.ended` | The same for a [YouTube LIVE watch](#youtube-live-watch) |

`construct_webhook_event` rejects deliveries whose timestamp is more than 5 minutes from the current time. Change the window with `tolerance_seconds=` (or pass `None` to skip the check). To verify without parsing, use `verify_webhook_signature(body, header, secret)`, which raises the same `WebhookSignatureError`.

Delivery is at-least-once and best effort: up to 5 attempts over about 13 minutes. Return a 2xx response quickly, deduplicate on `X-VidNavigator-Delivery`, and treat polling as the source of truth. See the [webhooks guide](https://docs.vidnavigator.com/guides/webhooks) for the full contract.

---

## YouTube Lists

`search_youtube`, `list_youtube_live` and `list_youtube_channel_videos` return YouTube's own lists, without AI analysis, right away (no job): the results of a YouTube search, the broadcasts live now, or the videos of a channel. Each video is a `YouTubeListedVideo`, as YouTube lists it. One page per call: pass `data.next_cursor` back as `cursor` for the next page; it is `None` at the end. Only the parameters you pass are sent.

`list_youtube_search` is the same call as `search_youtube` without `analyze`, with the same parameters. With `analyze=True`, the same search, each video found then analysed against your query and ranked: see [Search YouTube](#search-youtube).

### Search results

```python
page = client.search_youtube("electric cars", upload_date="week", max_results=50)

for video in page.data.results:
    print(video.title, video.duration, video.views, video.published_at, video.channel, video.url)

# The next results: the query and the filters travel in the cursor.
if page.data.next_cursor:
    page = client.search_youtube(cursor=page.data.next_cursor)
```

Shorts only, or long videos in HD with subtitles:

```python
shorts = client.search_youtube("street food", type="shorts")
talks = client.search_youtube("machine learning lecture", length="long", features=["hd", "subtitles"])
```

The results YouTube shows in another country (YouTube ranks its results for each country):

```python
page = client.search_youtube("election results", country="ca", upload_date="today")
```

| Parameter | Type | Description |
|---|---|---|
| `query` | `str` | What to search for. Required, except with `cursor` |
| `analyze` | `bool` | `False` (default): YouTube's own results. `True`: the same search, each video [analysed against the query](#search-youtube) |
| `max_results` | `int` | From 1 to 100 (default 20) |
| `upload_date` | `str` | `"hour"`, `"today"`, `"week"`, `"month"` or `"year"` |
| `focus` | `str` | `"relevance"` (default, YouTube's order) or `"popularity"` (most viewed first) |
| `include_shorts` | `bool` | `False` leaves Shorts out (default `True`) |
| `type` | `str` | `"all"` (default, videos and Shorts mixed as YouTube shows them), `"videos"` (no Shorts) or `"shorts"` (Shorts only). `"shorts"` with `include_shorts=False` is refused |
| `length` | `str` | `"short"` (under 3 minutes), `"medium"` (3 to 20 minutes) or `"long"` (over 20 minutes) |
| `features` | `list[str]` | Only videos with all of these: `"hd"`, `"4k"`, `"subtitles"` (subtitles or closed captions), `"creative_commons"`, `"360"`, `"vr180"`, `"3d"`, `"hdr"`, `"location"`, `"purchased"` |
| `country` | `str` | The country the search is made from, as a lowercase two-letter code (`"ca"`, `"fr"`, `"jp"`...). Default `"us"`; the [API reference](https://docs.vidnavigator.com/api-reference/endpoint/youtube-search) lists the accepted codes |
| `cursor` | `str` | `data.next_cursor` of the previous call |
| `include_usage` | `bool` | Attach a per-call `usage` block to the response |

A video can occasionally appear again on a later page.

### Live broadcasts

`list_youtube_live` lists the YouTube broadcasts live now for a keyword. Each result has `is_live == True` and `live_viewers`, the people watching now.

```python
page = client.list_youtube_live("breaking news", focus="popularity", country="gb")

for broadcast in page.data.results:
    print(broadcast.title, broadcast.live_viewers, broadcast.channel, broadcast.url)

if page.data.next_cursor:
    page = client.list_youtube_live(cursor=page.data.next_cursor)
```

| Parameter | Type | Description |
|---|---|---|
| `query` | `str` | What to search for. Required, except with `cursor` |
| `max_results` | `int` | From 1 to 100 (default 20) |
| `focus` | `str` | `"relevance"` (default, YouTube's order) or `"popularity"` (most viewed first) |
| `features` | `list[str]` | As in [search results](#search-results) |
| `country` | `str` | As in [search results](#search-results). Default `"us"` |
| `cursor` | `str` | `data.next_cursor` of the previous call; the query and the filters travel in it |
| `include_usage` | `bool` | Attach a per-call `usage` block to the response |

The response is the same as `search_youtube`'s without AI (`YouTubeSearchListResponse`). A live broadcast has no `duration` and no `published_text`.

### Channel videos

```python
page = client.list_youtube_channel_videos("https://www.youtube.com/@FRANCE24", sort="popular", max_results=100)

channel = page.data.channel
print(channel.title, channel.handle, channel.subscriber_count, channel.video_count)

videos = list(page.data.videos)
while page.data.next_cursor and len(videos) < 500:
    page = client.list_youtube_channel_videos(cursor=page.data.next_cursor)
    videos.extend(page.data.videos)
```

| Parameter | Type | Description |
|---|---|---|
| `channel` | `str` | The channel's URL (`https://www.youtube.com/@FRANCE24`, `/channel/UC...`, `/c/...`, `/user/...`), its handle (`@FRANCE24`) or its channel ID (`UC...`). Required, except with `cursor` |
| `sort` | `str` | `"latest"` (default, newest first), `"popular"` (most viewed first) or `"oldest"` |
| `max_results` | `int` | From 1 to 300 (default 30) |
| `cursor` | `str` | `data.next_cursor` of the previous call; the channel and the sort travel in it |
| `include_usage` | `bool` | Attach a per-call `usage` block to the response |

Only the channel's Videos tab is listed: not its Shorts, nor the recordings of its Live tab.

### What each video has

`YouTubeListedVideo`: `id`, `title`, `url`, `thumbnail`, `duration` (seconds), `views`, `published_text` (as YouTube writes it, in English: `"3 days ago"`, `"Streamed 2 hours ago"`), `published_at` (when the video was published, estimated from `published_text` at the time of the answer: ISO 8601, UTC, to the minute, such as `"2026-12-17T21:14:00Z"`; off by up to one unit of that text, an hour for `"3 hours ago"`, a year for `"2 years ago"`; `None` when YouTube writes no age, as for a live broadcast or an upcoming one), `channel`, `channel_id`, `channel_url`, and the flags `is_short`, `is_live` and `is_upcoming`. Search results also have `description` (the excerpt YouTube shows), and a live broadcast has `live_viewers`. View counts are as YouTube displays them: exact below 1,000, rounded above. A field YouTube does not show is `None`: no `duration` for a Short found by a search, a live broadcast or an upcoming one, no `views` for a live or upcoming one. `search_youtube(..., analyze=True)` (`published_date`) and `get_transcript(video_url=..., metadata_only=True)` give the exact day a video was published.

`YouTubeChannel` (`data.channel`): `id`, `title`, `handle`, `url`, `thumbnail` (the avatar), `subscriber_count` and `video_count`, rounded as YouTube displays them.

A channel that does not exist raises `NotFoundError` (`error_code == "channel_not_found"`). An address that is not a channel (a video URL, free text) raises `BadRequestError` (`"invalid_channel"`), as does a cursor that comes from another of these methods or was altered (`"invalid_cursor"`). `ServerError` with `error_code == "youtube_unavailable"` (502) means YouTube did not answer: retry later. A call without `query` (or `channel`) and without `cursor` raises `ValueError` before anything is sent.

A call usually takes a few seconds, longer for many results: the client waits up to a minute for it, or longer if its `timeout` is longer. These methods are on the [async client](#async-client) too: `await client.search_youtube(...)`.

---

## YouTube Live Info

`get_youtube_live_info` returns one YouTube live right away (no job): by video ID, by URL, or by channel. Use it to check whether a channel is live and how many people watch it, to follow a broadcast found by [`list_youtube_live`](#live-broadcasts), or to read the latest messages of its chat.

```python
resp = client.get_youtube_live_info(channel="@newschannel", include_comments=True, comments_limit=20)
live = resp.data.live

print(live.status, live.title, live.viewers, live.likes, live.date_text)  # live LIVE: Evening news 3189 405 Started streaming 8 hours ago
print(live.channel, live.channel_subscribers, live.channel_verified)       # News Channel 12200000 True
if live.chat_enabled:
    for comment in resp.data.comments:
        print(comment.created_at, comment.author, comment.type, comment.amount, comment.text)
    if resp.data.pinned_comment:
        print("pinned:", resp.data.pinned_comment.text)
```

| Parameter | Type | Description |
|---|---|---|
| `video_id` | `str` | The ID of a YouTube live, e.g. the `id` of a [live broadcast](#live-broadcasts) |
| `url` | `str` | The live's URL (`https://www.youtube.com/watch?v=<id>`, `https://youtu.be/<id>`, `https://www.youtube.com/live/<id>`), or a channel URL (`https://www.youtube.com/@handle`, its `/live` page, `https://www.youtube.com/channel/UC...`): its live |
| `channel` | `str` | A channel, by `@handle`, channel URL or channel ID (`UC...`): the live it broadcasts now, or the one it has scheduled |
| `include_comments` | `bool` | Also return the latest chat messages and the pinned message. Default `False` |
| `comments_limit` | `int` | At most this many messages, 1-100 (default 100) |
| `include_usage` | `bool` | Attach a per-call `usage` block to the response |

Pass exactly one of `video_id`, `url` or `channel`, by name: otherwise `ValueError` is raised before anything is sent.

- **The live** (`resp.data.live`, a `YouTubeLive`) is as its watch page shows it: `id`, `url`, `title`, `description` (in full), `thumbnail`, `status` (`"live"`, `"upcoming"` or `"ended"`, also `live.is_live`), `viewers` (watching now, only while it is on air), `views` (once it has ended), `likes` (`None` when the channel hides them), `date_text` (YouTube's own line, in English: `"Started streaming 5 hours ago"`, `"Scheduled for Dec 10, 2026"`, `"Streamed live on Dec 7, 2026"`; the exact start time is not given), `channel`, `channel_id`, `channel_url`, `channel_subscribers` (rounded as YouTube displays it), `channel_verified` and `chat_enabled`.
- **The chat.** With `include_comments=True`, `resp.data.comments` holds the latest messages, newest first (`YouTubeLiveComment`: `id`, `author`, `author_channel_id`, `text`, `created_at`, `type`, `amount`, `badges`). YouTube keeps only about the last 70 messages available here: earlier ones cannot be retrieved. `type` is `"text"`, `"super_chat"`, `"super_sticker"` or `"membership"`; `amount` is what a Super Chat or Super Sticker paid, with its currency (`"$5.00"`); `badges` lists `"owner"`, `"moderator"`, `"member"` and `"verified"`. `resp.data.pinned_comment` has the pinned message's `author` and `text`, or is `None`. A live that has ended, or whose chat is off, has no comments (`[]`). Without `include_comments`, both are `None`.

A video that does not exist, is private or was never a live (a premiere included), and a channel that does not exist or has no live, raise `NotFoundError` (`error_code == "live_not_found"`). A `video_id`, `url` or `channel` that is not one raises `BadRequestError` (`"invalid_video_id"`, `"invalid_url"`, `"invalid_channel"`), as does a `comments_limit` outside 1-100. `ServerError` with `error_code == "youtube_unavailable"` (502) means YouTube did not answer: retry later. The call usually takes 1-2 seconds; the client waits up to a minute for it, or longer if its `timeout` is longer. With the [async client](#async-client): `await client.get_youtube_live_info(...)`.

To hear what is said in the live, see [YouTube LIVE transcription](#youtube-live-transcription).

Billing: 1 `residential_request` per call, with or without `include_comments`. Not billed when there is no such live, nor when YouTube does not answer.

---

## Snapchat

Seven methods read Snapchat's public pages and return right away (no job, no AI). They give Spotlight videos as Snapchat lists them: titles, captions, counts, creators, the address of the video file. They do not analyse or transcribe the videos.

| Method | What it returns | Main parameters |
|---|---|---|
| `search_snapchat` | Spotlight videos (about 20), public profiles, places and related hashtags for a keyword. One page: there is no next page | `query`, `country` (ISO 3166-1 alpha-2, lowercase or uppercase; the API's default is `FR`) |
| `get_snapchat_hashtag_videos` | The Spotlight videos of a hashtag (about 30) and its related topics | `hashtag`, with or without `#` |
| `get_snapchat_topic_videos` | The Spotlight videos of a topic (about 20 to 25) and its related topics | `topic`: words (`"real madrid"`), its address form (`"real-madrid"`) or its URL |
| `get_snapchat_trending_videos` | Snapchat's Spotlight feed for a country, page by page | `country` (default `US`), `max_results` (1-100, default 20), `cursor` |
| `get_snapchat_place_snaps` | The latest public snaps posted at a place, and the other places the name matches | `place`: a name, a page URL or an ID |
| `get_snapchat_profile` | A public profile, its Spotlights, its current story and its highlights | `username` (`"name"`, `"@name"` or the profile URL), `include_snaps` (the address of each snap of the story and the highlights) |
| `get_snapchat_video` | One Spotlight video's details | `url`: a Spotlight link or a share link that leads to one |

Every method takes its parameters by name, and `include_usage=True` to attach a per-call `usage` block. Only the parameters you give are sent.

```python
search = client.search_snapchat(query="football", country="GB")
for video in search.data.videos:
    print(video.creator, video.views, video.title, video.video_url)
for profile in search.data.profiles:
    print(profile.username, profile.subscriber_count)
for place in search.data.places:
    print(place.name, place.address)           # then get_snapchat_place_snaps(place=place.id)

hashtag = client.get_snapchat_hashtag_videos(hashtag="football")   # search.data.related_hashtags
topic = client.get_snapchat_topic_videos(topic="real madrid")      # hashtag.data.related_topics

# The feed of a country, page by page
page = client.get_snapchat_trending_videos(country="US", max_results=50)
while page.data.next_cursor:
    page = client.get_snapchat_trending_videos(cursor=page.data.next_cursor)  # the country travels in the cursor

place = client.get_snapchat_place_snaps(place="London")
print(place.data.place.name, place.data.place.latitude, place.data.place.longitude)
for snap in place.data.snaps:
    print(snap.creator, snap.published_at, snap.video_url, snap.url)   # url: Spotlights only (snap.is_spotlight)

profile = client.get_snapchat_profile(username="example_user", include_snaps=True)
print(profile.data.profile.display_name, profile.data.profile.subscriber_count)
if profile.data.story:
    print([snap.media_url for snap in profile.data.story.snaps])
for highlight in profile.data.highlights:
    print(highlight.title, highlight.snap_count)

video = client.get_snapchat_video(url="https://www.snapchat.com/@example_user/spotlight/...").data.video
print(video.title, video.caption, video.duration, video.likes, video.hashtags, video.blocked_countries)
```

- **A video** (`SnapchatVideo`) has `id`, `url`, `title` and `description` (Snapchat writes most titles and descriptions itself, from what the video shows), `caption` (the creator's own, when there is one), `thumbnail`, `video_url` (the MP4 file: use it soon after the call, as Snapchat may change it), `duration` (seconds), `published_at`, `views`, `likes`, `comments`, `shares`, `creator`, `creator_name`, `creator_url`, `hashtags`, `keywords`, `blocked_countries` (where Snapchat does not show it), `transcript_url` (a WebVTT transcript, for the few videos that have one), `width` and `height`. A field Snapchat does not give is `None`, or `[]` for the lists. The trending feed gives no `duration`, `keywords` or `blocked_countries`: `get_snapchat_video` gives them for one video.
- **Pages.** `get_snapchat_trending_videos` returns up to 100 videos per call; `data.next_cursor` is the `cursor` of the next call, and is `None` at the end of the feed (or after about 1,000 videos). The other methods return one page.
- **Places.** `get_snapchat_place_snaps` returns the latest public snaps at a place (usually 20 to 30 of the last hours for a big city, older ones for a quieter place, none for some regions). Snapchat gives the place's position (`latitude`, `longitude`), not the snaps'. When a name matches several places, the first is `data.place` and the others are `data.other_places`.
- **Hashtags and topics.** Snapchat makes a page for some hashtags only: for the others, `search_snapchat` with the same word finds their videos.

Errors: `NotFoundError` with `error_code` `"hashtag_not_found"`, `"topic_not_found"`, `"place_not_found"`, `"profile_not_found"` or `"video_not_found"`; `BadRequestError` (`"invalid_url"`) for a `get_snapchat_video` link that is not a Spotlight; `ServerError` with `error_code == "snapchat_unavailable"` (502) when Snapchat does not answer: retry later. With the [async client](#async-client): `await client.search_snapchat(...)`, and the same for the six others.

---

## Facebook

Four methods give Facebook's public posts and comments and answer in one call (no job, no AI): text, author, date, counts, photos, videos and links. They do not analyse or transcribe anything. A call for 100 posts can take about a minute.

| Method | What it returns | Main parameters |
|---|---|---|
| `search_facebook` | The public posts Facebook finds for a keyword, page by page | `query`, `sort`, `match`, `max_results` (1-100, default 10), `after_datetime`, `before_datetime`, `country` (ISO 3166-1 alpha-2, lowercase or uppercase; default `FR`), `location_id`, `cursor` |
| `list_facebook_posts` | The posts of a page, a public profile or a public group, newest first, page by page | `url` (for a page, its username or numeric ID works too), `max_results` (1-100, default 10), `after_datetime`, `before_datetime`, `cursor` |
| `get_facebook_post` | One post, with its counts at the time of the call | `url`: a post, photo, video, reel or group post, or a share link that leads to one (`fb.watch`, `facebook.com/share/...`) |
| `list_facebook_comments` | The comments of a post, each followed by its replies, page by page | `url` (as for `get_facebook_post`), `sort`, `include_replies` (default `True`), `max_results` (1-200, default 30, replies included), `cursor` |

Every method takes its parameters by name, and `include_usage=True` to attach a per-call `usage` block. Only the parameters you give are sent.

Search posts, and read the next ones with `next_cursor`:

```python
page = client.search_facebook(query="example words", after_datetime="2026-12-26", max_results=50)
posts = list(page.data.posts)

while page.data.next_cursor and len(posts) < 200:
    page = client.search_facebook(cursor=page.data.next_cursor, max_results=50)  # the words and the dates travel in the cursor
    posts.extend(page.data.posts)

for post in posts:
    print(post.published_at, post.author.name if post.author else None, post.likes, post.url)
    print(post.text)
```

The posts of a page or a group, and one post:

```python
page = client.list_facebook_posts(url="https://www.facebook.com/example.page", max_results=20)
print(page.data.source.type, page.data.source.name)  # page Example Page

post = client.get_facebook_post(url="https://www.facebook.com/example.page/posts/123456789012345").data.post
print(post.views, post.likes, post.comments, post.shares, post.reactions.love)
for item in post.attachments:
    print(item.type, item.url, item.image_url)
```

The comments of a post, with their replies:

```python
thread = client.list_facebook_comments(
    url="https://www.facebook.com/example.page/posts/123456789012345",
    max_results=100,
)
print(thread.data.post.comments)  # the number Facebook shows on the post

for comment in thread.data.comments:
    author = comment.author.name if comment.author else None
    print("    " * comment.depth, author, comment.likes, comment.text)  # depth: 0 for a comment, 1 or more for a reply
```

- **Order of a search.** `sort="latest"` (default) gives the newest posts first; `"top"` is Facebook's own order, better for days in the past.
- **Words of a search.** Facebook widens a search with near words, more so with `sort="latest"`. `match="all_words"` keeps only the posts that hold every word of `query` in their text, in the post they share or in the title of their link (case and accents do not count): fewer posts, sometimes none. The default is `"broad"`.
- **Country and place.** `country` is the country whose Facebook results you get. `location_id` is the numeric ID of a Facebook place (a city, a venue): the posts tagged there come first.
- **Dates.** `after_datetime` and `before_datetime` accept `YYYY-MM-DD` strings, ISO datetimes with a timezone, or Python `date` / `datetime` objects. A day alone in `before_datetime` is included whole.
- **Pages.** `data.next_cursor` is the `cursor` of the next call. What you asked travels in it: beside `cursor`, only `max_results` and `include_usage` are read. An answer can hold fewer results than `max_results`, even none, and still have a `next_cursor`: the end is `next_cursor` at `None`, not an empty page.
- **A post** (`FacebookPost`) has `id`, `url`, `text`, `published_at` (a Python `datetime`), `author`, `group` (for a post in a group), `views` (for a video), `likes` (the reactions of all types, the number Facebook shows), `comments`, `shares`, `reactions` (by type, for the most frequent ones: `like`, `love`, `care`, `haha`, `wow`, `sad`, `angry`), `attachments` and `shared_post` (the post it shares). A field Facebook does not give is `None`; `text`, `reactions` and `attachments` are always there.
- **An attachment** (`FacebookAttachment`) has `type` (`"photo"`, `"video"` or `"link"`), `id`, `url`, `image_url`, `video_url` (the MP4 file), `duration` (seconds) and `description`. The links to pictures and video files (`image_url`, `video_url`, `avatar_url`) stop working after a while: use them soon after the call.
- **A source** (`data.source` of `list_facebook_posts`) has `type` (`"page"`, also for a profile, or `"group"`), `id`, `name` and `url`.
- **A comment** (`FacebookComment`) has `id`, `url`, `text`, `published_at`, `language`, `author`, `likes` (the reactions of all types), `reactions`, `replies` (their number), `depth`, `parent_id` (for a reply, the ID of what it answers) and `attachments`. The list is flat: each comment is followed by its replies. `sort` is `"top"` (default, Facebook's own order) or `"latest"`. Facebook counts comments it does not show to everyone: a whole list can hold fewer comments than `data.post.comments`. For a person, `author.id` can start with `pfbid`.

A post that holds a video works with the video methods: pass the `url` of its attachment, or the post's own, to [`get_transcript`](#transcripts), [`transcribe_video`](#speech-to-text), [`watch_video`](#watch) or [`extract_video_data`](#structured-extraction).

```python
for item in post.attachments:
    if item.type == "video":
        print(client.transcribe_video(video_url=item.url or post.url, transcript_text=True).data.transcript)
```

Errors: `NotFoundError` with `error_code` `"source_not_found"` (no public page, profile or group at this address), `"source_not_public"` (its posts are not public) or `"post_not_found"`; `BadRequestError` with `"missing_parameter"`, `"invalid_parameter"`, `"invalid_url"` or `"invalid_cursor"` (the cursor of another method, or an altered one); `ServerError` with `error_code == "facebook_unavailable"` (502) when Facebook does not answer: retry in a moment. A search without `query`, or a list without `url`, raises `ValueError` before anything is sent, unless you pass a `cursor`. The client waits up to two minutes for these calls, or longer if its `timeout` is longer. With the [async client](#async-client): `await client.search_facebook(...)`, and the same for the three others.

Billing:

- `search_facebook` and `list_facebook_posts`: 1 `residential_request` per 10 posts returned, at least 1 per call. A call that reads a lot and finds little (narrow dates, `match="all_words"`) costs at least 1 per 3 pages of results read for a search, per 5 for a page or a group.
- `get_facebook_post`: 1 `standard_request` per call. `list_facebook_comments`: 1 `standard_request` per 30 comments returned, at least 1 per call and per 10 pages read (the replies of one comment are a page). Some calls of these two are billed in `residential_request` instead, with the same count; `include_usage=True` shows which.
- A call that fails is not charged. What each request costs: see the [documentation](https://docs.vidnavigator.com/api-reference/usage-costs).

---

## Instagram

Six methods read Instagram's public content and answer in one call (no job, no AI). They do not analyse or transcribe anything.

| Method | What it returns | Main parameters |
|---|---|---|
| `get_instagram_profile` | One profile: name, bio, links, followers, picture, highlights | `username` |
| `list_instagram_reels` | The reels of a profile, the latest first, 12 per call, with their views, likes and comments | `username`, `cursor` |
| `list_instagram_posts` | The photos, carousels, videos and reels of a profile, its pinned posts first, 12 per call, with their captions | `username`, `cursor` |
| `get_instagram_post` | One post or reel: caption, exact date, likes, number of comments, video file, each photo and video of a carousel | `url` |
| `list_instagram_comments` | The comments of a post or a reel, in Instagram's order, up to 24 per call | `url`, `cursor` |
| `search_instagram` | The popular reels of a keyword, up to 24 per call | `query`, `cursor` |

Every method takes its parameters by name, and `include_usage=True` to attach a per-call `usage` block. `username` is the username, `@username` or the address of the profile.

Follow a creator: list the reels, and keep the `id`s you have seen.

```python
profile = client.get_instagram_profile(username="example_user").data.profile
print(profile.display_name, profile.followers, profile.private)

page = client.list_instagram_reels(username="example_user")
reels = list(page.data.reels)

while page.data.next_cursor and len(reels) < 50:
    page = client.list_instagram_reels(cursor=page.data.next_cursor)  # the profile travels in the cursor
    reels.extend(page.data.reels)

for reel in reels:
    print(reel.published_at_estimated, reel.views, reel.likes, reel.comments, reel.url)
```

One post with its details, and its comments:

```python
post = client.get_instagram_post(url="https://www.instagram.com/p/DExample123/").data.post
print(post.published_at, post.likes, post.caption)
for item in post.media:  # the photos and videos of a carousel
    print(item.type, item.thumbnail, item.video_url)

for comment in client.list_instagram_comments(url=post.url).data.comments:
    print(comment.author, comment.likes, comment.text)
```

What a reel says and shows:

```python
said = client.transcribe_video(video_url=reels[0].url, transcript_text=True).data.transcript
scenes = client.watch_video(video_url=reels[0].url).data.scenes
```

The popular reels of a keyword:

```python
for reel in client.search_instagram(query="football").data.posts:
    print(reel.views, reel.creator, reel.caption)
```

- **Each list has its own details.** The views of a reel come from `list_instagram_reels` and `search_instagram`; captions from `list_instagram_posts`, `search_instagram` and `get_instagram_post`; the exact date (`published_at`) from `get_instagram_post` and `search_instagram`. A field Instagram does not give is `None`; `hashtags`, `media`, `links` and `highlights` are then empty lists.
- **`published_at_estimated`**, in the two lists of a profile, is an estimate: usually a few minutes before the real date, and hours or days before for a post prepared in advance.
- **Popular reels** are a short list, usually fewer than 100 in all, rarely recent, and empty for many keywords. To follow what is published now, list the reels of the creators you follow.
- **Pages.** `data.next_cursor` is the `cursor` of the next call, and `None` at the end of the list.
- **Not available:** the posts and reels of a private profile (`get_instagram_profile` gives the profile, with `private` at `True`), the replies to a comment, the number of posts of a profile.
- `thumbnail`, `video_url` and `profile_picture` stop working after a while: use them soon after the call, and keep the `url` of the post.

Errors: `NotFoundError` with `error_code` `"profile_not_found"` or `"post_not_found"`; `AccessDeniedError` with `"profile_private"` (the posts or reels of a private profile); `BadRequestError` with `"invalid_parameter"`, `"invalid_url"` or `"invalid_cursor"` (the cursor of another method, or an altered one); `ServerError` with `error_code == "instagram_unavailable"` (502) when Instagram does not answer: retry in a few minutes. A list without its `query`, `username` or `url` raises `ValueError` before anything is sent, unless you pass a `cursor`. The client waits up to 90 seconds for these calls, or longer if its `timeout` is longer. With the [async client](#async-client): `await client.list_instagram_reels(...)`, and the same for the five others.

Billing: one request per call. `list_instagram_comments` is billed 1 `residential_request`; the five others 1 `standard_request`, or 1 `residential_request` for some calls: `include_usage=True` shows which. A call that fails is not charged, except the posts or the reels of a private profile (`profile_private`), billed one request. What each request costs: see the [documentation](https://docs.vidnavigator.com/api-reference/usage-costs).

---

## TikTok Profile Videos

`scrape_tiktok_profile` runs a [background job](#background-jobs) and returns every matching video, all pages merged:

```python
result = client.scrape_tiktok_profile(
    profile_url="https://www.tiktok.com/@tiktok",
    max_posts=100,
    after_datetime="2024-01-01",
)
task_id = result.data.task_id

for video in result.data.videos or []:
    print(video.title, video.published_at, video.likes, video.url)
```

To start the job without waiting, use `client.tiktok_profile.submit(...)` (or `submit_tiktok_profile_scrape(...)`), then call `job.result()` when you want the videos.

| Parameter | Type | Description |
|---|---|---|
| `profile_url` | `str` | Public TikTok profile URL |
| `max_posts` | `int` | Stop once this many matching videos are collected |
| `after_datetime` / `before_datetime` | `str` / `date` / `datetime` | Only include videos published in this window |
| `min_likes` / `max_likes` | `int` | Like-count filters |
| `webhook_url` | `str` | Optional; see [Webhooks](#webhooks) |
| `limit` | `int` | Optional: return only the first page of this size (up to 500) instead of every video |
| `include_usage`, `timeout` | | As for other [job methods](#background-jobs) |

`after_datetime` and `before_datetime` accept `YYYY-MM-DD` strings, ISO datetimes with a timezone, or Python `date` / `datetime` objects. In responses, `video.published_at` is a Python `datetime`, and `views`, `likes`, `reposts` and `comments` are integers.

### Read the remaining pages

Only needed when you passed `limit`:

```python
pagination = result.data.pagination

while pagination and pagination.has_next:
    page = client.get_tiktok_profile_scrape(task_id, cursor=pagination.next_cursor, limit=50)
    for video in page.data.videos or []:
        print(video.title, video.url)
    pagination = page.data.pagination
```

### Download the full result

Completed jobs usually include a `download_url`: a short-lived (about 1 hour) link to one JSON file with every video. Calling `get_tiktok_profile_scrape` again creates a fresh link.

```python
import json
from urllib.request import urlopen

if result.data.download_url:
    with urlopen(result.data.download_url) as response:
        full_profile = json.load(response)

    for video in full_profile.get("videos", []):
        print(video.get("title"), video.get("url"))  # plain dicts, not typed models
```

---

## TikTok Keyword Search

`search_tiktok` (or `client.tiktok_search(...)`) runs a background job and returns every result, all pages merged. `submit_tiktok_search` (or `client.tiktok_search.submit(...)`) returns a handle instead.

```python
result = client.search_tiktok(
    query="ai tools",
    max_results=100,
    sort_by="most_liked",
    published_within="this_month",
    min_views=1000,
)

for item in result.data.results or []:
    print(item.description, item.published_at, item.stats.views if item.stats else None, item.url)

print(result.data.stats.sort_by, result.data.stats.published_within)  # what the search actually ran with
```

| Parameter | Type | Description |
|---|---|---|
| `query` | `str` | Keyword phrase (at least 2 characters) |
| `max_results` | `int` | Cap on merged results. `0` or omitted means no cap. |
| `parallel_search_slices` | `int` | `1`-`4` concurrent search chains, deduplicated. More slices return more unique videos and read up to N times as many TikTok pages, which the billing below counts. |
| `sort_by` | `str` | `"relevance"`, `"most_liked"` or `"newest"`, applied by TikTok |
| `published_within` | `str` | `"all"`, `"past_24_hours"`, `"this_week"`, `"this_month"`, `"last_3_months"` or `"last_6_months"` (rolling windows) |
| `after_datetime` / `before_datetime` | `str` / `date` / `datetime` | Exact publish-date bounds |
| `min_likes` / `max_likes` / `min_views` / `max_views` | `int` | Engagement filters |
| `country` | `str` | Two-letter code (`"fr"`, `"de"`, `"jp"`, ...) whose TikTok results you get. Default `"ca"`. `"us"` is refused: TikTok asks US visitors to log in. |
| `webhook_url` | `str` | Optional; see [Webhooks](#webhooks) |
| `limit` | `int` | Optional: return only the first page of this size (up to 500) instead of every result |
| `include_usage`, `timeout` | | As for other [job methods](#background-jobs) |

Without `sort_by`, results come back newest first. If you set `after_datetime` but not `published_within`, the smallest window covering `after_datetime` is picked automatically. `parallel_search_slices` is not a time filter; use `published_within` or the datetime bounds for that.

With `limit`, read further pages with `get_tiktok_search(task_id, cursor=...)`, exactly as for [profiles](#read-the-remaining-pages). Completed searches may include a `download_url` with the full JSON result.

Billing: 1 `residential_request` per 30 results returned (`result.data.stats.results_count`), minimum 1 per search and 1 per 5 TikTok pages read (`stats.pages_fetched`).

---

## TikTok LIVE Search

`search_tiktok_live` (or `client.tiktok_live_search(...)`) finds TikTok LIVE rooms broadcasting right now for a keyword, and returns every room. `submit_tiktok_live_search` (or `client.tiktok_live_search.submit(...)`) returns a handle instead.

```python
result = client.tiktok_live_search(query="gaming", country="us")

for room in result.data.results or []:
    print(room.title, room.author.unique_id, room.stats.viewers, room.category, room.hashtags)
    if room.stream_urls:
        best = room.stream_urls.default_quality
        print("  FLV:", room.stream_urls.flv.get(best))
        print("  HLS:", room.stream_urls.hls.get(best))  # can be missing: not every LIVE offers HLS
        print("  audio only:", room.stream_urls.audio_only)
```

| Parameter | Type | Description |
|---|---|---|
| `query` | `str` | Keyword phrase (at least 2 characters) |
| `max_results` | `int` | Cap on rooms. `0` or omitted means as many as TikTok serves, about 50 per keyword. |
| `country` | `str` | Two-letter code whose LIVE rooms you get. Default `"us"`. |
| `include_stream_urls` | `bool` | Stream URLs are returned by default; pass `False` to leave them out |
| `webhook_url` | `str` | Optional; see [Webhooks](#webhooks) |
| `limit` | `int` | Optional: return only the first page of this size |
| `include_usage`, `timeout` | | As for other [job methods](#background-jobs) |

Each room (`TikTokLiveRoom`) has the same `id`, `url`, `author` and `stats` fields as a keyword search result, plus:

- `started_at`: when the LIVE started, as a `datetime`
- `stats.viewers` (watching now), `stats.total_viewers` (since the start), `stats.likes`, `stats.comments`, `stats.shares`
- `hashtags`: the `#tags` of the title; `category`: the LIVE's category on TikTok (`"Gaming"`); `game_tags`
- `stream_urls`: `flv` and `hls` URLs keyed by quality (`origin`, `uhd`, `hd`, `sd`, `ld`), `default_quality`, an `audio_only` stream, and `expires_at`. The URLs play while the LIVE is on.

Results keep TikTok's ranking. A keyword with no LIVE room in that country at that moment completes with zero results. Billing: 1 `residential_request` per 30 rooms returned (`result.data.stats.results_count`), minimum 1 per search and 1 per 5 TikTok pages read (`stats.pages_fetched`).

---

## TikTok LIVE Room

`get_tiktok_live_room` returns one LIVE room right away (no job): by room id, by streamer, or by LIVE URL. Use it to check whether someone is live, to follow a room found by [LIVE search](#tiktok-live-search), or to read its latest comments.

```python
resp = client.get_tiktok_live_room(username="tiktok", include_comments=True)
room = resp.data.room

print(room.status, room.title, room.stats.viewers, room.stats.new_followers)
if room.is_live:
    for comment in resp.data.comments:
        print(comment.created_at, comment.author.unique_id, comment.text)
else:
    print("ended at", room.ended_at)
```

| Parameter | Type | Description |
|---|---|---|
| `room_id` | `str` | A LIVE room id, e.g. the `id` of a LIVE search room |
| `username` | `str` | The streamer, with or without `@`: their current LIVE, or their last one when they are offline |
| `url` | `str` | `https://www.tiktok.com/@username/live`, the profile URL, or a room's `share_url` |
| `include_comments` | `bool` | Also return the latest comments, the pinned comment, the intro and the top viewers. Default `False`. |
| `comments_limit` | `int` | At most this many comments, 1-50 (default 50) |
| `include_stream_urls` | `bool` | Stream URLs are returned by default; pass `False` to leave them out |
| `include_usage` | `bool` | Add the `usage` block |

Pass exactly one of `room_id`, `username` or `url`. The room (`TikTokLiveRoomDetail`) has the fields of a LIVE search room, plus:

- `status` (`"live"` or `"ended"`, also `room.is_live`) and `ended_at`
- `stats.viewers` (watching now), `stats.total_viewers` (since the start), `stats.new_followers` (gained during the LIVE)
- `author.bio`, `author.following`
- `share_url`, `chat_enabled`, `subscribers_only`, `age_restricted`, `products` (items on sale)

With `include_comments=True`, `resp.data` also has `comments` (newest first; TikTok keeps only about the last 50 of a LIVE), `pinned_comment`, `intro` and `top_viewers`. A room that has ended has no comments.

A room's likes, comment count and share count are not available here: [LIVE search](#tiktok-live-search) returns them. A room or account that does not exist raises `NotFoundError` (`error_code == "live_not_found"`). The call usually takes a few seconds; it may wait up to two minutes, whatever the client's `timeout`.

Billing: 1 `residential_request` per room, with or without `include_comments`. Not billed when the room is not found.

---

## TikTok LIVE Transcription

`start_tiktok_live_transcription` transcribes what is said in a TikTok LIVE room, as it is said. It starts a **session** on a room that is on air (by room id, by streamer, or by LIVE URL) and returns at once; the room is then transcribed until the LIVE ends, you stop the session, or `max_duration_minutes` is reached. How many rooms can be transcribed at once depends on the plan: see the [limits](https://docs.vidnavigator.com/api-reference/rate-limiting).

```python
started = client.start_tiktok_live_transcription(username="tiktok", include_speakers=True)
session = started.data.session

# Each sentence as it is said, over one connection. after=0 reads the session from its first event.
for event in client.stream_tiktok_live_transcription_events(session.id, after=0):
    if event.event == "final":
        sentence = event.segment
        print(f"[{sentence.start:.1f}s] {sentence.speaker}: {sentence.text}")
        if sentence.seq == 20:
            client.stop_tiktok_live_transcription(session.id)  # the stream ends a few seconds later
    elif event.event == "ended":
        print("over:", event.data["end_reason"])
```

| Parameter | Type | Description |
|---|---|---|
| `room_id` | `str` | A LIVE room id, e.g. the `id` of a [LIVE search](#tiktok-live-search) room |
| `username` | `str` | The streamer, with or without `@`: their current LIVE |
| `url` | `str` | `https://www.tiktok.com/@username/live`, the profile URL, or a room's `share_url` |
| `language` | `str` | The language spoken, as a two-letter code (`"en"`, `"fr"`...), when you know it. Without it the language is detected sentence by sentence, so a LIVE can mix languages. |
| `max_duration_minutes` | `int` | The session stops by itself once this many minutes were transcribed |
| `include_partials` | `bool` | Also deliver the sentence being said, before it is final |
| `include_speakers` | `bool` | Add a `speaker` label (`A`, `B`...) to each sentence. It tells voices apart, it does not identify people. |
| `webhook_url` | `str` | Optional: the final sentences and the end of the session are posted there. See [Webhooks](#webhooks); your account-level default webhook is not used here. |

Pass exactly one of `room_id`, `username` or `url`. Starting a session on a room your organization already transcribes returns the running session, not a second one.

**The event stream.** `stream_tiktok_live_transcription_events(session_id)` is a generator of `LiveTranscriptionEvent` (`event`, `id`, `session_id`, `platform`, `data`):

- `"started"`: the session starts listening.
- `"final"`: a sentence is complete and will not change. `event.segment` is a `LiveTranscriptSegment`: `seq` (from 1, without gaps), `start` and `end` in seconds from the start of the session, `text`, `language`, `speaker` and `timestamp`.
- `"partial"`: the sentence being said changed (sessions started with `include_partials`). `event.partial` has its `text` and `start`.
- `"ended"`: the session is over. `event.data` has `status`, `end_reason`, `error`, `duration_seconds` and `segments_count`.

With a `session_id` the generator ends by itself after that session's `ended` event. Without one, it carries the events of every TikTok session of your organization over a single connection, until you close it. When the connection is cut, the SDK connects again and resumes after the last event it received, so no final sentence is lost; pass `reconnect=False` to handle that yourself. `after=<event id>` resumes after an event you kept (`0`: every event still kept, so what was said before you connected comes too); without it the stream starts with the events to come, and for a session that is already over with its `ended` event, so the loop ends at once. Close the generator (`events.close()`, or `contextlib.closing`) to close the connection.

**Polling instead.** `get_tiktok_live_transcription(session_id, after_seq)` returns the session and the final sentences after `after_seq`; `iter_tiktok_live_transcription_segments(session_id)` does the loop and yields every sentence until the session is over:

```python
for sentence in client.iter_tiktok_live_transcription_segments(session.id):
    print(sentence.seq, sentence.text)

state = client.get_tiktok_live_transcription(session.id).data.session
print(state.status, state.end_reason, state.duration_seconds)  # "ended" "live_ended" 3540.5
```

`list_tiktok_live_transcriptions()` lists the sessions in progress (`"all"` adds the ended ones), and `stop_tiktok_live_transcription(session_id)` stops one. With the [async client](#async-client), the same methods are awaited, and the two generators are read with `async for`.

A LIVE that is not on air raises `LiveEndedError`; a room or account that does not exist raises `NotFoundError` (`live_not_found`), as does an unknown session (`session_not_found`). `SystemOverloadError` means the service cannot take one more room right now: nothing was started, retry after `exc.retry_after_seconds`. `TooManyActiveSessionsError` means your organization already transcribes as many rooms at once as it may: stop a session or wait for one to end. `AccessDeniedError` means the plan does not include LIVE transcription.

How long sessions and sentences are kept, the limits and the prices: see the [documentation](https://docs.vidnavigator.com).

---

## YouTube LIVE Transcription

`start_youtube_live_transcription` transcribes what is said in a YouTube live, as it is said: the same sessions, events and options as [TikTok LIVE transcription](#tiktok-live-transcription), on YouTube's own paths. Identify the live by `video_id`, by `url`, or by `channel` (the live it broadcasts now).

```python
started = client.start_youtube_live_transcription(channel="@newschannel", language="en")
session = started.data.session
print(session.platform, session.room.id, session.room.author.nickname)  # youtube n6IyJ5RNt9I News Channel

for event in client.stream_youtube_live_transcription_events(session.id, after=0):
    if event.event == "final":
        print(f"[{event.segment.start:.1f}s] {event.segment.text}")
    elif event.event == "ended":
        print("over:", event.data["end_reason"])
```

| Parameter | Type | Description |
|---|---|---|
| `video_id` | `str` | The ID of a video that is live now, e.g. the `id` of a [live broadcast](#live-broadcasts) |
| `url` | `str` | The live's URL (`https://www.youtube.com/watch?v=<id>`, `https://youtu.be/<id>`, `https://www.youtube.com/live/<id>`), or a channel URL (`https://www.youtube.com/@handle`, its `/live` page, `https://www.youtube.com/channel/UC...`): its live now |
| `channel` | `str` | A channel, by `@handle`, channel URL or channel ID (`UC...`): the live it broadcasts now |
| `language`, `max_duration_minutes`, `include_partials`, `include_speakers`, `webhook_url` | | As for [TikTok](#tiktok-live-transcription) |

Pass exactly one of `video_id`, `url` or `channel`, by name: otherwise `ValueError` is raised before anything is sent. Starting a session on a live your organization already transcribes returns the running session, not a second one.

- **The session** is the same `LiveTranscriptionSession`, with `platform == "youtube"`. Its `room` is the live video: `room.id` the video ID, `room.url` its watch URL, `room.author.unique_id` the channel ID (`UC...`), `room.author.nickname` the channel's name.
- **The other methods** work as TikTok's: `stream_youtube_live_transcription_events`, `iter_youtube_live_transcription_segments`, `get_youtube_live_transcription`, `list_youtube_live_transcriptions` and `stop_youtube_live_transcription`, on both clients. Every session and every event has `platform`.
- **Each platform has its own paths.** The YouTube methods see YouTube sessions only: a TikTok session's id raises `NotFoundError` there, and the YouTube event stream carries YouTube sessions only. Event ids are numbered across both platforms, so the ids of one stream can skip numbers; the SDK resumes after the last id it received all the same.
- **Timing.** YouTube sends a live's sound in pieces of a few seconds: a final sentence typically comes five to ten seconds after it was said.
- **Webhooks.** A session started with a `webhook_url` sends `youtube_live_transcribe.segments` and `youtube_live_transcribe.ended`; `construct_webhook_event` returns them as a `LiveTranscriptionWebhookEvent`.

A video that is not live now (ended, not started yet, or not a live) raises `LiveEndedError`; a video that does not exist or is private, or a channel that does not exist or is not live now, raises `NotFoundError` (`live_not_found`). When YouTube does not serve the live or its sound (a live for members only or restricted by age, for example), `ServerError` is raised (502, `live_unavailable`). `TooManyActiveSessionsError`, `SystemOverloadError` and `AccessDeniedError` mean what they mean for TikTok; the number of LIVEs transcribed at once counts TikTok and YouTube together.

---

## TikTok LIVE Watch

`start_tiktok_live_watch` watches a TikTok LIVE room while it is on air: it writes what the picture shows, scene by scene, with the text readable on screen. It starts a **session** on a room that is on air (by room id, by streamer, or by LIVE URL) and returns at once; the room is then watched until the LIVE ends, you stop the session, or `max_duration_minutes` is reached. How many LIVEs can be watched at once depends on the plan: see the [limits](https://docs.vidnavigator.com/api-reference/rate-limiting).

What is said is not in the scenes: for the words, use [LIVE transcription](#tiktok-live-transcription). A LIVE can be watched and transcribed at the same time, in two sessions. For a recorded video, use [`watch_video`](#watch).

```python
started = client.start_tiktok_live_watch(username="tiktok", max_duration_minutes=10)
session = started.data.session

# Each scene as it is written, over one connection. after=0 reads the session from its first event.
for event in client.stream_tiktok_live_watch_events(session.id, after=0):
    if event.event == "scene":
        scene = event.scene
        print(f"[{scene.start:.1f}s - {scene.end:.1f}s] {scene.description}")
        if scene.on_screen_text:
            print("  on screen:", scene.on_screen_text)
    elif event.event == "ended":
        print("over:", event.data["end_reason"])
```

| Parameter | Type | Description |
|---|---|---|
| `room_id` | `str` | A LIVE room id, e.g. the `id` of a [LIVE search](#tiktok-live-search) room |
| `username` | `str` | The streamer, with or without `@`: their current LIVE |
| `url` | `str` | `https://www.tiktok.com/@username/live`, the profile URL, or a room's `share_url` |
| `max_duration_minutes` | `int` | The session stops by itself once this many minutes were watched |
| `webhook_url` | `str` | Optional: the scenes and the end of the session are posted there. See [Webhooks](#webhooks); your account-level default webhook is not used here. |

Pass exactly one of `room_id`, `username` or `url`. Starting a session on a room your organization already watches returns the running session, not a second one.

**A scene** (`LiveScene`) has `seq` (from 1, without gaps), `start` and `end` in seconds of LIVE watched since the start of the session, `description`, `on_screen_text` (empty when there is none) and `timestamp`. It typically comes five to fifteen seconds after it was on air, and never changes. A person, a place or an object already seen is referred to as such ("the same woman").

**The event stream.** `stream_tiktok_live_watch_events(session_id)` is a generator of `LiveWatchEvent` (`event`, `id`, `session_id`, `platform`, `data`):

- `"started"`: the session starts watching.
- `"scene"`: a new scene, in `event.scene`.
- `"ended"`: the session is over. `event.data` has `status`, `end_reason`, `error`, `duration_seconds`, `billed_seconds` and `scenes_count`.

`after`, `reconnect`, the reconnection by the SDK and closing the generator work as for the [transcription stream](#tiktok-live-transcription). Without a `session_id`, the stream carries the events of every TikTok watch session of your organization.

**Polling instead.** `get_tiktok_live_watch(session_id, after_seq)` returns the session and the scenes after `after_seq`; `iter_tiktok_live_watch_scenes(session_id)` does the loop and yields every scene until the session is over:

```python
for scene in client.iter_tiktok_live_watch_scenes(session.id):
    print(scene.seq, scene.description)

state = client.get_tiktok_live_watch(session.id).data.session
print(state.status, state.end_reason, state.scenes_count)  # "ended" "max_duration_reached" 84
```

`list_tiktok_live_watches()` lists the sessions in progress (`"all"` adds the ended ones), and `stop_tiktok_live_watch(session_id)` stops one. A session nobody follows for a while (no stream open on it, no read, no webhook delivering) stops by itself with `end_reason` `"no_reader"`. With the [async client](#async-client), the same methods are awaited, and the two generators are read with `async for`.

A LIVE that is not on air raises `LiveEndedError`; a room or account that does not exist raises `NotFoundError` (`live_not_found`), as does an unknown session (`session_not_found`). `SystemOverloadError` means the service cannot take one more LIVE right now: nothing was started, retry after `exc.retry_after_seconds`. `TooManyActiveSessionsError` means your organization already watches as many LIVEs at once as it may, TikTok and YouTube together and counted apart from the LIVEs it transcribes: stop a session or wait for one to end. `AccessDeniedError` means the plan does not include it.

How long sessions and scenes are kept, the limits and the prices: see the [documentation](https://docs.vidnavigator.com).

---

## YouTube LIVE Watch

`start_youtube_live_watch` watches a YouTube live while it is on air: the same sessions, scenes, events and options as [TikTok LIVE watch](#tiktok-live-watch), on YouTube's own paths. Identify the live by `video_id`, by `url`, or by `channel` (the live it broadcasts now).

```python
started = client.start_youtube_live_watch(channel="@newschannel", max_duration_minutes=10)
session = started.data.session
print(session.platform, session.room.id, session.room.author.nickname)  # youtube aBcDeFgHiJk News Channel

for event in client.stream_youtube_live_watch_events(session.id, after=0):
    if event.event == "scene":
        print(f"[{event.scene.start:.1f}s] {event.scene.description} | {event.scene.on_screen_text}")
    elif event.event == "ended":
        print("over:", event.data["end_reason"])
```

| Parameter | Type | Description |
|---|---|---|
| `video_id` | `str` | The ID of a video that is live now, e.g. the `id` of a [live broadcast](#live-broadcasts) |
| `url` | `str` | The live's URL (`https://www.youtube.com/watch?v=<id>`, `https://youtu.be/<id>`, `https://www.youtube.com/live/<id>`), or a channel URL (`https://www.youtube.com/@handle`, its `/live` page, `https://www.youtube.com/channel/UC...`): its live now |
| `channel` | `str` | A channel, by `@handle`, channel URL or channel ID (`UC...`): the live it broadcasts now |
| `max_duration_minutes`, `webhook_url` | | As for [TikTok](#tiktok-live-watch) |

Pass exactly one of `video_id`, `url` or `channel`, by name: otherwise `ValueError` is raised before anything is sent. Starting a session on a live your organization already watches returns the running session, not a second one.

- **The session** is the same `LiveWatchSession`, with `platform == "youtube"`; its `room` is the live video, as for [YouTube LIVE transcription](#youtube-live-transcription).
- **The other methods** work as TikTok's: `stream_youtube_live_watch_events`, `iter_youtube_live_watch_scenes`, `get_youtube_live_watch`, `list_youtube_live_watches` and `stop_youtube_live_watch`, on both clients.
- **Each platform has its own paths.** The YouTube methods see YouTube sessions only: a TikTok session's id raises `NotFoundError` there.
- **Timing.** YouTube sends a live in pieces of a few seconds: a scene typically comes ten to twenty seconds after it was on air.
- **Webhooks.** A session started with a `webhook_url` sends `youtube_live_watch.scenes` and `youtube_live_watch.ended`; `construct_webhook_event` returns them as a `LiveWatchWebhookEvent`.

The errors are those of [YouTube LIVE transcription](#youtube-live-transcription): `LiveEndedError`, `NotFoundError` (`live_not_found`), `ServerError` (502, `live_unavailable`: YouTube does not serve the live or its picture), `TooManyActiveSessionsError`, `SystemOverloadError` and `AccessDeniedError`.

---

## Semantic Search

### Search YouTube

`search_youtube(..., analyze=True)` makes the same YouTube search as without `analyze`, with the same parameters and the same pages, then reads each video found and analyses it against your query: its likes, the exact day it was published, a summary, the people, places and subjects it mentions, its best moment for the query, and a relevance score. The videos come ranked, the best matches first. It takes longer and costs more than the search alone. Without `analyze`, `search_youtube` returns YouTube's own results, as YouTube lists them: see [YouTube lists](#youtube-lists).

```python
results = client.search_youtube(
    query="how to train a neural network from scratch",
    analyze=True,
    upload_date="year",
    length="medium",
    max_results=5,
)

print(f"Found {results.data.total_found} results")
print(results.data.explanation)

for r in results.data.results:
    print(f"{r.title} ({r.published_date}, score: {r.relevance_score})")
    print(f"  {r.transcript_summary}")
    print(f"  Best moment at {r.timestamp}s: {r.relevant_text}")

# The next videos, analysed too: the query and the filters travel in the cursor.
if results.data.next_cursor:
    results = client.search_youtube(cursor=results.data.next_cursor, analyze=True)
```

It takes every parameter of the [search without AI](#search-results): `query`, `max_results`, `focus`, `upload_date`, `type`, `length`, `features`, `include_shorts`, `country`, `cursor` and `include_usage`. Two of them work a little differently:

| Parameter | With `analyze=True` |
|---|---|
| `max_results` | From 1 to 100 (default 20), also capped by your plan's limit. Each video analysed is billed, so this caps cost |
| `focus` | `"relevance"` (default): the best matches first. `"popularity"`: the videos that answer the query, most viewed first; `explanation` is then empty |

Each result is a `YouTubeAnalyzedVideo`: every field of a [listed video](#what-each-video-has) (`id`, `title`, `url`, `duration`, `views`, `published_text`, `published_at`, `channel`...), with the video's own `duration` and `views`, exact, plus:

| Field | Description |
|---|---|
| `likes` | Like count; `None` when it could not be read |
| `published_date` | The day the video was published, as its page gives it (`"2026-12-17"`) |
| `relevance_score` | How well the video answers the query, from 0 to 1 |
| `transcript_summary` | What the video says, in a few sentences |
| `people`, `places`, `key_subjects` | The people and places mentioned, by name, and the main subjects, in a few words each (lists of strings) |
| `timestamp`, `relevant_text` | Where the best moment for the query starts, in seconds, and what is said there |
| `query_relevance` | How the video answers the query |

`data.explanation` says why the first video is the best match, and `data.next_cursor` gives the next videos: send it back with `analyze=True`; it is `None` when YouTube has no more.

If your credits run out during the analysis, `search_youtube(..., analyze=True)` returns the videos found instead of raising: `results.status` is then `"partial"` and `results.error_code` is `"insufficient_credits_video_search"`. A video not analysed yet has its listed fields only (the fields of the analysis are `None`). A search that cannot start for lack of credits raises `PaymentRequiredError`.

```python
results = client.search_youtube(query="how to train a neural network from scratch", analyze=True)
if results.status == "partial":
    analysed = [r for r in results.data.results if r.relevance_score is not None]
    print(f"Credits ran out: {len(analysed)} of {len(results.data.results)} videos analysed")
```

### Search your uploaded files

Search the content of your [uploaded files](#file-uploads) in natural language. Results are ranked by relevance, with the timestamps where the matching content appears:

```python
results = client.search_files(
    query="customer feedback about pricing",
    namespace_ids=["ns_client_calls"],  # optional: scope to specific namespaces
)

for r in results.data.results:
    print(f"{r.name} (score: {r.relevance_score})")
    print(f"  Timestamps: {r.timestamps}")
    print(f"  {r.relevant_text}")
```

---

## File Uploads

Upload audio or video files for persistent storage. Once processed, files can be transcribed, searched, and used for extraction, just like online videos.

### Upload and process

```python
result = client.upload_file("./meeting.mp4", wait_for_completion=True)
file_id = result["file_id"]
print(result["file_status"])  # "completed"
```

With `wait_for_completion=False` (the default), the upload returns immediately and processing continues in the background. Check `get_file(file_id).data.file_info.status` until it is `"completed"`.

### Upload from a link

When the file is already online, give its link in place of the file:

```python
result = client.upload_file(source_url="https://example.com/recordings/meeting.mp4")
file_id = result["file_id"]
```

It becomes one of your files, processed like one sent from your computer, and the other options of `upload_file` work the same. Pass a path or a link, not both.

The link must lead to the file itself, without a sign-in, and stay valid while the file is `"processing"`. The page of a video on YouTube, TikTok or another platform is not a file: use `transcribe_video` or `watch_video` for it.

A link that clearly gives no file raises `BadRequestError`, and its `error_code` says why: `invalid_url`, `unsupported_url`, `source_url_unavailable`, `invalid_file_type` or `file_too_large`. When that is only found out later, the file ends as `"failed"` and `file_info.error_message` says why; `retry_file_processing(file_id)` tries the link again.

### Scenes of a file

What a video file shows is analyzed once and kept with the file. Ask for it at upload, or later for a file that is already there with `watch_file` (`POST /v1/watch/file`):

```python
import time

result = client.upload_file("./recipe.mp4", include_scenes=True)   # at upload
file_id = result["file_id"]
# or, for an existing file:
client.watch_file(file_id)

while True:
    resp = client.get_file(file_id)
    info = resp.data.file_info
    if info.status == "completed" and info.scenes_status in ("completed", "failed"):
        break
    time.sleep(3)

for scene in resp.data.scenes or []:
    print(f"[{scene.start:.0f}s] {scene.description} | on screen: {scene.on_screen_text}")
```

`file_info.scenes_status` is `"none"` (never asked for), `"processing"`, `"completed"` or `"failed"`; when it failed, `file_info.scenes_error` says why (an audio file has no picture: `frames_not_available`). Once completed, `file_info.frames_analyzed` is the number of frames read.

Once the scenes are there, `extract_file_data` uses them with `include_scenes=True`. Asked on a file that has none, it raises `ScenesNotAvailableError`:

```python
from vidnavigator import ScenesNotAvailableError

try:
    resp = client.extract_file_data(file_id=file_id, what_to_extract="What is written on the label?", include_scenes=True)
except ScenesNotAvailableError as exc:
    if exc.scenes_status == "none":
        client.watch_file(file_id)   # start them, then call again once completed
```

What the scenes of a file are billed: see the [documentation](https://docs.vidnavigator.com/api-reference/usage-costs).

### Speakers of a file

To know which voice says what in a file, pass `include_speakers=True` at the upload: each segment of its transcript then has a `speaker` label.

```python
result = client.upload_file("./interview.mp3", include_speakers=True, wait_for_completion=True)

resp = client.get_file(result["file_id"])
for segment in resp.data.transcript or []:
    print(f"{segment.speaker}: {segment.text}")
# A: Welcome back. Who is with us today?
# B: Hi, thanks for having me.
```

The label tells voices apart, it does not identify people. With `get_file(file_id, transcript_text=True)`, the text has one line per speaker turn, each starting with its label (`A: ...`). When the speakers could not be told apart, the transcript comes without labels and `resp.data.speakers_error` is set (`speakers_not_available`).

The choice is made at the upload, and `retry_file_processing` keeps it. To get the labels of a file uploaded without the option, upload it again.

### Retrieve a file and its transcript

```python
resp = client.get_file(file_id)  # pass transcript_text=True for a single string
info = resp.data.file_info

print(f"{info.name} ({info.duration}s, {info.status})")
print(f"Namespaces: {[ns.name for ns in info.namespaces or []]}")

for segment in resp.data.transcript or []:
    print(f"[{segment.start:.1f}s] {segment.text}")
```

### List and filter files

```python
resp = client.get_files(limit=20, status="completed")
for f in resp.data.files:
    print(f"{f.name} -- {f.status}")

# Filter by namespace
resp = client.get_files(namespace_id="ns_client_calls")

# Paginate
resp = client.get_files(limit=20, offset=20)
print(resp.data.has_more)
```

### File management

```python
client.get_file_url(file_id)            # signed download URL
client.retry_file_processing(file_id)   # retry after failure
client.cancel_file_upload(file_id)      # cancel in-progress processing
client.delete_file(file_id)             # permanently delete
```

---

## Namespaces

Organize uploaded files into namespaces. Use them to group content by project, client, topic, or any other category, then scope searches and listings to specific namespaces.

```python
# Create
ns = client.create_namespace(name="Client Calls")
print(ns.data.id)  # "ns_abc123"

# List all
for ns in client.get_namespaces().data:
    print(f"{ns.id}: {ns.name}")

# Rename
client.update_namespace("ns_abc123", name="Sales Calls")

# Upload a file into a namespace
client.upload_file("./call.mp3", namespace_ids=["ns_abc123"])

# Reassign a file's namespaces
resp = client.update_file_namespaces(file_id, namespace_ids=["ns_abc123", "ns_def456"])
print(resp.data.namespaces)  # updated namespace list

# Delete (files are unlinked, not deleted)
client.delete_namespace("ns_abc123")
```

---

## Per-call usage

Pass `include_usage=True` to see exactly which meters a call charged, how many credits were deducted, and (for AI features) how many LLM tokens were used.

It is supported by `get_transcript`, `transcribe_video`, `watch_video`, `extract_video_data`, `extract_file_data`, `search_youtube`, `list_youtube_search`, `list_youtube_live`, `list_youtube_channel_videos`, `get_youtube_live_info`, `search_snapchat`, `get_snapchat_hashtag_videos`, `get_snapchat_topic_videos`, `get_snapchat_trending_videos`, `get_snapchat_place_snaps`, `get_snapchat_profile`, `get_snapchat_video`, `search_facebook`, `list_facebook_posts`, `get_facebook_post`, `list_facebook_comments`, `search_instagram`, `get_instagram_profile`, `list_instagram_posts`, `list_instagram_reels`, `get_instagram_post`, `list_instagram_comments`, `search_files`, `get_tweet_statement`, `scrape_tiktok_profile`, `search_tiktok`, `get_tiktok_profile_scrape`, `get_tiktok_search`, and `job.result(include_usage=True)`. For background jobs, usage appears once the job is `completed`; failed jobs have all their charges reverted.

```python
resp = client.search_youtube(query="react best practices", include_usage=True)

usage = resp.usage
if usage:
    print(f"Credits this call: {usage.total_credits}")
    if usage.credits_remaining_after is not None:
        print(f"Credits left: {usage.credits_remaining_after}")

    for charge in usage.charges or []:
        print(f"  {charge.service_type}: {charge.quantity} unit(s), {charge.credits} credits")

    # LLM token tally (extract / YouTube search with analyze=True / tweet analysis)
    tokens = usage.analysis_tokens
    if tokens:
        print(f"  LLM tokens: {tokens.total_tokens}")
```

| Field | Description |
|---|---|
| `charges` | List of `UsageCharge` (one per meter): `service_type`, `quantity`, `credits`, `waived`, `credits_saved`, and (analysis only) nested `tokens` |
| `total_credits` | Net credits deducted by the call |
| `credits_remaining_after` | Credits left on the account (monthly + purchased) after the call's charges; `None` on plans without a credit limit |
| `waived` | Present when charges were waived (`waived.credits_saved`) |
| `analysis_tokens` | The LLM token counts (`prompt_tokens`, `completion_tokens`, `total_tokens`) |
| `charge_for(service_type)` | The charge entry for one meter, e.g. `usage.charge_for("transcription_hour")` |

Meters: `standard_request`, `residential_request`, `transcription_hour`, `watch_hour`, `analysis_request`, `search_request` and `scene_analysis_hour`. `watch_hour` replaces `frame_analysis`, the former meter of the scenes. What each meter costs: see the [documentation](https://docs.vidnavigator.com/api-reference/usage-costs).

---

## Usage & Billing

```python
usage = client.get_usage().data

print(f"Credits: {usage.credits.monthly_remaining} / {usage.credits.monthly_total}")
print(f"Storage: {usage.storage.used_formatted} / {usage.storage.limit_formatted}")

if usage.usage:
    print(f"Standard requests: {usage.usage.standard_request.used}")
    print(f"Residential requests: {usage.usage.residential_request.used}")
    print(f"Search requests: {usage.usage.search_request.used}")
    print(f"Analysis requests: {usage.usage.analysis_request.used}")
    print(f"Transcription hours: {usage.usage.transcription_hour.used}")
    if usage.usage.watch_hour:
        print(f"Hours of video watched: {usage.usage.watch_hour.used}")
    if usage.usage.scene_analysis_hour:
        print(f"Scene analysis hours: {usage.usage.scene_analysis_hour.used}")
```

`usage_period` and `billing_period` have `start` and `end` as ISO date strings, or `None` when the account has no subscription period. `usage.usage.frame_analysis` (unit `"frames"`) counts the scenes charged in the former unit, before `watch_hour`. `usage.usage.live_transcription_hour` (unit `"hours"`) counts the hours of TikTok and YouTube LIVE transcribed, and `usage.usage.live_watch_hour` those watched.

---

## Error Handling

Every API error maps to a specific exception, and all of them inherit from `VidNavigatorError`:

```python
from vidnavigator import NotFoundError, RateLimitExceededError, VidNavigatorError

try:
    client.get_file("nonexistent-id")
except NotFoundError:
    print("File not found")
except RateLimitExceededError:
    print("Rate limit hit -- slow down")
except VidNavigatorError as exc:
    print("Something else went wrong:", exc)
```

| Exception | Status | When |
|---|---|---|
| `BadRequestError` | 400 | Invalid parameters or schema, or a [link](#upload-from-a-link) that gives no file (`source_url_unavailable`, `unsupported_url`, `file_too_large`...) |
| `AuthenticationError` | 401 | Missing or invalid API key |
| `PaymentRequiredError` | 402 | Any 402. Its two subclasses below say which one |
| `InsufficientCreditsError` | 402 | Not enough credits (`insufficient_credits`); upgrade or top up. A `PaymentRequiredError`, from 3.1.0 |
| `AccessDeniedError` | 403 | Insufficient permissions, content that requires login or age verification, or the posts and reels of a private [Instagram](#instagram) profile (`profile_private`) |
| `NotFoundError` | 404 | Resource not found, including a [Snapchat](#snapchat) hashtag, topic, place, profile or video that does not exist (`hashtag_not_found`, `topic_not_found`, `place_not_found`, `profile_not_found`, `video_not_found`), a [Facebook](#facebook) page, profile, group or post that does not exist or is not public (`source_not_found`, `source_not_public`, `post_not_found`), an [Instagram](#instagram) profile or post that does not exist (`profile_not_found`, `post_not_found`), an unknown or expired job `task_id`, a YouTube channel that does not exist (`channel_not_found`), or no such [YouTube live](#youtube-live-info) or TikTok LIVE room (`live_not_found`) |
| `ScenesNotAvailableError` | 409 | `include_scenes=True` on a file that has no scenes yet (check `.scenes_status`) |
| `LiveEndedError` | 409 | A LIVE transcription ([TikTok](#tiktok-live-transcription) or [YouTube](#youtube-live-transcription)) or a LIVE watch ([TikTok](#tiktok-live-watch) or [YouTube](#youtube-live-watch)) asked on a LIVE that is not on air (`live_ended`) |
| `StorageQuotaExceededError` | 402 | The storage of the plan is full (`storage_quota_exceeded`, on upload). A `PaymentRequiredError`, from 3.0.2 |
| `RateLimitExceededError` | 429 | Too many requests (`rate_limit_exceeded`): see the [rate limits](https://docs.vidnavigator.com/api-reference/rate-limiting) |
| `TooManyActiveJobsError` | 429 | Too many background jobs already running, or too many files given as [links](#upload-from-a-link) still on their way (`too_many_active_jobs`): call again once one is finished. Subclass of `RateLimitExceededError`. |
| `TooManyActiveSessionsError` | 429 | Your organization already transcribes, or already watches, as many LIVEs at once as it may, TikTok and YouTube together (`too_many_active_sessions`). Not a `RateLimitExceededError`: waiting and calling again does not help, a session has to end first |
| `GeoRestrictedError` | 451 | Content unavailable in your region |
| `SystemOverloadError` | 503 | Temporary overload (check `.retry_after_seconds`) |
| `ServerError` | 5xx | Unexpected server error, or YouTube did not answer a [YouTube list](#youtube-lists) or a [YouTube live info](#youtube-live-info) call (502 `youtube_unavailable`, retry later), did not answer a [Snapchat](#snapchat) call (502 `snapchat_unavailable`, retry later), did not answer a [Facebook](#facebook) call (502 `facebook_unavailable`, retry in a moment), did not answer an [Instagram](#instagram) call (502 `instagram_unavailable`, retry in a few minutes) or did not serve a live to [transcribe](#youtube-live-transcription) or to [watch](#youtube-live-watch) (502 `live_unavailable`) |
| `TaskTimeoutError` | -- | A blocking call or `job.result()` hit its `timeout`. The job keeps running; resume with `.job` or `.task_id` |
| `WebhookSignatureError` | -- | A webhook delivery failed signature or timestamp verification |
| `VidNavigatorError` | -- | Base class for all errors, also raised for network failures |

API exceptions carry the details of the error response:

```python
from vidnavigator import BadRequestError

try:
    client.extract_video_data(video_url=url, schema={"type": "object", "properties": {"x": {"type": "nope"}}})
except BadRequestError as exc:
    print(exc.status_code)  # 400
    print(exc.error_code)   # "invalid_schema" -- machine-readable, safe to branch on
    print(exc.docs_url)     # link to the relevant docs, when provided
    print(exc.payload)      # the full JSON error body
```

The same exceptions, with the same fields, are raised when a background job fails.

---

## Configuration

```python
client = VidNavigatorClient(
    api_key="YOUR_API_KEY",       # or set VIDNAVIGATOR_API_KEY env var
    base_url="https://...",       # override for staging / self-hosted
    timeout=60,                   # per HTTP request, in seconds (default: 30)
    session=my_requests_session,  # bring your own requests.Session
)
```

The client's `timeout` applies to each HTTP request. It is separate from the `timeout` argument of job methods such as `transcribe_video(timeout=...)`, which limits how long to wait for a whole job.

Use the client as a context manager to close its HTTP session automatically:

```python
with VidNavigatorClient() as client:
    resp = client.get_transcript(video_url="...")
    print(resp.data.transcript)
```

One client can be reused for any number of calls. If you use threads, create one client per thread. For asyncio code, use [`AsyncVidNavigatorClient`](#async-client).

---

## What's new in 5.7.0

- **[Upload from a link](#upload-from-a-link):** `upload_file(source_url="https://example.com/recordings/meeting.mp4")` takes the link of a public audio or video file in place of the file. It becomes one of your files, with the same options and the same result as a file sent from your computer. `file_path` is now optional: pass exactly one of the two, or a `ValueError` is raised before anything is sent. On both clients.
- **`source_url`** on `FileInfo`: the link the file was given as, `None` for a file that was uploaded.
- `BadRequestError` also covers a link that gives no file (`source_url_unavailable`, `unsupported_url`, `invalid_url`, `invalid_file_type`, `file_too_large`), and `TooManyActiveJobsError` too many files given as links still on their way.
- `openapi.json`: this option added.

## What's new in 5.6.0

- **[Transcripts in another language](#translate-a-transcript):** `get_transcript(..., translate_to="fr")` and `transcribe_video(..., translate_to="fr")` also return the transcript in the language you choose, among 45, in `translation`: one segment for each segment, with the same times and `speaker`. `transcript` does not change. Also on `submit_transcribe_video`, on each video of a carousel, and on both clients.
- **`translation_error`** (`error`, `message`), when the transcript could not be translated: the rest of the result is complete. New models: `TranscriptTranslation`, `TranslationError`.
- **[Instagram](#instagram):** six methods on both clients, answered right away, without AI: `get_instagram_profile`, `list_instagram_reels` (with views, likes and comments), `list_instagram_posts`, `get_instagram_post`, `list_instagram_comments` and `search_instagram` (the popular reels of a keyword). The `url` of a reel goes to `transcribe_video`, `watch_video` or `extract_video_data`.
- `AccessDeniedError` also covers `profile_private`, `NotFoundError` covers `profile_not_found` and `post_not_found` for Instagram, and `ServerError` `instagram_unavailable` (502).
- **Direct links to files:** `video_url` also takes a direct link to a public audio or video file, such as `https://example.com/recordings/meeting.mp4`, in `transcribe_video` and `extract_video_data`, and to a video file in `watch_video`. This comes from the API: earlier versions of the SDK can use it too.
- `openapi.json`: the current one.

## What's new in 5.5.0

- **[Speaker labels](#speakers-of-a-file) on uploaded files:** `upload_file(..., include_speakers=True)` adds a `speaker` label (`A`, `B`...) to each segment of the transcript that `get_file` returns, to tell the voices of the file apart. It does not identify a person, and labels belong to one transcription: the same person can get another letter in another file. Designed for up to 8 speakers. The choice is made at the upload, and `retry_file_processing` keeps it. On both clients. The price of a transcription does not change.
- **`speakers_error`** (`error`, `message`) on the result of `get_file`, when the speakers could not be told apart: the transcript then comes without labels.
- `openapi.json`: this option added.

## What's new in 5.4.1

- **[Facebook](#facebook) counts have the names used everywhere else:** `views`, `likes`, `comments` and `shares` on a post, `likes` and `replies` on a comment. In 5.4.0 they were `views_count`, `reactions_count`, `comments_count`, `shares_count` and `replies_count`, which the API no longer sends. `likes` is the number of reactions of all types; `reactions` still gives each type.
- `openapi.json` copied from the API.

## What's new in 5.4.0

- **[Facebook](#facebook):** four methods on both clients, answered right away, without AI: `search_facebook` (public posts for a keyword, by date or in Facebook's own order, for a `country`), `list_facebook_posts` (the posts of a page, a public profile or a public group), `get_facebook_post` (one post, with its counts at the time of the call) and `list_facebook_comments` (the comments of a post, with their replies). The lists are read page by page with `cursor`. New models: `FacebookPost`, `FacebookAuthor`, `FacebookGroup`, `FacebookReactions`, `FacebookAttachment`, `FacebookSharedPost`, `FacebookComment`, `FacebookSource`, `FacebookCommentedPost` and one response per method.
- `openapi.json` copied from the API.

## What's new in 5.3.0

- **[TikTok](#tiktok-live-watch) and [YouTube](#youtube-live-watch) LIVE watch in real time:** `start_tiktok_live_watch` and `start_youtube_live_watch` start a session on a LIVE that is on air and write what its picture shows, scene by scene, with the text on screen. `stream_*_live_watch_events` yields each scene as it is written, `iter_*_live_watch_scenes` does the same by polling, and `get_`, `list_` and `stop_` manage the sessions, on both clients. New models: `LiveWatchSession`, `LiveScene`, `LiveWatchEvent`.
- **Webhooks:** `construct_webhook_event` returns a `LiveWatchWebhookEvent` for `tiktok_live_watch.scenes`, `tiktok_live_watch.ended`, `youtube_live_watch.scenes` and `youtube_live_watch.ended`.
- **`get_usage`** reports `usage.live_watch_hour`.
- `openapi.json` copied from the API.

## What's new in 5.2.0

- **[Speaker labels](#watch) on watched videos:** `watch_video(..., include_speakers=True)` adds a `speaker` label (`A`, `B`...) to each segment of the transcript, to tell the voices of the video apart. It does not identify a person, and labels belong to one transcription: the same person can get another letter in another video. Designed for up to 8 speakers. The transcript then always comes from speech-to-text, even when the video has captions. The scenes are not changed. Also on `submit_watch_video` and `client.watch`, on both clients.
- **`speakers_error`** (`error`, `message`) on the result, when the speakers could not be told apart: the transcript then comes without labels.
- `openapi.json` copied from the API.

## What's new in 5.1.0

- **[Speaker labels](#speech-to-text) on transcriptions:** `transcribe_video(..., include_speakers=True)` adds a `speaker` label (`A`, `B`...) to each segment of the transcript, to tell the voices of the video apart. It does not identify a person, and labels belong to one transcription: the same person can get another letter in another video. Designed for up to 8 speakers. Also on `submit_transcribe_video` and `client.transcribe`, on both clients. The price of a transcription does not change.
- **`speakers_error`** (`error`, `message`) on the result, and on each video of a carousel, when the speakers could not be told apart: the transcript then comes without labels. New model: `SpeakersError`.
- `openapi.json` copied from the API.

## What's new in 5.0.0

- **Breaking: `search_youtube(..., analyze=True)` is the same search as without `analyze`, plus the analysis.** It takes the same parameters (`upload_date`, `type`, `length`, `features`, `include_shorts`, `country`, `cursor`...), returns the same pages, and gives the next ones with `data.next_cursor`, to send back with `analyze=True`. See [Search YouTube](#search-youtube).
- **Breaking: `use_enhanced_search`, `start_year`, `end_year` and `duration` are removed**, and so are the `focus` values `"recency"` and `"brevity"`: the API no longer takes them. One of the four parameters raises `TypeError`; `focus="recency"` or `"brevity"` is refused by the API (`BadRequestError`, `invalid_parameter`). See the migration below.
- **Breaking: each analysed video is a `YouTubeAnalyzedVideo`:** the `YouTubeListedVideo` of the search (`id`, `published_text`, `published_at`, `is_short`, `channel_id`...) with `likes`, `published_date` (the exact day, `"2026-12-17"`) and the analysis. `people`, `places` and `key_subjects` are lists of strings. The response is a `YouTubeSearchAnalyzedResponse`, with `data.next_cursor`. `VideoSearchResponse`, `VideoSearchData` and `VideoSearchResult` are removed: see the migration below.
- **Partial results** (credits ran out mid-analysis) keep working: the videos found are returned with `status == "partial"`, those not analysed yet with their listed fields only.
- **`published_at`** on every `YouTubeListedVideo` (search results, live broadcasts, channel videos): when the video was published, estimated from `published_text` at the time of the answer (UTC, to the minute), off by up to one unit of that text. `None` when YouTube writes no age (a live broadcast, an upcoming one).
- The parameters of one mode no longer raise `ValueError` in the other: both take the same ones. Only the parameters you pass are sent, and `analyze` with every search. The client waits at least a minute for a search with analysis, as for the search alone.
- `openapi.json` copied from the API.

**Migration:** the parameters of `search_youtube(..., analyze=True)`, its results and the renamed models:

| In 4.x | In 5.0 |
|---|---|
| `start_year=` / `end_year=` | `upload_date=`: `"hour"`, `"today"`, `"week"`, `"month"` or `"year"` |
| `duration=300` (a maximum, in seconds) | `length=`: `"short"` (under 3 minutes), `"medium"` (3 to 20 minutes) or `"long"` (over 20 minutes) |
| `focus="recency"` | `upload_date=`, to keep the recent videos only |
| `focus="brevity"` | `length="short"` |
| `use_enhanced_search=` | Nothing: leave it out |
| `r.people[0].name` (and `places`, `key_subjects`) | `r.people[0]`: the name itself |
| `vidnavigator.models.VideoSearchResponse` | `vidnavigator.models.YouTubeSearchAnalyzedResponse` |
| `vidnavigator.models.VideoSearchData` | `vidnavigator.models.YouTubeSearchAnalyzedData` |
| `vidnavigator.models.VideoSearchResult` | `vidnavigator.models.YouTubeAnalyzedVideo` |

```python
# 4.x
results = client.search_youtube(query="how to train a neural network", analyze=True, start_year=2025, duration=300)

# 5.0
results = client.search_youtube(query="how to train a neural network", analyze=True, upload_date="year", length="short")
```

## What's new in 4.2.0

- **[Snapchat](#snapchat):** seven methods on both clients, answered right away, without AI: `search_snapchat` (videos, profiles, places and related hashtags for a keyword, for a `country`), `get_snapchat_hashtag_videos`, `get_snapchat_topic_videos`, `get_snapchat_trending_videos` (a country's Spotlight feed, with `cursor`), `get_snapchat_place_snaps`, `get_snapchat_profile` (with `include_snaps`) and `get_snapchat_video`. New models: `SnapchatVideo`, `SnapchatProfileResult`, `SnapchatPlace`, `SnapchatPlaceSnap`, `SnapchatProfile`, `SnapchatStory`, `SnapchatSnap` and one response per method.
- `openapi.json` copied from the API.

## What's new in 4.1.0

*2026-12-08*

- **[YouTube live info](#youtube-live-info):** `get_youtube_live_info` (by `video_id`, `url` or `channel`) returns one YouTube live right away: live, scheduled or ended, its viewers, likes, date line, description and channel; with `include_comments=True`, the latest messages of its chat (Super Chats and Super Stickers with their amount) and the pinned message. On both clients. New models: `YouTubeLive`, `YouTubeLiveComment`, `YouTubeLivePinnedComment` and `YouTubeLiveInfoResponse`. 1 `residential_request` per call, with or without the comments.
- **[TikTok LIVE room](#tiktok-live-room):** `get_tiktok_live_room(..., include_comments=True)` now costs 1 `residential_request`, as without the comments (it was 2). The method does not change.
- `openapi.json` copied from the API.

## What's new in 4.0.0

- **Breaking: `search_youtube` searches without AI by default.** It returns YouTube's own results, page by page, as a `YouTubeSearchListResponse`: the same call as `list_youtube_search`, with the same parameters (`upload_date`, `type`, `length`, `features`, `country`, `cursor`...). See [YouTube lists](#youtube-lists).
- **The AI search is `search_youtube(..., analyze=True)`**, with the parameters and the `VideoSearchResponse` of `search_youtube` in 3.x, partial results included. See [Search YouTube](#search-youtube).
- **A parameter of the other mode raises `ValueError`** before anything is sent, naming the mode it needs: `use_enhanced_search`, `start_year`, `end_year`, `duration` and `focus="recency"` or `"brevity"` need `analyze=True`; `upload_date`, `include_shorts`, `type`, `length`, `features`, `country` and `cursor` need the search without AI.
- **Typed for each mode:** type checkers know that `analyze=True` returns a `VideoSearchResponse`, and the default a `YouTubeSearchListResponse`.
- `list_youtube_search` stays, the same as `search_youtube` without `analyze`. On both clients.
- The API does not change: `POST /v1/youtube/search` without `analyze` is still the AI search. The SDK now sends `analyze` with every search.
- **Breaking: the deprecated methods, parameters and aliases are removed.** Each one has its replacement:

| Removed | Use instead |
|---|---|
| `get_youtube_transcript(...)` | `get_transcript(...)` |
| `search_videos(...)` | `search_youtube(..., analyze=True)` |
| `analyze_file_scenes(file_id)` | `watch_file(file_id)` |
| `detail=` on `watch_video`, `submit_watch_video` and `client.watch` | Nothing: leave it out. The API no longer used it |
| `RateLimitExceeded` | `RateLimitExceededError` |
| `JobTimeoutError` | `TaskTimeoutError` |
| `vidnavigator.models.ExtractionTokenUsage` | `vidnavigator.models.UsageBlock` |
| The 402 code `limit_exceeded` read as `InsufficientCreditsError` | Nothing: the API sends `insufficient_credits` since November 2026 (another 402 still raises `PaymentRequiredError`) |
| `usage.prompt_tokens`, `usage.completion_tokens` and `usage.total_tokens` on the `UsageBlock` | `usage.analysis_tokens` (`prompt_tokens`, `completion_tokens`, `total_tokens`), read from the `analysis_request` charge. The API no longer sent the flat copies |
| `task.data.error_message` on TikTok profile, search and LIVE search tasks | `task.data.error` (`error`, `message`, `http_status`), or let `job.result()` raise |
| `get_usage().data.usage.video_transcripts`, `youtube_transcripts`, `video_searches`, `video_analyses`, `video_scene_analyses` and `video_uploads` | The counters per meter: `standard_request`, `residential_request`, `search_request`, `analysis_request`, `transcription_hour`, `watch_hour`... The API no longer sent the old ones |

- **[YouTube LIVE transcription](#youtube-live-transcription):** `start_youtube_live_transcription` (by `video_id`, `url` or `channel`) transcribes a YouTube live as it is said, with the same sessions, events and options as TikTok's. With it come `list_youtube_live_transcriptions`, `get_youtube_live_transcription`, `stop_youtube_live_transcription`, `stream_youtube_live_transcription_events` and `iter_youtube_live_transcription_segments`, on both clients, and the webhook events `youtube_live_transcribe.segments` and `youtube_live_transcribe.ended`.
- **`platform`** (`"tiktok"` or `"youtube"`) on `LiveTranscriptionSession`, `LiveTranscriptionEvent` and the `data` of `LiveTranscriptionWebhookEvent`. The TikTok methods do not change; their list and their event stream carry TikTok sessions only, as the API now serves them.
- 4.0.0 also brings the changes of [3.7.0](#whats-new-in-370), which was not published on its own.

**Migration:** code that used `search_youtube()` for the AI analysis must now pass `analyze=True`.

```python
# 3.x
results = client.search_youtube(query="how to train a neural network", start_year=2023)

# 4.0
results = client.search_youtube(query="how to train a neural network", analyze=True, start_year=2023)
```

A call with only `query`, `max_results`, `include_usage` or `focus="relevance"` / `"popularity"` still runs without the change, but returns YouTube's own results instead of the AI ranking. A call with a parameter of the AI search raises `ValueError` until `analyze=True` is added.

## What's new in 3.7.0

- **[YouTube search filters](#search-results):** `list_youtube_search` takes `type` (`"videos"` without Shorts, or `"shorts"` alone), `length` (`"short"`, `"medium"`, `"long"`), `features` (`"hd"`, `"4k"`, `"subtitles"`, `"creative_commons"`...) and `country`, the country the search is made from (default `"us"`). Like the other filters, they travel in the cursor.
- **[YouTube live broadcasts](#live-broadcasts):** `list_youtube_live` lists the broadcasts live now for a keyword, with the people watching each one (`live_viewers`), one page per call. It takes `focus`, `features` and `country`, and returns the same `YouTubeSearchListResponse` as `list_youtube_search`. On both clients.

## What's new in 3.6.0

- **[YouTube lists](#youtube-lists), without AI:** `list_youtube_search` returns YouTube's own search results (filters `upload_date`, `focus`, `include_shorts`), and `list_youtube_channel_videos` the videos of a channel with the channel's details. Both answer right away, one page per call, and give the next page with `data.next_cursor`. On both clients. New models: `YouTubeListedVideo`, `YouTubeChannel`, `YouTubeSearchListResponse` and `YouTubeChannelVideosResponse`.
- **New error codes, on the existing classes:** `channel_not_found` (`NotFoundError`), `youtube_unavailable` (`ServerError`, 502), `invalid_channel` and `invalid_cursor` (`BadRequestError`).

## What's new in 3.5.1

- TikTok LIVE transcription: `end_reason` can be `"no_reader"`. Closing the event stream (Ctrl+C, `break`, `events.close()`) does not stop a session; a session nobody follows any more (no stream open on it, no read, no webhook) stops by itself after a short time, see the [guide](https://docs.vidnavigator.com/guides/tiktok-live-transcription). `stop_tiktok_live_transcription()` stops one at once.

## What's new in 3.5.0

- **[TikTok LIVE transcription](#tiktok-live-transcription) in real time**: `start_tiktok_live_transcription` starts a session on a room that is on air, `stream_tiktok_live_transcription_events` yields each sentence as it is said (it reconnects and resumes by itself), `get_tiktok_live_transcription` and `iter_tiktok_live_transcription_segments` read it by polling, `list_tiktok_live_transcriptions` and `stop_tiktok_live_transcription` manage the sessions. On both clients.
- **Two error classes:** `LiveEndedError` (the LIVE is not on air) and `TooManyActiveSessionsError` (the organization's own number of rooms at once is reached).
- **Webhooks:** `construct_webhook_event` returns a `LiveTranscriptionWebhookEvent` for `tiktok_live_transcribe.segments` and `tiktok_live_transcribe.ended`.
- **`get_usage`** reports `usage.live_transcription_hour`.

## What's new in 3.4.0

- **Extraction from the picture alone:** `include_transcript=False` with `include_scenes=True`, on `extract_video_data`, `submit_extract_video_data`, `client.extract_video` and `extract_file_data`. What is said is neither fetched nor transcribed.
- **Why a transcript is empty:** a video or a file without speech is a success, with an empty `transcript`. `data.transcript_error` says why on `transcribe_video`, on each video of a carousel and on `get_file`.

## What's new in 3.3.0

- **The SDK calls the new extraction paths:** `extract_video_data`, `submit_extract_video_data` and `client.extract_video` submit to `POST /v1/extract/async` and poll `GET /v1/extract/{task_id}` (the job's `check_status_url`). The job type is still `"extract_video"`, and nothing else changes: same parameters, same results.
- **`watch_file(file_id)`** starts the scene analysis of an uploaded file with `POST /v1/watch/file`, the file id in the JSON body; it returns a `FileScenesResponse`, as before. `analyze_file_scenes(file_id)` remained as an alias of `watch_file` until 4.0.0.

## What's new in 3.2.0

- **Watching is counted in hours of video.** The scenes (`watch_video`, and `include_scenes` on extraction, tweet analysis and uploaded files) are charged on the new `watch_hour` meter, in hours, instead of `frame_analysis`: read `usage.charge_for("watch_hour")` on a call, and `get_usage().data.usage.watch_hour` (unit `"hours"`) for the period. Prices: see the [documentation](https://docs.vidnavigator.com/api-reference/usage-costs).
- **`usage.frame_analysis` stays** in `get_usage`: it counts the scenes charged in frames earlier in the period. `frames_analyzed` is unchanged.
- **`detail` on watch is deprecated:** the API no longer uses it and the SDK no longer sends it. Removed in 4.0.0.

## What's new in 3.1.0

- **The same error classes as the JavaScript SDK.** Running out of credits raises `InsufficientCreditsError`, a `PaymentRequiredError`, so `except PaymentRequiredError` keeps working. `RateLimitExceeded` and `JobTimeoutError` are now `RateLimitExceededError` and `TaskTimeoutError`, as in JavaScript; the former names worked until 4.0.0.
- **The API's code for "not enough credits" is now `insufficient_credits`** (it was `limit_exceeded`). Both raised `InsufficientCreditsError` until 4.0.0, which reads `insufficient_credits` only; `exc.error_code` carries the code the API sent.

## What's new in 3.0.2

- **`search_youtube` no longer turns the enhanced search on by default.** `use_enhanced_search` now defaults to `False`, as the API and the JavaScript SDK do: searches are faster. Pass `use_enhanced_search=True` to keep the former behaviour.
- **`get_file` returns `frames_analyzed`.** The API sends it inside `file_info`, which had no such field, so it was lost: it is now `file_info.frames_analyzed`, and `data.frames_analyzed` gives the same value.
- **`get_usage` keeps every counter:** `usage.scene_analysis_hour` was dropped; it is now there next to `usage.frame_analysis`.
- **`get_usage` no longer fails on an account without a subscription period.** The API sends `null` dates then; `usage_period.start`, `usage_period.end`, `billing_period.start` and `billing_period.end` are now `None` instead of raising a validation error.
- **`search_youtube` returns partial results.** When credits run out during the analysis, the videos analysed so far are returned with `status == "partial"` and `error_code == "insufficient_credits_video_search"`, as the JavaScript SDK does. Before, they were only in the `PaymentRequiredError` raised.
- **`usage.credits_remaining_after`** is documented: the credits left on the account after the call's charges, `None` on plans without a credit limit.

## What's new in 3.0.1

- **`upload_file(..., wait_for_completion=True)` no longer stops after 30 seconds.** The API holds this request until the file is processed (up to 15 minutes, then it answers with the file still `processing`), so the client's timeout is raised to 16 minutes for this call only. Before, a file that took more than 30 seconds to process ended in `VidNavigatorError: Read timed out` while it kept processing.

## What's new in 3.0.0

- **Breaking: the analysis methods are removed**, with the API endpoints they called: `analyze_video`, `submit_analyze_video`, `analyze_file`, the `"analyze_video"` job type, and their models (`AnalysisResponse`, `AnalysisData`, `AnalysisResult`, `QueryAnswerDetail`, `AnalyzeVideoJob`, `AnalyzeVideoJobResponse`). Use `extract_video_data` / `extract_file_data` with `what_to_extract`: see [Upgrading to 3.0](#upgrading-to-30).
- **Scenes in tweet claim analysis:** `get_tweet_statement`, `submit_tweet_statement` and `client.tweet_statement` take `include_scenes=True`: what the tweet's video and the quoted tweet's video show is read as well. `TweetStatementData` carries `frames_analyzed` and, when a video's picture could not be read, `scenes_error`. See [Tweet claim analysis](#tweet-claim-analysis).

## What's new in 2.7.0

- **[Where each value comes from](#where-each-value-comes-from):** extraction results carry `evidence`, the moments of the video each field was taken from (`FieldEvidence`: `start`, `end`, `in_`), on `ExtractionApiResponse`, `ExtractVideoJob` and the `extract_video.completed` webhook event.
- **YouTube speech-to-text:** `transcribe_video` takes YouTube videos, and a YouTube video without captions is transcribed by `watch_video` and by `extract_video_data` (`transcribe=True`).

## What's new in 2.6.0

- **Extraction takes a standard JSON Schema**, the only schema format the API accepts now: `{"type": "object", "properties": {...}}`, with lowercase types. A Pydantic model's `model_json_schema()` can be passed as it is. The former format (`{"field": {"type": "String", ...}}`) is refused with `invalid_schema`: see [Schema format](#schema-format).
- **[Extraction without a schema](#without-a-schema):** `extract_video_data`, `submit_extract_video_data` and `extract_file_data` take `what_to_extract` alone; the schema written for it comes back on `.extraction_schema` (also on the `extract_video.completed` webhook event).

## What's new in 2.5.0

- **Scenes in extraction:** `include_scenes=True` on `extract_video_data` and `extract_file_data` uses what the video or file shows (its scenes, with the text on screen) together with the transcript. The results carry `frames_analyzed`. (The analysis methods got it too, and a background job; they were removed in 3.0.0.)
- **[Scenes of a file](#scenes-of-a-file):** `upload_file(..., include_scenes=True)`, `analyze_file_scenes(file_id)` (now `watch_file`), `file_info.scenes_status`, and the scenes in `get_file`. `ScenesNotAvailableError` when they are asked for and not there yet.

## What's new in 2.4.0

- **Watch:** [`watch_video`](#watch) / `client.watch` reads what a video shows, next to what it says: a list of scenes (`start`, `end`, `description`, `on_screen_text`) and the transcript, in one result. `detail` sets how closely the picture is followed, `include_transcript=False` returns the scenes only. Runs as a background job like `transcribe_video`, with `submit_watch_video`, `resume_job("watch", task_id)` and the `watch.completed` / `watch.failed` webhook events.

## What's new in 2.3.1

- **YouTube search:** `focus="recency"` puts the most recent videos first, next to `"relevance"`, `"popularity"` and `"brevity"`. The `start_year`, `end_year` and `duration` filters are described precisely in [Search YouTube](#search-youtube).

## What's new in 2.3.0

- **TikTok LIVE room:** [`get_tiktok_live_room`](#tiktok-live-room) returns one room right away, by room id, streamer or LIVE URL: live or ended, viewers, new followers, the streamer's bio, and with `include_comments=True` its latest comments, pinned comment, intro and top viewers.

## What's new in 2.2.0

- **TikTok LIVE search:** `search_tiktok_live` / `client.tiktok_live_search`, with typed rooms and their stream URLs.
- **`country` on TikTok keyword search**, plus the `stats.videos_fetched` and `items_*` counters.
- **[Operation objects](#operation-objects)**, as in the JavaScript SDK: `client.tiktok_search(...)`, `.submit(...)`, `.resume(task_id)`, for every background job.
- **TikTok results come whole:** `scrape_tiktok_profile`, `search_tiktok`, `search_tiktok_live` and `job.result()` on TikTok jobs now return every item, all pages merged, like the JavaScript SDK. Before, they returned the first 50. Pass `limit` to keep getting one page.

## Upgrading to 3.0

Version 3.0 removes the analysis methods, as the API removed their endpoints. Every analysis is an extraction now: say what you want in `what_to_extract`, or name the fields in a `schema` to get the same ones every time.

| In 2.x | In 3.0 |
|---|---|
| A summary of a video | `extract_video_data(video_url=..., what_to_extract="a three-sentence summary")` |
| The answer to a `query` | `extract_video_data(video_url=..., what_to_extract="a three-sentence summary and the answer to: ...")` |
| `transcript_analysis.people`, `places`, `key_subjects` | Name them as fields of a `schema` (see [Summarize a video or ask a question about it](#summarize-a-video-or-ask-a-question-about-it)); the extracted values are in `resp.data` |
| `include_scenes=True` | The same parameter on `extract_video_data`; `resp.frames_analyzed`, `resp.scenes_error` and `resp.transcript_error` are on the response itself. For the scenes themselves, use [`watch_video`](#watch). |
| A long video, as a background job | `extract_video_data` always runs as a [background job](#background-jobs); `submit_extract_video_data` returns the handle |
| An uploaded file | `extract_file_data(file_id=..., what_to_extract=...)`, with `include_scenes=True` once the file's scenes are there |
| `transcript_text=True` to get the transcript with the analysis | `get_transcript` (or `get_file` for an uploaded file) |

## Upgrading from 1.x

Version 2.0 runs speech-to-text and TikTok operations as background jobs. Most code keeps working unchanged. Check these points:

| In 1.x | In 2.0 |
|---|---|
| `transcribe_video`, `extract_video_data` and `get_tweet_statement` made one long HTTP request | They submit a job and poll it. Same arguments and return types, and no media duration limit. They can raise `TaskTimeoutError` (default wait: one hour). |
| `extract_video_data(..., include_usage=True).usage.total_tokens` | Use `usage.analysis_tokens.total_tokens` |
| `submit_tiktok_profile_scrape` / `submit_tiktok_search` returned the submit response | They return a `Job`. `job.data.task_id` still works; **`job.status` is now a method**, so replace `task.status == "success"` checks. |
| Manual polling loops on `get_tiktok_profile_scrape` | `scrape_tiktok_profile(...)`, or `job.result()` on a submitted job |
| `task.data.error_message` on failed TikTok tasks | Removed in 4.0.0; read `task.data.error` (`error`, `message`, `http_status`), or let `job.result()` raise |
| A 401 raised the generic `VidNavigatorError` | It raises `AuthenticationError` |

New in 2.0: `submit_transcribe_video`, `submit_extract_video_data`, `submit_tweet_statement`, `scrape_tiktok_profile`, `search_tiktok`, `resume_job`, `webhook_url` on every job method, `sort_by` and `published_within` for TikTok search, the webhook helpers, and `status_code` / `error_code` / `docs_url` / `payload` on every API exception.

---

## Requirements

- Python 3.8+
- [`requests`](https://pypi.org/project/requests/) >= 2.31
- [`pydantic`](https://pypi.org/project/pydantic/) >= 1.10 (v1 and v2 both supported)
- [`httpx`](https://pypi.org/project/httpx/) >= 0.23, for `AsyncVidNavigatorClient` only (`pip install "vidnavigator[async]"`)

---

## Documentation

Full API reference and guides: **[docs.vidnavigator.com](https://docs.vidnavigator.com)**

---

## License

Apache License 2.0 -- see [LICENSE](LICENSE) for details.
