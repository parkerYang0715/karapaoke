"""Karaoke Player — entry point.

Application modules live under ktv/ (ui, playback, storage);
settings live in ktv_settings.py; YouTube + VLC helpers live in ktv_media.py.
"""

from ktv.app import KaraokeApp, main

__all__ = ["KaraokeApp", "main"]

if __name__ == "__main__":
    main()
