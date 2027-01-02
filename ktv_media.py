"""Karaoke Player media helpers — finding VLC and talking to YouTube (yt-dlp).

Every YouTube function here does network work and must run off the
UI thread (karaoke.py wraps them in daemon threads).
"""

import os
import struct
import time
import urllib.request

import yt_dlp

import ktv_settings as cfg
from ktv_settings import clean_title


# ── VLC ───────────────────────────────────────────────────────────────

def _setup_vlc_path():
    """Locate VLC and handle 32-bit Python / 64-bit VLC mismatch."""
    python_bits = struct.calcsize("P") * 8  # 32 or 64

    candidates = []
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    if python_bits == 64:
        candidates += [os.path.join(program_files, "VideoLAN", "VLC"),
                       os.path.join(program_files_x86, "VideoLAN", "VLC")]
    else:
        candidates += [os.path.join(program_files_x86, "VideoLAN", "VLC"),
                       os.path.join(program_files, "VideoLAN", "VLC")]

    for path in candidates:
        dll = os.path.join(path, "libvlc.dll")
        if os.path.isfile(dll):
            os.environ["PYTHON_VLC_MODULE_PATH"] = path
            os.environ["PYTHON_VLC_LIB_PATH"] = dll
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(path)
            return path
    return None


vlc_path = _setup_vlc_path()
VLC_ERROR = None  # message to show if VLC could not be loaded (then vlc is None)
try:
    import vlc
except (FileNotFoundError, OSError, NotImplementedError, ImportError) as exc:
    vlc = None
    _bits = struct.calcsize("P") * 8
    VLC_ERROR = (
        f"Could not load VLC.\n\n"
        f"Your Python is {_bits}-bit but VLC may be missing or a different architecture.\n"
        f"Please install the {_bits}-bit version of VLC, or install "
        f"{'64' if _bits == 32 else '32'}-bit Python to match your VLC.\n\n"
        f"VLC download: https://www.videolan.org/vlc/\n\n"
        f"Error: {exc}"
    )


def load_vlc():
    """Return the python-vlc module, or raise RuntimeError(VLC_ERROR)."""
    if vlc is None:
        raise RuntimeError(VLC_ERROR)
    return vlc


# ── YouTube (yt-dlp) ──────────────────────────────────────────────────

class _SilentLogger:
    """Swallow yt-dlp console noise (DRM / format-unavailable during
    client attempts is an expected, handled failure)."""
    def debug(self, msg): pass
    def info(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


_QUIET = {"quiet": True, "no_warnings": True, "skip_download": True,
          "logger": _SilentLogger(), "ignoreerrors": False}


def search_youtube(query: str, count: int = 10) -> list[dict]:
    """Search YouTube for karaoke versions of a song: [{title, url, duration, channel}]."""
    with yt_dlp.YoutubeDL({**_QUIET, "extract_flat": True}) as ydl:
        info = ydl.extract_info(f"ytsearch{count}:{query} karaoke", download=False)
    results = []
    for e in (info.get("entries") or []) if info else []:
        if e:
            results.append({
                "title": clean_title(e.get("title", "Unknown")),
                "url": e.get("url") or e.get("webpage_url") or f"https://www.youtube.com/watch?v={e.get('id')}",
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
        url, headers={"Range": "bytes=0-",
                      "User-Agent": cfg.VLC_USER_AGENT})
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

    Layered on the photo format preference (H.264 bv*<=720 + ba):
    tries cfg.YT_CLIENT_ATTEMPTS in order — combined audio+video
    clients first, avoiding VISIONOS URLs that 403 in VLC — and
    validates each candidate URL before returning it.

    Combined audio+video attempts all run before split input-slave
    ones (see YT_CLIENT_ATTEMPTS). Total time is capped at
    EXTRACT_DEADLINE_S so a string of slow clients cannot hang a
    song load (or a prefetch) forever; the cap is checked between
    attempts and bounds each probe/socket timeout.
    """
    last_exc = None
    deadline = time.monotonic() + cfg.EXTRACT_DEADLINE_S
    for clients, fmt in cfg.YT_CLIENT_ATTEMPTS:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            last_exc = TimeoutError(
                f"extraction exceeded {cfg.EXTRACT_DEADLINE_S}s")
            break
        opts = {
            **_QUIET,
            # Prefer H.264 video: AV1 can fail to decode on some graphics chips when several videos are open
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
        if video_url and _url_opens(video_url, probe_timeout) and \
                (not audio_url or _url_opens(audio_url, probe_timeout)):
            return video_url, audio_url, info.get("title") or "Background music"
        last_exc = RuntimeError(f"Stream URL rejected (403?) via {clients}")
    raise RuntimeError(f"Could not extract a playable stream URL: {last_exc}")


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
        tracks.append({"label": f"L{n}",
                       "url": f"https://www.youtube.com/watch?v={e['id']}",
                       "title": title})
    return tracks
