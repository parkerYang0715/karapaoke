"""Shared YouTube + VLC helpers for the KTV karaoke player.

All network functions here are blocking — call them off the UI thread
(karaoke.py wraps them in daemon threads).
"""

import os
import struct
import urllib.request

import yt_dlp

import ktv_settings as cfg


def setup_vlc_path():
    """Locate VLC on Windows; handle 32-bit Python / 64-bit VLC mismatch."""
    python_bits = struct.calcsize("P") * 8  # 32 or 64
    candidates = []
    if python_bits == 64:
        candidates.append(os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "VideoLAN", "VLC"))
        candidates.append(os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "VideoLAN", "VLC"))
    else:
        candidates.append(os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "VideoLAN", "VLC"))
        candidates.append(os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "VideoLAN", "VLC"))
    for path in candidates:
        dll = os.path.join(path, "libvlc.dll")
        if os.path.isfile(dll):
            os.environ["PYTHON_VLC_MODULE_PATH"] = path
            os.environ["PYTHON_VLC_LIB_PATH"] = dll
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(path)
            return path
    return None


def load_vlc():
    """Import python-vlc, or raise RuntimeError explaining the fix."""
    global vlc, VLC_ERROR
    setup_vlc_path()
    try:
        import vlc as _vlc
        vlc, VLC_ERROR = _vlc, None
        return vlc
    except (FileNotFoundError, OSError) as exc:
        VLC_ERROR = str(exc)
        python_bits = struct.calcsize("P") * 8
        raise RuntimeError(
            f"Could not load VLC.\n\n"
            f"Your Python is {python_bits}-bit but VLC may be a different architecture.\n"
            f"Please install the {python_bits}-bit version of VLC, or install "
            f"{'64' if python_bits == 32 else '32'}-bit Python to match your VLC.\n\n"
            f"VLC download: https://www.videolan.org/vlc/\n\nError: {exc}"
        ) from exc


def _entry_song(e):
    return {
        "title": cfg.clean_title(e.get("title", "Unknown")),
        "url": e.get("url") or e.get("webpage_url") or f"https://www.youtube.com/watch?v={e.get('id', '')}",
        "duration": e.get("duration"),
        "channel": e.get("channel") or e.get("uploader") or "",
    }


def search_youtube(query: str, count: int = 10) -> list[dict]:
    """Search "<query> karaoke" on YouTube; returns song dicts."""
    opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch{count}:{query} karaoke", download=False)
    return [_entry_song(e) for e in (info.get("entries") or []) if e]


def _url_opens(url: str) -> bool:
    """True if VLC could open this stream URL (Range probe, VLC UA).

    Some YouTube clients (e.g. VISIONOS itag 136) hand out URLs that
    return HTTP 403 to VLC — reject those and try the next client.
    """
    if not url:
        return False
    req = urllib.request.Request(
        url, headers={"Range": "bytes=0-1023",
                      "User-Agent": cfg.VLC_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status in (200, 206)
    except Exception:
        return False


def extract_stream(url: str):
    """Fresh playable (video_url, audio_url, info); H.264 preferred.

    Re-extract every play — stream links expire, never cache them.
    Tries cfg.YT_CLIENT_ATTEMPTS in order (combined audio+video
    first, avoiding VISIONOS URLs that 403 in VLC) and validates
    each candidate URL before returning it.
    """
    last_exc = None
    for clients, fmt in cfg.YT_CLIENT_ATTEMPTS:
        opts = {"quiet": True, "no_warnings": True,
                "format": fmt, "skip_download": True,
                "http_headers": {"User-Agent": cfg.VLC_USER_AGENT}}
        if clients:
            opts["extractor_args"] = {"youtube": {"player_client": clients}}
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as exc:  # client blocked / format missing
            last_exc = exc
            continue
        video_url = audio_url = None
        formats = info.get("requested_formats")
        if formats and len(formats) >= 2:
            video_url, audio_url = formats[0].get("url"), formats[1].get("url")
        elif formats:
            video_url = formats[0].get("url")
        else:
            video_url = info.get("url")
        if video_url and _url_opens(video_url) and \
                (not audio_url or _url_opens(audio_url)):
            return video_url, audio_url, info
        last_exc = RuntimeError(f"Stream URL rejected (403?) via {clients}")
    raise RuntimeError(f"Could not extract a playable stream URL: {last_exc}")


def video_duration(url: str):
    """Length in seconds (for random gap sections), or None."""
    opts = {"quiet": True, "no_warnings": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    return info.get("duration")


def playlist_tracks(url: str, limit=None) -> list[dict]:
    """Playlist tracks [{label:"L1",url,title,...}], skipping
    private/deleted videos. limit=None uses the whole playlist."""
    opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    tracks = []
    for e in info.get("entries") or []:
        if not e or e.get("title") in ("[Private video]", "[Deleted video]"):
            continue
        song = _entry_song(e)
        song["label"] = f"L{len(tracks) + 1}"
        tracks.append(song)
        if limit and len(tracks) >= limit:
            break
    return tracks


# Importing this module does NOT auto-load VLC (karaoke.py calls
# load_vlc() so it can show the error popup); vlc/VLC_ERROR are filled
# by load_vlc() for callers that prefer the photo API.
vlc = None
VLC_ERROR = None
