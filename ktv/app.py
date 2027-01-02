"""Main KaraokeApp composition and application bootstrap (single VLC engine)."""

import atexit
import logging
import os
import queue
import shutil
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import messagebox

import ktv_settings as cfg
from ktv.lyrics import LyricsMixin
from ktv.media import load_vlc
from ktv.playback import BgmMixin, GapMixin, SongMixin, StreamMixin
from ktv.remote import RemoteServerMixin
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
    LyricsMixin,
    RemoteServerMixin,
):
    """Desktop YouTube Karaoke Player with a single VLC instance/player and queue prefetch."""

    def __init__(self, root: tk.Tk):
        self.vlc = _require_vlc()
        self.root = root
        self.root.title("Karaoke Player")
        self.root.geometry("1200x700")
        self.root.minsize(720, 460)

        # Playback & UI state
        self.queue: list[dict] = []
        self.search_results: list[dict] = []
        # is_playing only once VLC confirms Playing; until then the
        # song is "loading" (extracting, then Opening/Buffering)
        # under a startup deadline (see SongMixin._begin_song_attempt).
        self.is_playing = False
        self.song_state = "idle"  # idle | loading | playing
        self._song_attempt = 0  # stale extraction/VLC callbacks check this
        self._song_vlc_started = False  # current attempt reached VLC
        self._song_start_timer = None
        self.current_song: dict | None = None
        self.mode = "bg"  # bg | song | gap
        self._song_ordered = False
        self.gap_preload: dict | None = None
        self.gap_timer = None
        # Each gap/transition phase is an attempt; leaving it cancels
        # all its timers and invalidates already-queued callbacks.
        self._gap_attempt = 0
        self._gap_timers: list = []
        self._gap_wait_deadline = 0.0
        self._gap_wait_url = None
        self._gap_prepare_failures = 0
        self._gap_preparing = False
        self._gap_durations: dict = {}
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
        self._stream_lock = threading.Lock()
        self._stream_inflight: dict = {}  # url -> extraction in progress
        self._stream_gen: dict = {}  # url -> invalidation generation
        self._stream_failed: dict = {}  # url -> last failure time
        self._file_cache: dict[str, str] = {}
        self._downloading: set[str] = set()
        self._pending_delete: list[str] = []
        self._cache_dir = tempfile.mkdtemp(prefix="karapaoke_cache_")
        atexit.register(self._cleanup_cache_dir)
        self._play_token = 0
        self._media_active = False
        self._song_health_timer = None
        self._song_reloading = False
        self.pitch_shift = 0  # semitones (-6..+6) for current song
        self._current_song_media = None  # (stream_url, audio_url) for pitch reload
        self.lyrics_enabled = True
        self.lyrics_offset_s = 0.0
        self._lyrics_lines: list = []
        self._lyrics_times: list = []
        self._lyrics_timer = None
        self._lyrics_song_url = None
        self.fullscreen = False

        # Logger (writes karaoke.log beside karaoke_data.json)
        self._init_logger()

        # Serialized VLC command worker thread:
        # Calling libvlc stop()/set_media() on the Tkinter main thread
        # deadlocks on Windows because VLC's vout teardown sends synchronous
        # Win32 SendMessage calls to the parent HWND. Offloading stop/load
        # to a dedicated worker keeps root.mainloop() pumping messages.
        self._vlc_queue: queue.Queue = queue.Queue()
        self._vlc_thread = threading.Thread(
            target=self._vlc_worker_loop, name="vlc-worker", daemon=True
        )
        self._vlc_thread.start()

        # Persistent data
        self.history: list[dict] = []
        self.favorites: list[dict] = []
        self._load_data()

        # Single VLC instance + single MediaPlayer
        self.vlc_instance = self.vlc.Instance(*cfg.VLC_ARGS)
        self.player = self.vlc_instance.media_player_new()

        em = self.player.event_manager()
        # Capture play token / attempts when VLC raises the event, so
        # an end/error from a skipped clip/song cannot act on the
        # next phase by the time the UI thread dispatches it.
        em.event_attach(
            self.vlc.EventType.MediaPlayerEndReached,
            lambda e: self._ui(self._on_player_end, self._play_token,
                               self.current_song, self._song_attempt,
                               self._song_vlc_started, self._gap_attempt),
        )
        em.event_attach(
            self.vlc.EventType.MediaPlayerEncounteredError,
            lambda e: self._ui(self._on_player_error, self._play_token,
                               self.current_song, self._song_attempt,
                               self._song_vlc_started, self._gap_attempt),
        )

        self._build_ui()
        self._bind_keys()
        # Realize/map the video frame, then bind the player to it BEFORE
        # any play() — otherwise VLC opens a separate top-level window.
        self.root.update_idletasks()
        self.root.update()
        self._bind_surfaces()
        self._set_caption(cfg.START_MESSAGE)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._start_remote_server()
        self.root.after(50, self._startup_bgm)

    def _on_close(self):
        self._media_active = False
        self._play_token += 1
        self._stop_remote_server()
        try:
            self.player.stop()
        except Exception:
            pass
        self._cleanup_cache_dir()
        self.root.destroy()

    def _cleanup_cache_dir(self):
        cache_dir = getattr(self, "_cache_dir", None)
        if cache_dir and os.path.isdir(cache_dir):
            shutil.rmtree(cache_dir, ignore_errors=True)

    def _init_logger(self):
        log_path = os.path.join(
            os.path.dirname(self._data_path()), "karaoke.log"
        )
        self.log = logging.getLogger("karapaoke")
        self.log.setLevel(logging.INFO)
        if not self.log.handlers:
            try:
                handler = logging.FileHandler(log_path, encoding="utf-8")
                handler.setFormatter(
                    logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
                )
                self.log.addHandler(handler)
            except OSError:
                self.log.addHandler(logging.NullHandler())
        self.log.info("=== KaraokeApp started (single VLC + worker thread) ===")

    def _vlc_worker_loop(self):
        while True:
            fn = self._vlc_queue.get()
            try:
                fn()
            except Exception as exc:
                self.log.exception("VLC worker error: %s", exc)

    def _post_vlc(self, fn):
        self._vlc_queue.put(fn)

    def _on_player_end(self, token, song, song_attempt, vlc_started,
                       gap_attempt):
        if not self._media_active or token != self._play_token:
            return
        self.log.info("VLC EndReached (mode=%s, is_playing=%s, gap=%s)",
                      self.mode, self.is_playing, self.gap_playing)
        if self.mode == "song" and vlc_started and song is not None:
            self._on_song_end(song, song_attempt)
        elif self.mode == "gap" and self.gap_playing:
            self._gap_watch_end(gap_attempt)
        elif self.bgm_active and self._bgm_loaded:
            # BGM also fills song extraction and gap fallback/wait on
            # the single player; its end advances BGM, not the phase.
            self._on_bgm_end()

    def _on_player_error(self, token, song, song_attempt, vlc_started,
                         gap_attempt):
        if not self._media_active or token != self._play_token:
            return
        self.log.warning("VLC EncounteredError (mode=%s, is_playing=%s, gap=%s)",
                         self.mode, self.is_playing, self.gap_playing)
        if self.mode == "song" and vlc_started and song is not None:
            self._on_song_error(song, song_attempt)
        elif self.mode == "gap" and self.gap_playing:
            self._gap_audio_failed(gap_attempt)
        elif self.bgm_active and self._bgm_loaded:
            self._on_bgm_error_event()


def main():
    root = tk.Tk()
    KaraokeApp(root)
    root.mainloop()
