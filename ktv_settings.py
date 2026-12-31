"""Shared settings for the KTV karaoke player.

Edit here to change lists or timings (background music, gap clips,
captions, buffer/retries) — karaoke.py reads everything from this file.
"""

import re

# ── Background music ────────────────────────────────────────────────────
# Alternates turns: one random song from BGM_LIST_URL, then one random
# "single". Singles come from BGM_SINGLES if non-empty, otherwise from
# your favorites + history (falling back to the playlist if both empty).
BGM_LIST_URL = "https://youtube.com/playlist?list=PLcZqaKFEWUQJDO3-7YzmzO5NdnAjkSIsH"
BGM_SINGLES: list[str] = []  # optional explicit single-song URLs

# ── Gap clips (between songs) ───────────────────────────────────────────
# A random GAP_SECONDS section of one of these plays with a 下一首 caption.
GAP_CLIPS = ["https://www.youtube.com/watch?v=Cvxu9yd_-YY"]
GAP_SECONDS = 10
SONG_TRANSITION_MS = 5000  # BGM fallback transition length
GAP_HEALTH_CHECK_MS = 2000  # re-prepare dropped gap clip

# ── Captions ────────────────────────────────────────────────────────────
CAPTION_BEFORE_FIRST = "請點歌"
CAPTION_QUEUE_EMPTY = "沒歌啦"
CAPTION_NEXT_PREFIX = "下一首: "
CAPTION_FONT_SIZE = 20
CAPTION_OPACITY = 1.0  # Tk labels are opaque; kept for parity/tuning
CAPTION_RELY = 0.92  # vertical position (0=top, 1=bottom)

# ── Playback reliability ────────────────────────────────────────────────
BUFFER_SECONDS = 2
MAX_RETRIES = 2
HISTORY_MAX = 100
# Prefer H.264 (avc1) for VLC compatibility; fall back to any codec.
# Prefer a combined audio+video stream: separate video + input-slave
# audio can play silently in VLC. Fall back to split streams.
# Combined audio+video H.264 first (split video + input-slave audio can
# play silently, and some clients' video-only URLs 403 in VLC).
FORMAT_SELECTOR = (
    "best[vcodec^=avc1][height<=720][acodec!=none]/"
    "best[height<=720][acodec!=none]"
)
FORMAT_SELECTOR_SPLIT = (
    "bestvideo[vcodec^=avc1][height<=720]+bestaudio/best"
)
# YouTube clients to try, in order. The default client set can return
# VISIONOS video-only URLs (itag 136) that VLC gets HTTP 403 on.
# web_safari/tv give combined (HLS) streams; android_vr gives a
# combined stream whose URL VLC can open. Each candidate URL is
# validated before use; 403s fall through to the next attempt.
YT_CLIENT_ATTEMPTS = [
    (["web_safari"], FORMAT_SELECTOR),
    (["tv"], FORMAT_SELECTOR),
    (["android_vr"], FORMAT_SELECTOR),
    (["android_vr"], FORMAT_SELECTOR_SPLIT),
    (None, FORMAT_SELECTOR_SPLIT),
]
VLC_USER_AGENT = "VLC/3.0.20 LibVLC/3.0.20"
VLC_OPTIONS = ["--no-xlib", "--no-video-title-show",
               f"--network-caching={BUFFER_SECONDS * 1000}"]

_TITLE_NOISE = re.compile(r"(?i)\b(?:ktv|karaoke)\b|伴唱")


def clean_title(title: str) -> str:
    """Strip KTV / 伴唱 / karaoke (case-insensitive) from a song name."""
    cleaned = _TITLE_NOISE.sub("", title or "")
    cleaned = re.sub(r"[\[\(【（]\s*[\]\)】）]", "", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -|·")
    return cleaned or (title or "Unknown").strip()
