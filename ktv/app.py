"""Main KaraokeApp composition and application bootstrap (single VLC engine)."""

import sys
import tkinter as tk
from tkinter import messagebox

import ktv_settings as cfg
from ktv.media import load_vlc
from ktv.playback import BgmMixin, GapMixin, SongMixin, StreamMixin
from ktv.storage import PersistenceMixin
from ktv.ui import ActionsMixin, ControlsMixin, LayoutMixin


def _require_vlc():
    try:
        return load_vlc()
    except RuntimeError as exc:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("VLC Not Found", str(exc))
        sys.exit(1)


class KaraokeApp(
    PersistenceMixin,
    LayoutMixin,
    ControlsMixin,
    ActionsMixin,
    StreamMixin,
    BgmMixin,
    GapMixin,
    SongMixin,
):
    """Desktop YouTube Karaoke Player with a single VLC instance/player and queue prefetch."""

    def __init__(self, root: tk.Tk):
        self.vlc = _require_vlc()
        self.root = root
        self.root.title("Karaoke Player")
        self.root.geometry("1200x700")
        self.root.minsize(900, 500)

        # Playback & UI state
        self.queue: list[dict] = []
        self.search_results: list[dict] = []
        self.is_playing = False
        self.current_song: dict | None = None
        self.mode = "bg"  # bg | song | gap
        self._song_ordered = False
        self.gap_preload: dict | None = None
        self.gap_timer = None
        self.transition_active = False
        self.gap_playing = False
        self.bgm_active = False
        self._bgm_wanted = True
        self._bgm_list: list[dict] = []
        self._bgm_bag: list[dict] = []
        self._bgm_track: dict | None = None
        self._bgm_upcoming: dict | None = None
        self._bgm_loaded = False
        self._bgm_saved = None  # (url, pos_s) for exact-spot resume
        self._bgm_token = 0
        self._bgm_failures = 0
        self._bgm_title = ""
        self._bgm_overlay_text = None
        self._stream_cache: dict = {}
        self._prefetching: set[str] = set()
        self._play_token = 0
        self._media_active = False
        self._song_health_timer = None
        self._song_reloading = False
        self.fullscreen = False

        # Persistent data
        self.history: list[dict] = []
        self.favorites: list[dict] = []
        self._load_data()

        # Single VLC instance + single MediaPlayer
        self.vlc_instance = self.vlc.Instance(*cfg.VLC_ARGS)
        self.player = self.vlc_instance.media_player_new()

        em = self.player.event_manager()
        em.event_attach(
            self.vlc.EventType.MediaPlayerEndReached,
            lambda e: self._ui(self._on_player_end),
        )
        em.event_attach(
            self.vlc.EventType.MediaPlayerEncounteredError,
            lambda e: self._ui(self._on_player_error),
        )

        self._build_ui()
        self._bind_keys()
        # Realize/map the video frame, then bind the player to it BEFORE
        # any play() — otherwise VLC opens a separate top-level window.
        self.root.update_idletasks()
        self.root.update()
        self._bind_surfaces()
        self._set_caption(cfg.START_MESSAGE)
        self.root.after(500, self._load_bgm_list)

    def _on_player_end(self):
        if not self._media_active:
            return
        if self.mode == "song" and self.is_playing:
            self._on_song_end()
        elif self.mode == "gap" and self.gap_playing:
            self._gap_watch_end()
        elif self.mode == "bg" and self.bgm_active and self._bgm_loaded:
            self._on_bgm_end()

    def _on_player_error(self):
        if not self._media_active:
            return
        if self.mode == "song" and self.is_playing and self.current_song:
            self._on_song_error()
        elif self.mode == "gap" and self.gap_playing:
            self._gap_audio_failed()
        elif self.bgm_active and self._bgm_loaded:
            self._on_bgm_error_event()


def main():
    root = tk.Tk()
    KaraokeApp(root)
    root.mainloop()
