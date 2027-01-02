"""Media layer: VLC runtime discovery and YouTube (yt-dlp) helpers."""

from ktv.media.vlc_loader import VLC_ERROR, load_vlc, vlc_path
from ktv.media.youtube import (
    download_song,
    extract_stream,
    fetch_url_info,
    is_youtube_url,
    playlist_tracks,
    search_youtube,
    video_duration,
)

__all__ = [
    "VLC_ERROR",
    "vlc_path",
    "load_vlc",
    "download_song",
    "is_youtube_url",
    "fetch_url_info",
    "search_youtube",
    "extract_stream",
    "video_duration",
    "playlist_tracks",
]
