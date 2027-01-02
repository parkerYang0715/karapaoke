"""YouTube search, H.264 stream extraction, Range probing, and playlist helpers.

Every function here performs network I/O via yt-dlp / urllib and must be called
off the Tkinter UI thread.
"""

import logging
import os
import re
import shutil
import sys
import time
import urllib.request

import yt_dlp

import ktv_settings as cfg
from ktv_settings import clean_title

_log = logging.getLogger("karapaoke")
_last_good_attempt: tuple | None = None


class _SilentLogger:
    """Swallow yt-dlp console noise (DRM / format-unavailable during
    client attempts is an expected, handled failure)."""

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


def _tools_dirs() -> list[str]:
    """Candidate directories for bundled executables (deno/node/bun/ffmpeg)."""
    dirs = []
    if getattr(sys, "frozen", False):
        dirs.append(os.path.join(os.path.dirname(sys.executable), "tools"))
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            dirs.append(os.path.join(meipass, "tools"))
    else:
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        dirs.append(os.path.join(root, "tools"))
    return dirs


def _find_tool(name: str) -> str | None:
    """Find a tool executable in bundled tools/ first, then system PATH."""
    exe_names = (f"{name}.exe", name) if os.name == "nt" else (name,)
    for d in _tools_dirs():
        for exe in exe_names:
            candidate = os.path.join(d, exe)
            if os.path.isfile(candidate):
                return candidate
    return shutil.which(name)


def _detect_js_runtimes() -> dict:
    """Enable available JS runtimes (deno / node / bun) from bundled tools/ or PATH."""
    runtimes = {}
    for name in ("deno", "node", "bun"):
        path = _find_tool(name)
        if path:
            runtimes[name] = {"path": path}
    return runtimes


_JS_RUNTIMES = _detect_js_runtimes()

_QUIET = {
    "quiet": True,
    "no_warnings": True,
    "skip_download": True,
    "logger": _SilentLogger(),
    "ignoreerrors": False,
    **({"js_runtimes": _JS_RUNTIMES} if _JS_RUNTIMES else {}),
}


_YT_URL_RE = re.compile(
    r"^(?:https?://)?(?:www\.|m\.|music\.)?"
    r"(?:youtube\.com/(?:watch\?[^\s]*v=|shorts/|live/)|youtu\.be/)([A-Za-z0-9_-]{11})"
)


def is_youtube_url(text: str) -> bool:
    """Return True if text looks like a YouTube video URL."""
    return bool(_YT_URL_RE.match((text or "").strip()))


def normalize_youtube_url(url: str) -> str:
    """Strip radio/playlist params and return canonical watch?v=<id> URL."""
    m = _YT_URL_RE.match((url or "").strip())
    if m:
        return f"https://www.youtube.com/watch?v={m.group(1)}"
    return (url or "").strip()


def fetch_url_info(url: str) -> dict:
    """Fetch metadata for a single YouTube URL: {title, url, duration, channel}."""
    clean_url = normalize_youtube_url(url)
    with yt_dlp.YoutubeDL({**_QUIET, "extract_flat": True, "noplaylist": True}) as ydl:
        info = ydl.extract_info(clean_url, download=False)
    if not info:
        raise RuntimeError("Could not read YouTube video info")
    return {
        "title": clean_title(info.get("title", "Unknown")),
        "url": clean_url,
        "duration": info.get("duration"),
        "channel": info.get("channel") or info.get("uploader") or "",
    }


def search_youtube(query: str, count: int = 10) -> list[dict]:
    """Search YouTube for karaoke versions of a song: [{title, url, duration, channel}]."""
    with yt_dlp.YoutubeDL({**_QUIET, "extract_flat": True}) as ydl:
        info = ydl.extract_info(f"ytsearch{count}:{query} karaoke", download=False)
    results = []
    for e in (info.get("entries") or []) if info else []:
        if e:
            results.append({
                "title": clean_title(e.get("title", "Unknown")),
                "url": e.get("url")
                or e.get("webpage_url")
                or f"https://www.youtube.com/watch?v={e.get('id')}",
                "duration": e.get("duration"),
                "channel": e.get("channel") or e.get("uploader") or "",
            })
    return results


def _url_opens(url: str, timeout: float = 10) -> bool:
    """True if VLC could open this stream URL (Range probe, VLC UA).

    Some YouTube clients (e.g. VISIONOS itag 136) hand out URLs that
    return HTTP 403 to VLC — reject those and try the next client.
    A 200/206 alone is not enough: consent/error pages are HTML.
    """
    if not url or timeout <= 0:
        return False
    # Probe exactly as VLC fetches: open-ended Range. A bounded
    # bytes=0-1023 probe passes android_vr itag-18 URLs that then
    # 403 on VLC's unbounded GET (verified 2026-12-31).
    req = urllib.request.Request(
        url,
        headers={
            "Range": "bytes=0-",
            "User-Agent": cfg.VLC_USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status not in (200, 206):
                return False
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "text/html" in ctype or "application/xhtml" in ctype:
                return False
            head = resp.read(65536)
            if not head:
                return False
            sniff = head[:512].lstrip().lower()
            return not (sniff.startswith(b"<!doctype")
                        or sniff.startswith(b"<html"))
    except Exception:
        return False


def extract_stream(url: str) -> tuple[str, str | None, str]:
    """Return (video_url, audio_url, title) to play a YouTube video; audio_url is None for a combined stream.

    Tries the most recently successful (player_client, format) first
    within its combined/split class, then falls through
    cfg.YT_CLIENT_ATTEMPTS — combined audio+video attempts all run
    before split input-slave ones — validating each candidate URL
    with a Range probe before returning it. Total time is capped at
    EXTRACT_DEADLINE_S so slow clients cannot hang a load/prefetch.
    """
    global _last_good_attempt
    attempts = list(cfg.YT_CLIENT_ATTEMPTS)
    if _last_good_attempt is not None and _last_good_attempt in attempts:
        attempts.remove(_last_good_attempt)
        attempts.insert(0, _last_good_attempt)

    t0 = time.monotonic()
    deadline = t0 + cfg.EXTRACT_DEADLINE_S
    last_exc = None
    for idx, (clients, fmt) in enumerate(attempts, 1):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            last_exc = TimeoutError(
                f"extraction exceeded {cfg.EXTRACT_DEADLINE_S}s")
            break
        opts = {
            **_QUIET,
            # Prefer H.264 video: AV1 can fail to decode on some graphics chips
            "format": fmt,
            "http_headers": {"User-Agent": cfg.VLC_USER_AGENT},
            "socket_timeout": max(1, min(10, remaining)),
        }
        if clients:
            opts["extractor_args"] = {"youtube": {"player_client": clients}}
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as exc:  # client blocked / format missing
            last_exc = exc
            continue

        formats = info.get("requested_formats")
        audio_url = None
        if formats and len(formats) >= 2:
            video_url = formats[0].get("url")
            audio_url = formats[1].get("url")
        elif formats and len(formats) == 1:
            video_url = formats[0].get("url")
        else:
            video_url = info.get("url")

        probe_timeout = max(0.0, min(10.0, deadline - time.monotonic()))
        if video_url and _url_opens(video_url, probe_timeout) and (
                not audio_url or _url_opens(audio_url, probe_timeout)):
            _last_good_attempt = (clients, fmt)
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            _log.info(
                "extract_stream OK in %dms (attempt #%d, client=%s, split=%s)",
                elapsed_ms,
                idx,
                clients,
                bool(audio_url),
            )
            return video_url, audio_url, info.get("title") or "Background music"
        last_exc = RuntimeError(f"Stream URL rejected (403?) via {clients}")
    raise RuntimeError(f"Could not extract a playable stream URL: {last_exc}")


def download_song(url: str, dest_dir: str, file_stem: str) -> str:
    """Download a YouTube video (<=720p H.264 + AAC) into dest_dir and return its path."""
    t0 = time.monotonic()
    ffmpeg_path = _find_tool("ffmpeg")
    has_ffmpeg = bool(ffmpeg_path)
    base_opts = {
        **_QUIET,
        "skip_download": False,
        "noplaylist": True,
        "outtmpl": os.path.join(dest_dir, f"{file_stem}.%(ext)s"),
        "http_headers": {"User-Agent": cfg.VLC_USER_AGENT},
    }
    if has_ffmpeg:
        base_opts["ffmpeg_location"] = os.path.dirname(ffmpeg_path)
        base_opts["format"] = (
            "bv*[height<=720][vcodec^=avc1]+ba[ext=m4a]/"
            "bv*[height<=720]+ba/b[ext=mp4][height<=720]/b[height<=720]"
        )
        base_opts["merge_output_format"] = "mp4"
    else:
        base_opts["format"] = (
            "best[ext=mp4][height<=720][acodec!=none]/"
            "best[height<=720][acodec!=none]/best"
        )

    last_exc = None
    for clients in (None, ["web"], ["android_vr"]):
        opts = dict(base_opts)
        if clients:
            opts["extractor_args"] = {"youtube": {"player_client": clients}}
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
                path = ydl.prepare_filename(info)
            if has_ffmpeg:
                mp4_path = os.path.splitext(path)[0] + ".mp4"
                if os.path.isfile(mp4_path):
                    path = mp4_path
            if os.path.isfile(path):
                elapsed_ms = int((time.monotonic() - t0) * 1000)
                size_mb = os.path.getsize(path) / (1024 * 1024)
                _log.info(
                    "download_song OK in %dms (%.1f MB, client=%s) -> %s",
                    elapsed_ms,
                    size_mb,
                    clients,
                    os.path.basename(path),
                )
                return path
            last_exc = RuntimeError(f"Downloaded file not found: {path}")
        except Exception as exc:
            last_exc = exc
            continue
    raise RuntimeError(f"download_song failed: {last_exc}")


def video_duration(url: str) -> float:
    """Length of a YouTube video in seconds (0 if unknown)."""
    with yt_dlp.YoutubeDL({**_QUIET, "extract_flat": True}) as ydl:
        info = ydl.extract_info(url, download=False)
    return float(info.get("duration") or 0)


def playlist_tracks(url: str, limit: int | None = None) -> list[dict]:
    """Songs of a YouTube playlist, labelled L1, L2, ...: [{label, url, title}] (private/deleted ones skipped)."""
    with yt_dlp.YoutubeDL({**_QUIET, "extract_flat": "in_playlist"}) as ydl:
        info = ydl.extract_info(url, download=False)
    tracks = []
    for n, e in enumerate(list(info.get("entries") or [])[:limit], 1):
        title = (e or {}).get("title") or ""
        if not e or not e.get("id") or title in ("[Private video]", "[Deleted video]"):
            continue
        tracks.append({
            "label": f"L{n}",
            "url": f"https://www.youtube.com/watch?v={e['id']}",
            "title": title,
        })
    return tracks
