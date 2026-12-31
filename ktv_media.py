"""Shared YouTube + VLC helpers for the KTV karaoke player.

All network functions here are blocking — call them off the UI thread
(karaoke.py wraps them in daemon threads).
"""

import os
import struct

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
    setup_vlc_path()
    try:
        import vlc
        return vlc
    except (FileNotFoundError, OSError) as exc:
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


def search_youtube(query: str, limit: int = 10) -> list[dict]:
    """Search "<query> karaoke" on YouTube; returns song dicts."""
    opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch{limit}:{query} karaoke", download=False)
    return [_entry_song(e) for e in (info.get("entries") or []) if e]


def extract_stream(url: str):
    """Fresh playable (video_url, audio_url, info); H.264 preferred.

    Re-extract every play — stream links expire, never cache them.
    """
    opts = {"quiet": True, "no_warnings": True,
            "format": cfg.FORMAT_SELECTOR, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    video_url = audio_url = None
    formats = info.get("requested_formats")
    if formats and len(formats) >= 2:
        video_url, audio_url = formats[0].get("url"), formats[1].get("url")
    elif formats:
        video_url = formats[0].get("url")
    else:
        video_url = info.get("url")
    if not video_url:
        raise RuntimeError("Could not extract stream URL")
    return video_url, audio_url, info


def video_duration(url: str):
    """Length in seconds (for random gap sections), or None."""
    opts = {"quiet": True, "no_warnings": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    return info.get("duration")


def playlist_tracks(url: str) -> list[dict]:
    """All tracks of a playlist as song dicts (background music)."""
    opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    return [_entry_song(e) for e in (info.get("entries") or []) if e]
