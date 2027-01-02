"""Shared settings for the KTV karaoke player.

Edit here to change lists or timings (background music, gap clips,
captions, buffer/retries) — karaoke.py reads everything from this file.
"""

import re

# ── Background music ────────────────────────────────────────────────────
# Optional local video/audio file played immediately at startup (<0.2s,
# no network wait). Relative paths resolve from the project/.exe folder.
# Leave empty or point to a file (e.g. "assets/startup.mp4").
# Missing file is fine: startup falls back to BGM playlist/singles.
STARTUP_BGM_VIDEO = "assets/startup_take_me_hand.mp4"

# Alternates turns: one random song from BGM_LIST_URL, then one random
# "single". Singles come from BGM_SINGLES if non-empty, otherwise from
# your favorites + history (falling back to the playlist if both empty).
BGM_LIST_URL = "https://youtube.com/playlist?list=PLcZqaKFEWUQJDO3-7YzmzO5NdnAjkSIsH"
BGM_SINGLES: list[str] = []  # optional explicit single-song URLs
BGM_LIST_LIMIT = None  # None = whole playlist; N = first N tracks
BGM_LIST_RETRY_MS = 15000  # playlist load failed: retry after this
BGM_RETRY_MS = 1000  # wait before next BGM track after a failure
BGM_MAX_FAILURES = 6  # consecutive BGM failures before giving up
BGM_RESUME_MIN_LEFT_S = 5  # resume: <this many s left -> next track

# ── Gap clips (between songs) ───────────────────────────────────────────
# A random GAP_SECONDS section of one of these plays with a 下一首 caption.
# Each entry: YouTube URL / local file, fixed "segments" [(start,end),...]
# or "random_length" seconds picked at random.
# Missing local gap file is left out; transition falls back to BGM.
GAP_CLIPS = [{"source": "assets/gap_the_ocean.mp4",
              "random_length": 10}]
GAP_SECONDS = 10
SONG_TRANSITION_MS = 10000  # BGM fallback transition length (10s)
GAP_HEALTH_CHECK_MS = 2000  # re-prepare dropped gap clip
GAP_RANDOM_SKIP_START = 5  # random sections avoid first seconds
GAP_RANDOM_SKIP_END = 15  # ...and last seconds of the video


def _app_base_dir() -> str:
    import os
    import sys
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _build_gap_sections():
    import os
    base_dir = _app_base_dir()
    sections = []
    for clip in GAP_CLIPS:
        if isinstance(clip, str):
            clip = {"source": clip, "random_length": GAP_SECONDS}
        else:
            clip = dict(clip)
        src = clip.get("source", "")
        if src and not src.startswith("http"):
            resolved = src if os.path.isabs(src) else os.path.join(base_dir, src)
            if not os.path.isfile(resolved):
                continue  # missing local files are left out
            clip["source"] = resolved
        sections.append(clip)
    return sections


GAP_SECTIONS = _build_gap_sections()  # built from GAP_CLIPS; don't edit

# ── Captions ────────────────────────────────────────────────────────────
START_MESSAGE = "請點歌"
NO_SONG_MESSAGE = "沒歌啦"
NEXT_SONG_PREFIX = "下一首: "
IDLE_MESSAGE = "🎤 Search for a song..."
OVERLAY_SIZE = 34
OVERLAY_OPACITY = 210  # 0-255 (Tk labels opaque; kept for tuning)
OVERLAY_Y = 24  # caption distance from top (px)
# Back-compat aliases
CAPTION_BEFORE_FIRST = START_MESSAGE
CAPTION_QUEUE_EMPTY = NO_SONG_MESSAGE
CAPTION_NEXT_PREFIX = NEXT_SONG_PREFIX
CAPTION_FONT_SIZE = 20
CAPTION_RELY = 0.2  # upper-left caption (relx=0.2, rely=0.2, NW)

# ── Mobile remote / LAN web server ─────────────────────────────────────
REMOTE_ENABLED = True
REMOTE_PORT = 8080  # auto-tries 8080..8090 if busy

# ── Playback reliability ────────────────────────────────────────────────
NETWORK_CACHING_MS = 2000  # VLC read-ahead buffer (songs + BGM)
GAP_NETWORK_CACHING_MS = 400  # shorter read-ahead buffer for 10s gap clips
BUFFER_SECONDS = NETWORK_CACHING_MS // 1000
SONG_RETRIES = 2
SONG_RETRY_DELAY_MS = 1500
MAX_RETRIES = SONG_RETRIES
# A song that never reaches Playing is retried, not left stuck:
# extraction gets SONG_EXTRACT_TIMEOUT_S, VLC Opening/Buffering
# then gets SONG_START_TIMEOUT_S.
SONG_EXTRACT_TIMEOUT_S = 45
SONG_START_TIMEOUT_S = 20
EXTRACT_DEADLINE_S = 40  # cap total yt-dlp client attempts per stream
NEXT_SONG_WAIT_S = 30  # gap/BGM keeps running this long for next song
STREAM_CACHE_TTL_S = 1800  # how long a fetched play link is reused
HISTORY_MAX = 100
# Prefer H.264 (avc1) for VLC compatibility; fall back to any codec.
# Prefer a combined audio+video stream: separate video + input-slave
# audio can play silently in VLC. Fall back to split streams.
# Combined audio+video H.264 first (split video + input-slave audio can
# stall silently, and some clients' video-only URLs 403 in VLC);
# taller combined still beats split, capped 1080p for software decode.
FORMAT_SELECTOR = (
    "best[vcodec^=avc1][height<=720][acodec!=none]/"
    "best[height<=720][acodec!=none]/"
    "best[vcodec^=avc1][height<=1080][acodec!=none]/"
    "best[height<=1080][acodec!=none]"
)
FORMAT_SELECTOR_SPLIT = (
    "bv*[height<=720][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=720][vcodec^=avc1]+ba"
    "/bv*[height<=720]+ba/b[height<=720]/bv*+ba/b"
)
# YouTube clients to try, in order. The default client set can return
# VISIONOS video-only URLs (itag 136) that VLC gets HTTP 403 on.
# web_safari/tv give combined (HLS) streams; android_vr gives a
# combined stream whose URL VLC can open. Each candidate URL is
# validated before use; 403s fall through to the next attempt.
# Combined attempts all run before split input-slave ones (split audio
# can stall silently while video keeps playing): last resort only.
YT_CLIENT_ATTEMPTS = [
    (None, FORMAT_SELECTOR_SPLIT),
    (None, FORMAT_SELECTOR),
    (["web_safari"], FORMAT_SELECTOR),
    (["tv"], FORMAT_SELECTOR),
    (["mweb"], FORMAT_SELECTOR),
    (["web"], FORMAT_SELECTOR),
    (["tv_embedded"], FORMAT_SELECTOR),
    (["ios"], FORMAT_SELECTOR),
    (["android"], FORMAT_SELECTOR),
    (["android_vr"], FORMAT_SELECTOR),
    (["web"], FORMAT_SELECTOR_SPLIT),
    (["android_vr"], FORMAT_SELECTOR_SPLIT),
]
VLC_USER_AGENT = "VLC/3.0.20 LibVLC/3.0.20"
# --avcodec-hw=none avoids D3D11VA driver hangs when rapidly switching
# embedded streams on Windows; 720p H.264 software decode is lightweight.
VLC_ARGS = ["--no-xlib", "--no-video-title-show", "--avcodec-hw=none",
            f"--network-caching={NETWORK_CACHING_MS}"]
VLC_OPTIONS = VLC_ARGS

_TITLE_NOISE = re.compile(r"(?i)\b(?:ktv|karaoke)\b|伴唱(?:版)?|\s*(?:版|帶|version)\s*$")


def clean_title(title: str) -> str:
    """Strip KTV / 伴唱 / karaoke (case-insensitive) from a song name."""
    cleaned = _TITLE_NOISE.sub("", title or "")
    cleaned = re.sub(r"[\[\(【（]\s*[\]\)】）]", "", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -|·")
    return cleaned or (title or "Unknown").strip()
