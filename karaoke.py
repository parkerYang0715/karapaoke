"""Karaoke Player — Tkinter app.

Settings live in ktv_settings.py (edit there to change BGM/gap/timings);
YouTube + VLC helpers live in ktv_media.py.
"""

import json
import os
import random
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import ttk, messagebox

import ktv_media
import ktv_settings as cfg
from ktv_settings import clean_title

try:
    vlc = ktv_media.load_vlc()
except RuntimeError as exc:
    _root = tk.Tk()
    _root.withdraw()
    messagebox.showerror("VLC Not Found", str(exc))
    sys.exit(1)


class KaraokeApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Karaoke Player")
        self.root.geometry("1200x700")
        self.root.minsize(900, 500)

        # State
        self.queue: list[dict] = []
        self.search_results: list[dict] = []
        # is_playing only once VLC confirms Playing; until then the
        # song is "loading" (extracting, then Opening/Buffering)
        # under a startup deadline (see _begin_song_attempt).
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
        # all its timers and invalidates already-queued callbacks, so
        # a skipped clip cannot advance a later gap.
        self._gap_attempt = 0
        self._gap_timers: list = []
        self._gap_wait_deadline = 0.0
        self._gap_wait_url = None
        # Transition/BGM state: only one player audible at a time.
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
        self._gap_health_timer = None
        self.fullscreen = False

        # Persistent data
        self.history: list[dict] = []
        self.favorites: list[dict] = []
        self._load_data()

        # VLC: each player gets its OWN instance/audio output, so
        # muting/volume asserts on one (gap preload, BGM) can never
        # silence another (song losing audio midway). Extra windows
        # are avoided by binding each player to its surface hwnd
        # before play() (see _load_media/_bind_surfaces).
        self.song_instance = vlc.Instance(*cfg.VLC_ARGS)
        self.player = self.song_instance.media_player_new()
        self.bgm_instance = vlc.Instance(*cfg.VLC_ARGS)
        self.bgm_player = self.bgm_instance.media_player_new()
        self.bg_player = self.bgm_player  # alias
        self.vlc_instance = self.song_instance  # back-compat alias
        self.gap_instance = vlc.Instance(*cfg.VLC_ARGS)  # muted after play
        self.gap_player = self.gap_instance.media_player_new()
        self._song_health_timer = None
        self._song_reloading = False

        self.player.event_manager().event_attach(
            vlc.EventType.MediaPlayerEndReached, self._on_song_end)
        self.player.event_manager().event_attach(
            vlc.EventType.MediaPlayerEncounteredError, self._on_song_error)
        self.bgm_player.event_manager().event_attach(
            vlc.EventType.MediaPlayerEndReached,
            lambda e: self._ui(self._on_bgm_end))
        self.bgm_player.event_manager().event_attach(
            vlc.EventType.MediaPlayerEncounteredError,
            lambda e: self._ui(self._on_bgm_error_event))
        self.gap_player.event_manager().event_attach(
            vlc.EventType.MediaPlayerEncounteredError, self._on_gap_error)

        self._build_ui()
        self._bind_keys()
        # Realize/map the video frame, then bind every player to it BEFORE
        # any play() — otherwise VLC opens a separate top-level window.
        self.root.update_idletasks()
        self.root.update()
        self._bind_surfaces()
        self._set_caption(cfg.START_MESSAGE)
        self.root.after(500, self._load_bgm_list)
        # NOTE: no gap-clip preload at startup — only BGM may be audible
        # until a song is ordered. Gap clips prepare while a song plays.

    # ── Data persistence ────────────────────────────────────────────────

    def _data_path(self) -> str:
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "karaoke_data.json")

    def _load_data(self):
        path = self._data_path()
        if not os.path.isfile(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.history = data.get("history", [])
            self.favorites = data.get("favorites", [])
            for entry in self.history + self.favorites:
                entry["title"] = clean_title(entry.get("title", "Unknown"))
        except (json.JSONDecodeError, OSError):
            self.history = []
            self.favorites = []

    def _save_data(self):
        path = self._data_path()
        for entry in self.history + self.favorites:
            entry["title"] = clean_title(entry.get("title", "Unknown"))
        data = {"history": self.history, "favorites": self.favorites}
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def _add_to_history(self, song: dict):
        entry = {
            "title": clean_title(song.get("title", "Unknown")),
            "url": song.get("url", ""),
            "duration": song.get("duration"),
            "channel": song.get("channel", ""),
            "played_at": datetime.now().isoformat(timespec="seconds"),
        }
        self.history.insert(0, entry)
        self.history = self.history[:cfg.HISTORY_MAX]
        self._save_data()
        self._refresh_history_view()

    def _add_to_favorites(self, song: dict):
        if self._is_favorite(song.get("url", "")):
            return
        entry = {
            "title": clean_title(song.get("title", "Unknown")),
            "url": song.get("url", ""),
            "duration": song.get("duration"),
            "channel": song.get("channel", ""),
        }
        self.favorites.append(entry)
        self._save_data()
        self._refresh_favorites_view()

    def _remove_from_favorites_by_url(self, url: str):
        self.favorites = [f for f in self.favorites if f.get("url") != url]
        self._save_data()
        self._refresh_favorites_view()

    def _is_favorite(self, url: str) -> bool:
        return any(f.get("url") == url for f in self.favorites)

    # ── UI ──────────────────────────────────────────────────────────────

    def _build_ui(self):
        paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(paned, width=320)
        right = ttk.Frame(paned)
        paned.add(left, weight=0)
        paned.add(right, weight=1)

        self._build_left_panel(left)
        self._build_right_panel(right)

    def _build_left_panel(self, parent: ttk.Frame):
        # ── Tabbed notebook for Search / History / Favorites ──
        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=(5, 2))

        self._build_search_tab()
        self._build_history_tab()
        self._build_favorites_tab()

        # ── Queue section (always visible below tabs) ──
        queue_frame = ttk.LabelFrame(parent, text="Queue", padding=5)
        queue_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=(2, 5))

        self.queue_tree = ttk.Treeview(
            queue_frame, columns=("pos",), show="tree headings", selectmode="browse"
        )
        self.queue_tree.heading("#0", text="Title", anchor=tk.W)
        self.queue_tree.heading("pos", text="#")
        self.queue_tree.column("#0", width=250, stretch=True)
        self.queue_tree.column("pos", width=30, stretch=False)
        self.queue_tree.pack(fill=tk.BOTH, expand=True)

        queue_btns = ttk.Frame(queue_frame)
        queue_btns.pack(fill=tk.X, pady=(4, 0))

        ttk.Button(queue_btns, text="Remove", command=self._remove_from_queue).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        ttk.Button(queue_btns, text="▲ Up", command=self._move_up).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        ttk.Button(queue_btns, text="▼ Down", command=self._move_down).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))

    def _build_search_tab(self):
        tab = ttk.Frame(self.notebook, padding=5)
        self.notebook.add(tab, text="Search")

        # Search box
        entry_row = ttk.Frame(tab)
        entry_row.pack(fill=tk.X, pady=(0, 4))

        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(entry_row, textvariable=self.search_var)
        self.search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))

        self.search_btn = ttk.Button(entry_row, text="Search", command=self._on_search)
        self.search_btn.pack(side=tk.RIGHT)

        # Results list
        self.results_tree = ttk.Treeview(
            tab, columns=("duration",), show="tree headings", selectmode="browse"
        )
        self.results_tree.heading("#0", text="Title", anchor=tk.W)
        self.results_tree.heading("duration", text="Duration")
        self.results_tree.column("#0", width=220, stretch=True)
        self.results_tree.column("duration", width=60, stretch=False)
        self.results_tree.pack(fill=tk.BOTH, expand=True)
        self.results_tree.bind("<Double-1>", lambda e: self._add_selected_to_queue())

        btn_row = ttk.Frame(tab)
        btn_row.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(btn_row, text="Add to Queue", command=self._add_selected_to_queue).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        ttk.Button(btn_row, text="★ Favorite", command=self._favorite_from_search).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))

    def _build_history_tab(self):
        tab = ttk.Frame(self.notebook, padding=5)
        self.notebook.add(tab, text="History")

        self.history_tree = ttk.Treeview(
            tab, columns=("played_at",), show="tree headings", selectmode="browse"
        )
        self.history_tree.heading("#0", text="Title", anchor=tk.W)
        self.history_tree.heading("played_at", text="Played")
        self.history_tree.column("#0", width=200, stretch=True)
        self.history_tree.column("played_at", width=80, stretch=False)
        self.history_tree.pack(fill=tk.BOTH, expand=True)
        self.history_tree.bind("<Double-1>", lambda e: self._add_from_history())

        btn_row = ttk.Frame(tab)
        btn_row.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(btn_row, text="Add to Queue", command=self._add_from_history).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        ttk.Button(btn_row, text="★ Favorite", command=self._favorite_from_history).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))

        self._refresh_history_view()

    def _build_favorites_tab(self):
        tab = ttk.Frame(self.notebook, padding=5)
        self.notebook.add(tab, text="★ Favorites")

        self.favorites_tree = ttk.Treeview(
            tab, columns=("duration",), show="tree headings", selectmode="browse"
        )
        self.favorites_tree.heading("#0", text="Title", anchor=tk.W)
        self.favorites_tree.heading("duration", text="Duration")
        self.favorites_tree.column("#0", width=220, stretch=True)
        self.favorites_tree.column("duration", width=60, stretch=False)
        self.favorites_tree.pack(fill=tk.BOTH, expand=True)
        self.favorites_tree.bind("<Double-1>", lambda e: self._add_from_favorites())

        btn_row = ttk.Frame(tab)
        btn_row.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(btn_row, text="Add to Queue", command=self._add_from_favorites).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        ttk.Button(btn_row, text="Remove", command=self._remove_favorite_selected).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))

        self._refresh_favorites_view()

    def _build_right_panel(self, parent: ttk.Frame):
        # Video area: three stacked surfaces, one per VLC player
        # (song / background / gap). Sharing one hwnd among players made
        # VLC open its own top-level window; each player gets its own
        # surface and we tkraise() the active one.
        self.video_frame = tk.Frame(parent, bg="black", relief=tk.SUNKEN, borderwidth=2)
        self.video_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.song_surface = tk.Frame(self.video_frame, bg="black")
        self.bgm_surface = tk.Frame(self.video_frame, bg="black")
        self.gap_surface = tk.Frame(self.video_frame, bg="black")
        for surf in (self.song_surface, self.bgm_surface, self.gap_surface):
            surf.place(x=0, y=0, relwidth=1, relheight=1)
        self.bgm_surface.tkraise()

        self.idle_label = tk.Label(
            self.video_frame,
            text="",  # caption_label shows 請點歌/沒歌啦 — no duplicate
            font=("Segoe UI", 16),
            bg="black",
            fg="white",
        )
        self.idle_label.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
        self.caption_label = tk.Label(
            self.video_frame, text="", font=("Segoe UI", 20, "bold"),
            bg="black", fg="yellow")
        # Upper-left: top-left corner ~1/5 in from left/top edges.
        # NW anchor keeps long 下一首 titles from clipping off the left;
        # relative placement follows resize/fullscreen automatically.
        self.caption_label.place(relx=0.2, rely=0.2, anchor=tk.NW)

        # Controls bar
        controls = ttk.Frame(parent)
        controls.pack(fill=tk.X, padx=5, pady=(0, 5))

        self.now_playing_var = tk.StringVar(value="Nothing playing")
        ttk.Label(controls, textvariable=self.now_playing_var, font=("Segoe UI", 11, "bold")).pack(
            side=tk.LEFT, padx=(0, 10)
        )

        self.pause_btn = ttk.Button(controls, text="⏸ Pause", command=self._toggle_pause, state=tk.DISABLED)
        self.pause_btn.pack(side=tk.LEFT, padx=2)

        self.skip_btn = ttk.Button(controls, text="⏭ Skip", command=self._skip, state=tk.DISABLED)
        self.skip_btn.pack(side=tk.LEFT, padx=2)

        self.fav_btn = ttk.Button(controls, text="★ Fav", command=self._favorite_current, state=tk.DISABLED)
        self.fav_btn.pack(side=tk.LEFT, padx=2)

        ttk.Label(controls, text="Vol:").pack(side=tk.LEFT, padx=(10, 2))
        self.volume_var = tk.IntVar(value=80)
        vol_slider = ttk.Scale(controls, from_=0, to=100, variable=self.volume_var, command=self._on_volume_change)
        vol_slider.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.player.audio_set_volume(80)

        # Status bar
        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W).pack(
            fill=tk.X, side=tk.BOTTOM
        )

    # ── Refresh views ───────────────────────────────────────────────────

    def _refresh_history_view(self):
        if not hasattr(self, "history_tree"):
            return
        self.history_tree.delete(*self.history_tree.get_children())
        for entry in self.history:
            played = entry.get("played_at", "")
            # Show just date or time portion for brevity
            if "T" in played:
                played = played.split("T")[0]
            self.history_tree.insert("", tk.END, text=entry.get("title", ""), values=(played,))

    def _refresh_favorites_view(self):
        if not hasattr(self, "favorites_tree"):
            return
        self.favorites_tree.delete(*self.favorites_tree.get_children())
        for entry in self.favorites:
            dur = self._format_duration(entry.get("duration"))
            self.favorites_tree.insert("", tk.END, text=entry.get("title", ""), values=(dur,))

    # ── Key bindings ────────────────────────────────────────────────────

    def _bind_keys(self):
        self.search_entry.bind("<Return>", lambda e: self._on_search())

        def guarded(fn):
            def handler(event):
                # Space/N/F are ignored while typing in the search box.
                if self.root.focus_get() is self.search_entry:
                    return
                fn()
            return handler

        self.root.bind("<space>", guarded(self._toggle_pause))
        self.root.bind("n", guarded(self._skip))
        self.root.bind("N", guarded(self._skip))
        self.root.bind("f", guarded(self._favorite_current))
        self.root.bind("F", guarded(self._favorite_current))
        self.root.bind("<F11>", lambda e: self._toggle_fullscreen())
        self.root.bind("<Escape>", lambda e: self._exit_fullscreen())

    def _toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)
        self._rebind_hwnd()

    def _exit_fullscreen(self):
        self.fullscreen = False
        self.root.attributes("-fullscreen", False)
        self._rebind_hwnd()

    def _surface_for(self, player):
        return {id(self.player): self.song_surface,
                id(self.bgm_player): self.bgm_surface,
                id(self.gap_player): self.gap_surface}[id(player)]

    def _bind_surfaces(self):
        self.root.update_idletasks()
        for player in (self.player, self.bgm_player, self.gap_player):
            player.set_hwnd(self._surface_for(player).winfo_id())

    def _raise_surface(self, player):
        self._surface_for(player).tkraise()
        if hasattr(self, "caption_label"):
            self.caption_label.lift()

    def _rebind_hwnd(self):
        self.root.after(100, self._bind_surfaces)

    def _set_caption(self, text: str):
        if hasattr(self, "caption_label"):
            self.caption_label.config(text=text)
            if text:
                self.caption_label.lift()

    # ── Search ──────────────────────────────────────────────────────────

    def _on_search(self):
        query = self.search_var.get().strip()
        if not query:
            return

        self.search_btn.config(state=tk.DISABLED)
        self.status_var.set(f"Searching for '{query} karaoke'...")

        def do_search():
            try:
                results = ktv_media.search_youtube(query)
                self.root.after(0, lambda: self._show_search_results(results))
            except Exception as exc:
                self.root.after(0, lambda: self._search_error(str(exc)))
        threading.Thread(target=do_search, daemon=True).start()

    def _show_search_results(self, results: list[dict]):
        self.search_results = results
        self.results_tree.delete(*self.results_tree.get_children())
        for r in results:
            dur = self._format_duration(r.get("duration"))
            self.results_tree.insert("", tk.END, text=r["title"], values=(dur,))
        self.search_btn.config(state=tk.NORMAL)
        self.status_var.set(f"Found {len(results)} results")

    def _search_error(self, msg: str):
        self.search_btn.config(state=tk.NORMAL)
        self.status_var.set(f"Search error: {msg}")

    # ── Queue management ────────────────────────────────────────────────

    def _add_selected_to_queue(self):
        sel = self.results_tree.selection()
        if not sel:
            return
        idx = self.results_tree.index(sel[0])
        if idx >= len(self.search_results):
            return
        song = self.search_results[idx].copy()
        self._enqueue(song)

    def _add_from_history(self):
        sel = self.history_tree.selection()
        if not sel:
            return
        idx = self.history_tree.index(sel[0])
        if idx >= len(self.history):
            return
        song = self.history[idx].copy()
        song.pop("played_at", None)
        self._enqueue(song)

    def _add_from_favorites(self):
        sel = self.favorites_tree.selection()
        if not sel:
            return
        idx = self.favorites_tree.index(sel[0])
        if idx >= len(self.favorites):
            return
        song = self.favorites[idx].copy()
        self._enqueue(song)

    def _enqueue(self, song: dict):
        song = dict(song)
        song["title"] = clean_title(song.get("title", "Unknown"))
        self._song_ordered = True
        self.queue.append(song)
        self._refresh_queue_view()
        self._status(f"Added: {song['title']}")
        if self.mode == "bg":
            # BGM keeps playing while the song loads; _start_vlc_playback
            # suspends it exactly where it is.
            self._play_next()
        else:
            # Resolve the next song while this one plays / the gap
            # runs, so the transition has no extraction dead air.
            self._prefetch_next_song()
            if self.mode == "gap" and self.queue:
                self._set_bgm_overlay(f"{cfg.NEXT_SONG_PREFIX}{self.queue[0]['title']}")

    def _remove_from_queue(self):
        sel = self.queue_tree.selection()
        if not sel:
            return
        idx = self.queue_tree.index(sel[0])
        if idx < len(self.queue):
            removed = self.queue.pop(idx)
            self._refresh_queue_view()
            self._refresh_gap_caption()  # head may have changed
            self._prefetch_next_song()  # head may have changed
            self.status_var.set(f"Removed: {removed['title']}")

    def _move_up(self):
        sel = self.queue_tree.selection()
        if not sel:
            return
        idx = self.queue_tree.index(sel[0])
        if idx > 0:
            self.queue[idx], self.queue[idx - 1] = self.queue[idx - 1], self.queue[idx]
            self._refresh_queue_view()
            self._refresh_gap_caption()  # head may have changed
            self._prefetch_next_song()  # head may have changed
            children = self.queue_tree.get_children()
            if children:
                self.queue_tree.selection_set(children[idx - 1])

    def _move_down(self):
        sel = self.queue_tree.selection()
        if not sel:
            return
        idx = self.queue_tree.index(sel[0])
        if idx < len(self.queue) - 1:
            self.queue[idx], self.queue[idx + 1] = self.queue[idx + 1], self.queue[idx]
            self._refresh_queue_view()
            self._refresh_gap_caption()  # head may have changed
            self._prefetch_next_song()  # head may have changed
            children = self.queue_tree.get_children()
            if children:
                self.queue_tree.selection_set(children[idx + 1])

    def _refresh_queue_view(self):
        self.queue_tree.delete(*self.queue_tree.get_children())
        for i, song in enumerate(self.queue):
            self.queue_tree.insert("", tk.END, text=song["title"], values=(i + 1,))

    # ── Favorites actions ───────────────────────────────────────────────

    def _favorite_from_search(self):
        sel = self.results_tree.selection()
        if not sel:
            return
        idx = self.results_tree.index(sel[0])
        if idx >= len(self.search_results):
            return
        song = self.search_results[idx]
        self._add_to_favorites(song)
        self.status_var.set(f"★ Favorited: {song['title']}")

    def _favorite_from_history(self):
        sel = self.history_tree.selection()
        if not sel:
            return
        idx = self.history_tree.index(sel[0])
        if idx >= len(self.history):
            return
        song = self.history[idx]
        self._add_to_favorites(song)
        self.status_var.set(f"★ Favorited: {song['title']}")

    def _favorite_current(self):
        if self.current_song:
            self._add_to_favorites(self.current_song)
            self.status_var.set(f"★ Favorited: {self.current_song['title']}")

    def _remove_favorite_selected(self):
        sel = self.favorites_tree.selection()
        if not sel:
            return
        idx = self.favorites_tree.index(sel[0])
        if idx >= len(self.favorites):
            return
        removed = self.favorites[idx]
        self._remove_from_favorites_by_url(removed.get("url", ""))
        self.status_var.set(f"Removed from favorites: {removed['title']}")

    # ── UI thread marshalling / status / captions ─────────────────────

    def _ui(self, fn, *args):
        """Run fn on the UI thread (safe from worker/VLC threads)."""
        self.root.after(0, lambda: fn(*args))

    def _status(self, msg: str):
        self.status_var.set(msg)

    def _show_message(self, text: str, top: bool = False):
        self._set_caption(text)

    def _set_bgm_overlay(self, text):
        self._bgm_overlay_text = text
        # Clearing the overlay must clear the label too: _start_vlc_
        # playback relied on this and the 下一首 transition caption
        # stayed lifted over the song while it played.
        self._set_caption(text or "")

    def _refresh_gap_caption(self):
        """Queue edited mid-transition: caption names the real head."""
        if self.mode != "gap":
            return
        text = (f"{cfg.NEXT_SONG_PREFIX}{self.queue[0]['title']}"
                if self.queue else self._idle_caption())
        self._set_bgm_overlay(text)
        self.now_playing_var.set(text)

    def _show_over_bgm(self, text: str):
        self.bgm_surface.tkraise()
        self._set_caption(text)

    def _show_song_video(self):
        self.song_surface.tkraise()
        self.caption_label.lift()

    def _show_bgm_video(self):
        self.bgm_surface.tkraise()
        self.caption_label.lift()

    def _idle_caption(self) -> str:
        return cfg.NO_SONG_MESSAGE if self._song_ordered else cfg.START_MESSAGE

    # ── Stream cache ────────────────────────────────────────────────────
    # Fetched play links are reused for STREAM_CACHE_TTL_S; a 403 /
    # playback failure forgets the link so the retry fetches a fresh
    # one. One expiry check (_fresh_stream) serves every path, an
    # expired entry never blocks a prefetch, concurrent callers share
    # one extraction, and forgetting a URL bumps its generation so an
    # extraction already in flight cannot repopulate the cache with
    # the invalidated link when it finishes.

    def _fresh_stream(self, url: str):
        """Cached (video_url, audio_url, title) if still fresh."""
        with self._stream_lock:
            hit = self._stream_cache.get(url)
            if hit and time.time() - hit[0] < cfg.STREAM_CACHE_TTL_S:
                return hit[1]
        return None

    def _stream_ready(self, url: str) -> bool:
        return self._fresh_stream(url) is not None

    def _get_stream(self, url: str):
        """(video_url, audio_url, title), cached for STREAM_CACHE_TTL_S."""
        for _ in range(3):  # re-loop only if invalidated while waiting
            fresh = self._fresh_stream(url)
            if fresh is not None:
                return fresh
            with self._stream_lock:
                gen = self._stream_gen.get(url, 0)
                entry = self._stream_inflight.get(url)
                if entry is None:
                    entry = {"gen": gen, "event": threading.Event(),
                             "result": None, "error": None}
                    self._stream_inflight[url] = entry
                    self._stream_failed.pop(url, None)
                    leader = True
                else:
                    leader = False
            if not leader:
                entry["event"].wait()
                with self._stream_lock:
                    invalidated = self._stream_gen.get(url, 0) != entry["gen"]
                if invalidated:
                    continue  # link was forgotten: fetch a fresh one
                if entry["error"] is not None:
                    raise entry["error"]
                return entry["result"]
            try:
                result = ktv_media.extract_stream(url)
            except Exception as exc:
                with self._stream_lock:
                    if self._stream_inflight.get(url) is entry:
                        del self._stream_inflight[url]
                    if self._stream_gen.get(url, 0) == gen:
                        self._stream_failed[url] = time.time()
                    entry["error"] = exc
                    entry["event"].set()
                raise
            with self._stream_lock:
                if self._stream_inflight.get(url) is entry:
                    del self._stream_inflight[url]
                if self._stream_gen.get(url, 0) == gen:
                    self._stream_cache[url] = (time.time(), result)
                    self._stream_failed.pop(url, None)
                # else: forgotten mid-flight — result is dropped,
                # waiters see the generation change and re-fetch.
                entry["result"] = result
                entry["event"].set()
            if self._stream_gen.get(url, 0) != gen:
                continue
            return result
        raise RuntimeError(f"stream link kept being invalidated: {url}")

    def _forget_stream(self, url: str):
        with self._stream_lock:
            self._stream_cache.pop(url, None)
            self._stream_failed.pop(url, None)
            self._stream_gen[url] = self._stream_gen.get(url, 0) + 1
            # Orphan any in-flight extraction: it may finish, but its
            # generation no longer matches, so it cannot re-cache.
            self._stream_inflight.pop(url, None)

    def _prefetch(self, url: str):
        if self._stream_ready(url):
            return  # expired entries fall through and re-fetch
        with self._stream_lock:
            if url in self._stream_inflight:
                return  # already resolving
        def work():
            try:
                self._get_stream(url)
            except Exception:
                pass  # recorded in _stream_failed by _get_stream
        threading.Thread(target=work, daemon=True).start()

    def _prefetch_next_song(self):
        """Resolve the queued head song ahead of its transition."""
        if self.queue:
            self._prefetch(self.queue[0]["url"])

    def _extract_stream(self, url: str, on_ok, on_err):
        def work():
            try:
                video_url, audio_url, title = self._get_stream(url)
                self._ui(on_ok, video_url, audio_url, title)
            except Exception as exc:
                self._ui(on_err, str(exc))
        threading.Thread(target=work, daemon=True).start()

    def _load_media(self, player, surface, video_url, audio_url=None,
                    start=None, end=None):
        instance = {id(self.gap_player): self.gap_instance,
                    id(self.bgm_player): self.bgm_instance}.get(
                        id(player), self.song_instance)
        media = instance.media_new(video_url)
        media.add_option(f":network-caching={cfg.NETWORK_CACHING_MS}")
        media.add_option(f":http-user-agent={cfg.VLC_USER_AGENT}")
        if audio_url:
            media.add_option(f":input-slave={audio_url}")
        if start:
            media.add_option(f":start-time={start:.1f}")
        if end:
            media.add_option(f":stop-time={end:.1f}")
        self.root.update_idletasks()
        player.set_hwnd(surface.winfo_id())
        surface.tkraise()
        self.caption_label.lift()
        player.set_media(media)
        result = player.play()  # 0 = started, -1 = VLC refused
        # Volume/mute set before play() are dropped (no audio output yet).
        self._assert_audio(player)
        self.root.after(600, lambda: self._assert_audio(player))
        self.root.after(300, lambda: player.set_hwnd(surface.winfo_id()))
        return result

    def _assert_audio(self, player):
        if player is self.gap_player and self.mode != "gap":
            return  # gap preload stays muted until it actually plays
        player.audio_set_mute(False)
        player.audio_set_volume(self.volume_var.get())

    # ── Background music ────────────────────────────────────────────────
    # Songs of the BGM_LIST_URL playlist (L1, L2, ...) in shuffle-bag
    # random order, alternating with random "singles" (BGM_SINGLES or
    # favorites+history) integrated into the same bag pool. BGM is
    # never stopped for a song, only paused (_bgm_suspend), so it
    # resumes exactly where it was.

    def _load_bgm_list(self):
        """Fetch the playlist (L1, L2, ...) in background; retried."""
        def work():
            try:
                tracks = ktv_media.playlist_tracks(cfg.BGM_LIST_URL,
                                                   cfg.BGM_LIST_LIMIT)
                self._ui(self._set_bgm_list, tracks)
            except Exception as exc:
                self._ui(self._bgm_list_failed, str(exc))
        threading.Thread(target=work, daemon=True).start()

    def _bgm_list_failed(self, msg: str):
        self._status(f"Could not load the background playlist (retrying): {msg}")
        self.root.after(cfg.BGM_LIST_RETRY_MS, self._load_bgm_list)

    def _set_bgm_list(self, tracks: list[dict]):
        if not tracks:
            self._bgm_list_failed("the playlist is empty")
            return
        # Integrate singles into the bag pool (alternation preserved:
        # singles are labelled S1, S2... and interleaved by the bag).
        pool, seen = list(tracks), {t["url"] for t in tracks}
        singles = [{"title": "背景音樂", "url": u} for u in cfg.BGM_SINGLES]
        singles += [e for e in self.favorites + self.history if e.get("url")]
        n = 0
        for e in singles:
            if e["url"] not in seen:
                seen.add(e["url"]); n += 1
                pool.append({**e, "label": f"S{n}"})
        self._bgm_list = pool
        self._bgm_bag = []
        if self._bgm_wanted:
            self._bgm_resume()

    def _pick_bgm(self) -> dict:
        """Next background song: random order, every song once before
        any repeats, never twice in a row."""
        if not self._bgm_bag:
            self._bgm_bag = random.sample(self._bgm_list, len(self._bgm_list))
            last = self._bgm_track
            if len(self._bgm_bag) > 1 and last and \
                    self._bgm_bag[-1]["url"] == last["url"]:
                self._bgm_bag[0], self._bgm_bag[-1] = \
                    self._bgm_bag[-1], self._bgm_bag[0]
        return dict(self._bgm_bag.pop())

    def _current_bgm(self) -> dict:
        if self._bgm_track is None:
            self._bgm_track = self._pick_bgm()
            self._bgm_upcoming = self._pick_bgm()
            self._prefetch(self._bgm_upcoming["url"])
        return self._bgm_track

    def _advance_bgm(self):
        self._current_bgm()
        self._bgm_track = self._bgm_upcoming or self._pick_bgm()
        self._bgm_upcoming = self._pick_bgm()
        self._prefetch(self._bgm_upcoming["url"])

    def _bgm_in_foreground(self) -> bool:
        """BGM owns the screen: no queued song loading/playing and no
        transition message."""
        return self.bgm_active and self.current_song is None \
            and not self._transition_active()

    def _transition_active(self) -> bool:
        return self.transition_active

    def _bgm_resume(self):
        """Make background music audible, continuing exactly where paused."""
        if self.bgm_active:
            return
        if not self._bgm_list:
            self._bgm_wanted = True  # starts when playlist arrives
            return
        self._bgm_wanted = False
        self.bgm_active = True
        self._bgm_failures = 0
        state = self.bgm_player.get_state()
        if self._bgm_loaded and state in (vlc.State.Paused, vlc.State.Playing,
                                          vlc.State.Buffering, vlc.State.Opening):
            pos = self.bgm_player.get_time()
            self.bgm_player.set_pause(0)
            self._assert_audio(self.bgm_player)
            token = self._bgm_token
            self.root.after(4000, lambda: self._bgm_check_alive(token, pos))
            if self._bgm_in_foreground():
                self._show_bgm_foreground()
            return
        # Nothing usable loaded: (re)load, from saved position if any.
        self._bgm_loaded = False
        start = None
        track = self._current_bgm()
        if self._bgm_saved and self._bgm_saved[0] == track["url"]:
            start = self._bgm_saved[1]
        self._play_bgm_track(start)

    def _bgm_check_alive(self, token: int, pos_before: int):
        """After resuming a long-paused stream, reload if VLC stalled."""
        if not self.bgm_active or token != self._bgm_token or not self._bgm_loaded:
            return
        state = self.bgm_player.get_state()
        if state == vlc.State.Paused:
            return  # paused by the user
        stalled = state == vlc.State.Playing and \
            self.bgm_player.get_time() <= pos_before
        if stalled or state in (vlc.State.Error, vlc.State.Ended,
                                vlc.State.Stopped, vlc.State.NothingSpecial):
            self._bgm_reload_from_saved(max(pos_before, 0) / 1000.0)

    def _bgm_reload_from_saved(self, pos_s: float):
        url = self._current_bgm()["url"]
        self._forget_stream(url)
        self._bgm_saved = (url, pos_s)
        self._bgm_loaded = False
        self.bgm_player.stop()
        self._play_bgm_track(pos_s)

    def _bgm_suspend(self):
        """Pause background music (a queued song is starting)."""
        self._bgm_wanted = False
        if not self.bgm_active:
            return
        self.bgm_active = False
        if self._bgm_loaded:
            pos_ms = self.bgm_player.get_time()
            if pos_ms and pos_ms > 0:
                self._bgm_saved = (self._current_bgm()["url"], pos_ms / 1000.0)
            self.bgm_player.set_pause(1)

    _pause_background = _bgm_suspend

    def _next_bgm(self):
        if not self._bgm_list:
            return  # playlist still loading (e.g. N pressed at startup)
        self._bgm_loaded = False
        self._bgm_saved = None
        self._advance_bgm()
        if self.bgm_active:
            self._play_bgm_track()

    def _play_bgm_track(self, start: float | None = None,
                        expected_token: int | None = None):
        if not self.bgm_active:
            return
        if expected_token is not None and expected_token != self._bgm_token:
            return
        self._bgm_token += 1
        token = self._bgm_token
        track = self._current_bgm()
        end = track.get("end")
        if start is not None and end and start >= end - cfg.BGM_RESUME_MIN_LEFT_S:
            self._next_bgm()  # almost finished: next track
            return
        start = max(track.get("start") or 0, start or 0) or None
        if self._bgm_in_foreground():
            self.now_playing_var.set("🎵 Loading background music...")
            self._status("Loading background music...")
        elif self._bgm_overlay_text:
            self._show_message(self._bgm_overlay_text, top=True)

        def extract():
            try:
                video_url, audio_url, title = self._get_stream(track["url"])
                self._ui(self._start_bgm_playback, token, track,
                         video_url, audio_url, title, start)
            except Exception as exc:
                self._ui(self._bgm_error, token, str(exc))
        threading.Thread(target=extract, daemon=True).start()

    def _start_bgm_playback(self, token: int, track: dict, video_url: str,
                            audio_url: str | None, title: str,
                            start: float | None):
        if token != self._bgm_token or not self.bgm_active:
            return  # superseded, or a song started meanwhile
        self._bgm_loaded = True
        self.root.after(5000, lambda: self._bgm_confirm_playing(token))
        self._bgm_title = f"[{track.get('label', 'BGM')}] {clean_title(title)}"
        if self._load_media(self.bgm_player, self.bgm_surface,
                            video_url, audio_url, start,
                            track.get("end")) == -1:
            self._bgm_loaded = False
            self._bgm_error(token, "VLC could not start playback")
            return
        if self._bgm_in_foreground():
            self._show_bgm_foreground()
        else:
            # Gap or loading: BGM video with the caption on top
            if self._bgm_overlay_text:
                self._show_over_bgm(self._bgm_overlay_text)
            if self.current_song is None:
                self.now_playing_var.set(f"🎵 BGM: {self._bgm_title}")

    def _bgm_confirm_playing(self, token: int):
        # Only a track that actually plays for a while clears the
        # failure count; resetting on load made 403s loop forever.
        if token == self._bgm_token and self._bgm_loaded and \
                self.bgm_player.get_state() == vlc.State.Playing:
            self._bgm_failures = 0
            track = self._current_bgm()
            track.pop("_retried", None)

    def _show_bgm_foreground(self):
        # Nothing queued: keep 請點歌/沒歌啦 caption on the background MV
        self._set_bgm_overlay(self._idle_caption())
        self._show_bgm_video()
        self.now_playing_var.set(f"🎵 BGM: {self._bgm_title}")
        self.pause_btn.config(
            text="▶ Resume" if self.bgm_player.get_state() == vlc.State.Paused
            else "⏸ Pause")
        self.pause_btn.config(state=tk.NORMAL)
        self.skip_btn.config(state=tk.NORMAL)
        self.fav_btn.config(state=tk.DISABLED)
        self._status("Background music — add a song to the queue to start singing!")

    def _on_bgm_end(self):
        if self._bgm_loaded:
            self._next_bgm()

    def _on_bgm_error_event(self):
        if not self._bgm_loaded:
            return
        if not self.bgm_active:
            self._bgm_loaded = False
            self._forget_stream(self._current_bgm()["url"])
            return
        self._bgm_loaded = False
        self._bgm_error(self._bgm_token, "playback failed")

    def _bgm_error(self, token: int, msg: str):
        if not self.bgm_active or token != self._bgm_token:
            return
        track = self._current_bgm()
        self._forget_stream(track["url"])
        self._bgm_failures += 1
        if not track.get("_retried") and self._bgm_failures < cfg.BGM_MAX_FAILURES:
            # Often just an expired link (403): fresh link, retry track
            track["_retried"] = True
            self._bgm_track = track
            start = self._bgm_saved[1] if self._bgm_saved and \
                self._bgm_saved[0] == track["url"] else None
            delay = min(cfg.BGM_RETRY_MS * 2 ** self._bgm_failures, 8000)
            self.root.after(delay,
                            lambda: self._play_bgm_track(start, token))
            return
        if self._bgm_failures >= cfg.BGM_MAX_FAILURES:
            # Every track failed; give up rather than retrying forever
            if self._bgm_in_foreground():
                self._show_message(cfg.IDLE_MESSAGE)
                self.pause_btn.config(state=tk.DISABLED)
                self.skip_btn.config(state=tk.DISABLED)
                self.now_playing_var.set("Nothing playing")
            self.bgm_active = False
            if self._bgm_overlay_text:
                self._show_message(self._bgm_overlay_text, top=True)
            self._status(f"Background music unavailable: {msg}")
            return
        self._status(f"Background music error, trying next track: {msg}")
        self._bgm_saved = None
        self._advance_bgm()
        delay = min(cfg.BGM_RETRY_MS * 2 ** self._bgm_failures, 8000)
        self.root.after(delay, lambda: self._play_bgm_track(None, token))

    # ── Gap clip / transition ───────────────────────────────────────────
    # Transition = gap period between two queued songs; gap = clip
    # shown during it. Prepared ahead while a song plays (paused,
    # volume 0, own audio output), health-checked every 2s. Only one
    # player audible; last song goes straight back to BGM.

    def _prepare_gap_clip(self):
        if getattr(self, "_gap_prepare_failures", 0) >= 3:
            return  # give up; transition falls back to BGM
        if self.mode != "song":
            return  # never at startup/idle: only BGM audible there
        if self.gap_preload and self.gap_preload.get("ready"):
            return
        section = random.choice(cfg.GAP_SECTIONS) if cfg.GAP_SECTIONS else None
        if not section:
            return
        length = section.get("random_length", cfg.GAP_SECONDS)

        def work():  # network off UI thread
            try:
                video_url, audio_url, _t = self._get_stream(section["source"])
                duration = ktv_media.video_duration(section["source"]) or 60
            except Exception:
                self._gap_prepare_failures = \
                    getattr(self, "_gap_prepare_failures", 0) + 1
                self._forget_stream(section["source"])
                return
            lo = cfg.GAP_RANDOM_SKIP_START
            hi = max(lo, duration - cfg.GAP_RANDOM_SKIP_END - length)
            start = random.uniform(lo, hi) if hi > lo else 0
            def ok():
                if self.mode != "song":
                    return
                self.gap_preload = {"video_url": video_url,
                                    "audio_url": audio_url, "start": start,
                                    "length": length, "ready": True}
                self._load_gap_clip()
            self._ui(ok)
        threading.Thread(target=work, daemon=True).start()

    _preload_gap_clip = _prepare_gap_clip

    def _load_gap_clip(self):
        pre = self.gap_preload
        if not pre or self.mode != "song":
            return
        media = self.gap_instance.media_new(pre["video_url"])
        media.add_option(f":network-caching={cfg.NETWORK_CACHING_MS}")
        media.add_option(f":http-user-agent={cfg.VLC_USER_AGENT}")
        media.add_option(f":start-time={pre['start']:.1f}")
        if pre["audio_url"]:
            media.add_option(f":input-slave={pre['audio_url']}")
        self.root.update_idletasks()
        self.gap_player.set_hwnd(self.gap_surface.winfo_id())
        self.gap_player.set_media(media)
        self.gap_player.audio_set_mute(True)
        self.gap_player.audio_set_volume(0)
        self.gap_player.play()
        self.gap_player.audio_set_mute(True)
        self.gap_player.audio_set_volume(0)
        self.root.after(300, self._silence_gap_preload)
        self.root.after(800, self._pause_gap_preload)
        self._schedule_gap_health()

    def _schedule_gap_health(self):
        if self._gap_health_timer:
            self.root.after_cancel(self._gap_health_timer)
        self._gap_health_timer = self.root.after(cfg.GAP_HEALTH_CHECK_MS,
                                                 self._gap_watch_parked)

    def _gap_watch_parked(self):
        """Every 2s: parked clip still has sound / not dropped."""
        self._gap_health_timer = None
        if self.mode == "gap":
            return
        if self.gap_preload and self.gap_preload.get("ready"):
            if self.gap_player.get_state() in (vlc.State.Error,
                                               vlc.State.Stopped,
                                               vlc.State.Ended):
                self.gap_preload = None
                self._gap_prepare_failures = \
                    getattr(self, "_gap_prepare_failures", 0) + 1
                for sec in cfg.GAP_SECTIONS:
                    self._forget_stream(sec["source"])
                if self.mode == "song":
                    self._prepare_gap_clip()
                return
            self._silence_gap_preload()
            self._schedule_gap_health()

    _gap_health_check = _gap_watch_parked

    def _silence_gap_preload(self):
        if self.mode != "gap":
            self.gap_player.audio_set_mute(True)
            self.gap_player.audio_set_volume(0)

    def _pause_gap_preload(self):
        self._silence_gap_preload()
        if self.mode != "gap" and self.gap_player.get_state() == vlc.State.Playing:
            self.gap_player.pause()

    # Every gap phase (clip, BGM fallback, waiting for the next
    # song) is one attempt. Starting a phase cancels the previous
    # phase's timers; leaving the gap invalidates the attempt, so a
    # callback already queued by a skipped/finished clip is ignored
    # instead of advancing a later gap.
    def _gap_begin_attempt(self) -> int:
        self._cancel_gap_timers()
        self._gap_attempt += 1
        return self._gap_attempt

    def _cancel_gap_timers(self):
        for timer in self._gap_timers:
            self.root.after_cancel(timer)
        self._gap_timers = []
        self.gap_timer = None

    def _gap_end_attempt(self):
        self._gap_attempt += 1  # invalidate queued callbacks
        self._cancel_gap_timers()

    def _gap_after(self, attempt: int, ms: int, fn):
        def fire():
            if attempt == self._gap_attempt and self.mode == "gap":
                fn()
        timer = self.root.after(ms, fire)
        self._gap_timers.append(timer)
        return timer

    def _begin_song_transition(self):
        if not self.queue:
            self._play_next()  # no transition; resumes BGM + 沒歌啦
            return
        self.transition_active = True
        self._prefetch_next_song()
        self._start_gap_clip()

    def _start_gap_clip(self):
        attempt = self._gap_begin_attempt()
        self.mode = "gap"
        self._bgm_suspend()  # only one player audible
        nxt = self.queue[0]["title"] if self.queue else ""
        self._set_bgm_overlay(f"{cfg.NEXT_SONG_PREFIX}{nxt}")
        self.now_playing_var.set(f"{cfg.NEXT_SONG_PREFIX}{nxt}")
        pre, self.gap_preload = self.gap_preload, None
        if pre and pre.get("ready"):
            self.gap_player.set_hwnd(self.gap_surface.winfo_id())
            self.gap_surface.tkraise()
            self.caption_label.lift()
            self.gap_player.audio_set_mute(False)
            self.gap_player.audio_set_volume(self.volume_var.get())
            started = True
            if self.gap_player.get_state() == vlc.State.Paused:
                started = self.gap_player.play() != -1
                self._assert_audio(self.gap_player)
                self._gap_after(attempt, 600,
                                lambda: self._assert_audio(self.gap_player))
            else:
                started = self._load_media(
                    self.gap_player, self.gap_surface,
                    pre["video_url"], pre["audio_url"],
                    pre["start"]) != -1
            if not started:
                self._transition_bgm_fallback()
                return
            self.gap_playing = True
            length = pre.get("length", cfg.GAP_SECONDS)
            self.gap_timer = self._gap_after(
                attempt, int((length + 2.5) * 1000),
                self._finish_song_transition)  # safety timer
            self._gap_after(attempt, 3000, self._gap_check)
            self._gap_after(attempt, int(length * 1000),
                            self._gap_watch_end)
        else:
            self._transition_bgm_fallback()

    def _gap_check(self):
        """No sound 3s into the clip -> BGM fills the transition."""
        if self.mode == "gap" and self.gap_playing:
            if self.gap_player.get_state() not in (vlc.State.Playing,
                                                   vlc.State.Buffering) \
                    or self.gap_player.audio_get_volume() <= 0:
                self._transition_bgm_fallback()

    def _transition_bgm_fallback(self):
        attempt = self._gap_begin_attempt()  # clip timers die here
        self.mode = "gap"
        self.gap_playing = False
        self.transition_active = True
        self.gap_player.stop()
        self.bgm_active = False  # _bgm_resume flips it on
        self._bgm_resume()  # BGM plays SONG_TRANSITION_MS, same caption
        self._show_over_bgm(self._bgm_overlay_text or "")
        self.gap_timer = self._gap_after(
            attempt, cfg.SONG_TRANSITION_MS, self._finish_song_transition)

    def _on_gap_error(self, event):
        # Tag with the attempt live when VLC raised it; an error from
        # a skipped clip must not kill a later gap.
        attempt = self._gap_attempt
        self._ui(self._gap_audio_failed, attempt)

    def _gap_audio_failed(self, attempt: int | None = None):
        for sec in cfg.GAP_SECTIONS:
            self._forget_stream(sec["source"])  # never retry same URL
        if self.mode == "gap" and attempt in (None, self._gap_attempt) \
                and self.gap_playing:
            self._status("Gap clip failed — BGM transition fallback")
            self._transition_bgm_fallback()

    def _gap_watch_end(self):
        if self.mode == "gap" and self.gap_playing:
            self._finish_song_transition()

    _on_gap_end = _gap_watch_end

    def _finish_song_transition(self, force: bool = False):
        if self.mode != "gap":
            return
        if not force and self.queue and \
                not self._stream_ready(self.queue[0]["url"]):
            # Next song not resolved yet (prefetch missed/failed):
            # keep BGM running under the 下一首 caption until it is,
            # instead of dead air while extraction runs.
            self._gap_wait_for_next()
            return
        self._gap_end_attempt()
        self.transition_active = False
        self.gap_playing = False
        self.gap_player.stop()
        next_ready = not self.queue or \
            self._stream_ready(self.queue[0]["url"])
        if next_ready:
            self._bgm_suspend()  # in case BGM filled in
            self._set_bgm_overlay(None)
            self._set_caption("")
        # else BGM keeps playing through the load; _play_next shows
        # it under the caption and _start_vlc_playback suspends it.
        self._play_next()

    def _gap_wait_for_next(self):
        attempt = self._gap_begin_attempt()
        self.gap_playing = False
        self.transition_active = True
        self.gap_player.stop()
        nxt = self.queue[0]
        self._gap_wait_url = nxt["url"]
        self._gap_wait_deadline = time.monotonic() + cfg.NEXT_SONG_WAIT_S
        self._set_bgm_overlay(f"{cfg.NEXT_SONG_PREFIX}{nxt['title']}")
        self.now_playing_var.set(f"{cfg.NEXT_SONG_PREFIX}{nxt['title']}")
        self._prefetch_next_song()
        if not self.bgm_active:
            self._bgm_resume()
        self._show_over_bgm(self._bgm_overlay_text or "")
        self._gap_after(attempt, 500, lambda: self._gap_wait_poll(attempt))

    def _gap_wait_poll(self, attempt: int):
        if not self.queue:
            self._finish_song_transition(force=True)
            return
        head = self.queue[0]
        if head["url"] != self._gap_wait_url:  # queue edited mid-wait
            self._gap_wait_url = head["url"]
            self._set_bgm_overlay(f"{cfg.NEXT_SONG_PREFIX}{head['title']}")
            self.now_playing_var.set(
                f"{cfg.NEXT_SONG_PREFIX}{head['title']}")
            self._prefetch_next_song()
        with self._stream_lock:
            failed = head["url"] in self._stream_failed
            pending = head["url"] in self._stream_inflight
        if self._stream_ready(head["url"]) or (failed and not pending) \
                or time.monotonic() >= self._gap_wait_deadline:
            # Ready, or give up waiting: the normal load path (with
            # BGM still running) retries and reports any error.
            self._finish_song_transition(force=True)
            return
        if not pending:
            self._prefetch_next_song()
        self._gap_after(attempt, 500, lambda: self._gap_wait_poll(attempt))

    # ── Queued songs ────────────────────────────────────────────────────
    # A song is "loading" from extraction until VLC confirms Playing
    # (health check), under a deadline per phase; only then is it
    # "playing" (is_playing). Each attempt has an ID: extraction
    # completions and VLC events from a skipped/superseded attempt
    # are ignored. Resume positions are recorded per song while it
    # plays — never read back from a player that may still hold the
    # previous song.

    def _arm_song_deadline(self, song: dict, attempt: int, timeout_s: float):
        if self._song_start_timer:
            self.root.after_cancel(self._song_start_timer)
        self._song_start_timer = self.root.after(
            int(timeout_s * 1000),
            lambda: self._song_startup_timeout(song, attempt))

    def _begin_song_attempt(self, song: dict, timeout_s: float) -> int:
        if self._song_health_timer:
            self.root.after_cancel(self._song_health_timer)
            self._song_health_timer = None
        self._song_attempt += 1
        attempt = self._song_attempt
        self.song_state = "loading"
        self.is_playing = False
        self._song_vlc_started = False
        self._arm_song_deadline(song, attempt, timeout_s)
        return attempt

    def _end_song_attempt(self):
        """Invalidate the current attempt and its timers (skip/end)."""
        self._song_attempt += 1
        self.song_state = "idle"
        self.is_playing = False
        self._song_vlc_started = False
        self._song_reloading = False
        for attr in ("_song_start_timer", "_song_health_timer"):
            timer = getattr(self, attr)
            if timer:
                self.root.after_cancel(timer)
                setattr(self, attr, None)

    def _song_startup_timeout(self, song: dict, attempt: int):
        if attempt != self._song_attempt or self.current_song is not song \
                or self.mode != "song" or self.song_state != "loading":
            return
        # VLC stuck in Opening/Buffering (or extraction hung) with no
        # error event: fail the attempt so the retry path runs.
        self._playback_error(song, "timed out starting", attempt)

    def _confirm_song_playing(self, song: dict, attempt: int):
        if self.song_state != "loading" or attempt != self._song_attempt:
            return
        self.song_state = "playing"
        self.is_playing = True
        # 下一首 is a transition-only caption: once Playing is
        # confirmed it must not sit over the song, even if something
        # re-set it between VLC start and this confirmation.
        self._set_bgm_overlay(None)
        if self._song_start_timer:
            self.root.after_cancel(self._song_start_timer)
            self._song_start_timer = None
        self.now_playing_var.set(f"♪ {song['title']}")
        self._status(f"Now playing: {song['title']}")
        if not song.get("_history_added"):
            song["_history_added"] = True
            self._add_to_history(song)
            self._gap_prepare_failures = 0
        self._prepare_gap_clip()
        self._prefetch_next_song()

    def _play_next(self):
        if not self.queue:
            self._end_song_attempt()
            self.mode = "bg"
            self.current_song = None
            self.transition_active = False
            self.gap_playing = False
            self._set_bgm_overlay(self._idle_caption())
            self._bgm_resume()  # exact spot + 沒歌啦
            if self.bgm_active and self._bgm_loaded:
                self._show_bgm_foreground()
            return
        song = self.queue.pop(0)
        self._refresh_queue_view()
        song["_retries"] = 0
        song["_audio_reloads"] = 0
        song["_resume_pos_s"] = None  # only this song's positions count
        song["_history_added"] = False
        self.mode = "song"
        self.current_song = song
        self.now_playing_var.set(f"Loading: {song['title']}")
        self.pause_btn.config(text="⏸ Pause")
        for btn in (self.pause_btn, self.skip_btn, self.fav_btn):
            btn.config(state=tk.NORMAL)
        if self.bgm_active and self._bgm_loaded:
            # BGM fills the load (no dead air); suspended on start.
            self._set_bgm_overlay(f"{cfg.NEXT_SONG_PREFIX}{song['title']}")
            self._show_over_bgm(self._bgm_overlay_text)
        else:
            self._set_bgm_overlay(None)
            self._set_caption("")
        self._load_song(song)

    def _load_song(self, song: dict, start: float | None = None):
        attempt = self._begin_song_attempt(song, cfg.SONG_EXTRACT_TIMEOUT_S)
        def work():
            try:
                video_url, audio_url, _title = self._get_stream(song["url"])
                self._ui(self._start_vlc_playback, video_url, song,
                         audio_url, start, attempt)
            except Exception as exc:
                self._ui(self._playback_error, song, str(exc), attempt)
        threading.Thread(target=work, daemon=True).start()

    def _start_vlc_playback(self, stream_url: str, song: dict,
                            audio_url: str | None = None,
                            start: float | None = None,
                            attempt: int | None = None):
        if self.current_song is not song or self.mode != "song" \
                or (attempt is not None and attempt != self._song_attempt):
            return  # superseded/skipped while extracting
        if attempt is None:
            attempt = self._song_attempt
        self._song_reloading = False
        self._song_vlc_started = True
        if start:
            song["_resume_pos_s"] = start
        # Extraction done; VLC now gets its own Opening deadline.
        self._arm_song_deadline(song, attempt, cfg.SONG_START_TIMEOUT_S)
        self.idle_label.place_forget()
        self._bgm_suspend()  # pause background music right where it is
        self._set_bgm_overlay(None)
        self._show_song_video()
        if self._load_media(self.player, self.song_surface, stream_url,
                            audio_url, start=start) == -1:
            self._playback_error(song, "VLC could not start playback",
                                 attempt)
            return
        self._schedule_song_health(song, attempt)
        self._prefetch_next_song()  # resolve next while this plays
        self.now_playing_var.set(f"Loading: {song['title']}")
        self.pause_btn.config(text="⏸ Pause")
        for btn in (self.pause_btn, self.skip_btn, self.fav_btn):
            btn.config(state=tk.NORMAL)
        self._status(f"Loading: {song['title']}")

    def _schedule_song_health(self, song: dict, attempt: int):
        if self._song_health_timer:
            self.root.after_cancel(self._song_health_timer)
        song["_health_pos"] = -1
        song["_health_stall"] = 0
        song["_health_no_audio"] = 0
        song["_health_age"] = 0
        song["_audio_stat"] = None
        song["_audio_stall"] = 0
        self._song_health_timer = self.root.after(
            2000, lambda: self._song_health_check(song, attempt))

    def _decoded_audio_count(self):
        """VLC decoded-audio frame count, or None if unavailable.

        audio_get_track() only says a track is selected; the stats
        counter is the feasible signal that audio is actually being
        decoded (split input-slave audio can stall while video and
        position keep advancing)."""
        try:
            media = self.player.get_media()
            if media is None:
                return None
            stats = vlc.MediaStats()
            if media.get_stats(stats) in (0, -1, False):
                return None
            count = getattr(stats, "decoded_audio", None)
            if count is None:
                count = getattr(stats, "played_abuffers", None)
            return count
        except Exception:
            return None

    def _song_health_check(self, song: dict, attempt: int):
        """Every 2s: song started, still audible and advancing?

        Split video+input-slave audio streams can lose the audio
        slave midway (403/expiry) while video keeps playing. Detect
        mute/volume drift, missing audio track, a stalled position,
        or decoded-audio frames stopping, and reload a fresh stream
        at the current spot. Before Playing is confirmed this only
        watches for the start (the deadline handles a stuck load).
        """
        self._song_health_timer = None
        if self.current_song is not song or self.mode != "song" \
                or attempt != self._song_attempt or self._song_reloading \
                or self.song_state not in ("loading", "playing"):
            return
        state = self.player.get_state()
        pos = self.player.get_time()
        if state in (vlc.State.Playing, vlc.State.Paused):
            self._confirm_song_playing(song, attempt)
            if pos and pos > 0:
                song["_resume_pos_s"] = pos / 1000.0
        if state == vlc.State.Paused:
            self._song_health_timer = self.root.after(
                2000, lambda: self._song_health_check(song, attempt))
            return  # user paused: not a failure
        song["_health_age"] = song.get("_health_age", 0) + 1
        # Re-assert slider volume/mute if anything drifted it.
        if self.player.audio_get_mute() or \
                self.player.audio_get_volume() != self.volume_var.get():
            self._assert_audio(self.player)
        prev_pos = song.get("_health_pos", -1)
        stalled = state == vlc.State.Playing and pos >= 0 and \
            pos <= prev_pos
        song["_health_stall"] = song.get("_health_stall", 0) + 1 if stalled else 0
        song["_health_pos"] = pos
        no_audio = self.song_state == "playing" and \
            song["_health_age"] >= 3 and \
            state in (vlc.State.Playing, vlc.State.Buffering) and \
            self.player.audio_get_track() == -1
        song["_health_no_audio"] = \
            song.get("_health_no_audio", 0) + 1 if no_audio else 0
        # Audio decoding stalled while video/position advance.
        audio_stalled = False
        if self.song_state == "playing" and state == vlc.State.Playing \
                and pos > prev_pos >= 0 \
                and self.player.audio_get_track() != -1 \
                and not self.player.audio_get_mute() \
                and self.player.audio_get_volume() > 0:
            count = self._decoded_audio_count()
            if count is not None:
                audio_stalled = count == song.get("_audio_stat")
                song["_audio_stat"] = count
        song["_audio_stall"] = \
            song.get("_audio_stall", 0) + 1 if audio_stalled else 0
        if song["_health_no_audio"] >= 2 or song["_health_stall"] >= 3 \
                or song["_audio_stall"] >= 3:
            resume = song.get("_resume_pos_s") or max(pos, 0) / 1000.0
            self._reload_song_audio(song, resume, attempt)
            return
        self._song_health_timer = self.root.after(
            2000, lambda: self._song_health_check(song, attempt))

    def _reload_song_audio(self, song: dict, pos_s: float,
                           attempt: int | None = None):
        """Fresh stream, resume at pos_s; max 2 reloads per song."""
        if self.current_song is not song or \
                (attempt is not None and attempt != self._song_attempt):
            return
        if song.get("_audio_reloads", 0) >= 2:
            self._status("Song audio lost again — skipping")
            self._playback_error(song, "audio lost", attempt)
            return
        song["_audio_reloads"] = song.get("_audio_reloads", 0) + 1
        song["_resume_pos_s"] = pos_s
        self._song_reloading = True
        self._forget_stream(song["url"])  # never reuse the dead link
        self._status(f"Song audio lost — reloading at {int(pos_s)}s...")
        attempt = self._begin_song_attempt(song, cfg.SONG_EXTRACT_TIMEOUT_S)
        self._song_reloading = True
        def work():
            try:
                video_url, audio_url, _t = self._get_stream(song["url"])
                self._ui(self._start_vlc_playback, video_url, song,
                         audio_url, pos_s, attempt)
            except Exception as exc:
                self._ui(self._playback_error, song, str(exc), attempt)
        threading.Thread(target=work, daemon=True).start()

    def _playback_error(self, song: dict, msg: str,
                        attempt: int | None = None):
        if self.current_song is not song or \
                (attempt is not None and attempt != self._song_attempt):
            return
        # Invalidate this attempt: a late extraction completion or VLC
        # event from it must not start alongside the retry below.
        self._song_attempt += 1
        attempt = self._song_attempt
        self._song_reloading = False
        self._song_vlc_started = False
        self.is_playing = False
        for attr in ("_song_start_timer", "_song_health_timer"):
            timer = getattr(self, attr)
            if timer:
                self.root.after_cancel(timer)
                setattr(self, attr, None)
        self.player.stop()  # a stuck Opening must not start later
        self._forget_stream(song["url"])
        if song.get("_retries", 0) < cfg.SONG_RETRIES:
            # Expired link (403) / dropped / timed out: fresh link,
            # resume only from a position recorded for THIS song.
            song["_retries"] = song.get("_retries", 0) + 1
            self.song_state = "loading"
            self._status(f"Retrying '{song['title']}'...")
            recorded = song.get("_resume_pos_s") or 0
            resume = recorded if recorded > 5 else None
            def retry():
                if self.current_song is song and self.mode == "song" \
                        and attempt == self._song_attempt:
                    self._load_song(song, resume)
            self.root.after(
                cfg.SONG_RETRY_DELAY_MS * 2 ** (song["_retries"] - 1), retry)
            return
        self._status(f"Error playing '{song['title']}': {msg}")
        self._end_song_attempt()
        self.current_song = None
        self._begin_song_transition()

    def _on_song_error(self, event=None):
        # Tag with the attempt live when VLC raised it; events from a
        # previous song (or before this attempt reached VLC) are stale.
        song, attempt, started = (self.current_song, self._song_attempt,
                                  self._song_vlc_started)
        def handle():
            if started and song is not None \
                    and self.current_song is song \
                    and attempt == self._song_attempt:
                self._playback_error(song, "playback failed", attempt)
        self._ui(handle)

    def _on_song_end(self, event=None):
        song, attempt, started = (self.current_song, self._song_attempt,
                                  self._song_vlc_started)
        def handle():
            if started and song is not None \
                    and self.current_song is song \
                    and attempt == self._song_attempt:
                self._end_song_attempt()
                self.current_song = None
                self._begin_song_transition()
        self._ui(handle)


    # ── Controls ────────────────────────────────────────────────────────

    def _active_player(self):
        return {"song": self.player, "gap": self.gap_player}.get(self.mode, self.bgm_player)

    def _toggle_pause(self):
        if self.mode == "song" and self.song_state == "loading":
            return  # nothing to pause yet (player may hold last song)
        player = self._active_player()
        state = player.get_state()
        if state == vlc.State.Playing:
            player.pause()
            self.pause_btn.config(text="▶ Resume")
            self.status_var.set("Paused")
        elif state == vlc.State.Paused:
            player.play()
            self.pause_btn.config(text="⏸ Pause")
            self.status_var.set("Playing")

    def _skip(self):
        if self.mode == "bg":
            self._next_bgm()
        elif self.mode == "gap":
            # Cancel/invalidate every timer of this gap attempt, not
            # just the safety timer, before the next phase starts.
            self._gap_end_attempt()
            self.gap_player.stop()
            self.transition_active = False
            self.gap_playing = False
            self._play_next()
        elif self.mode == "song":
            self._end_song_attempt()
            self.player.stop()
            self.current_song = None
            self._begin_song_transition()

    def _on_volume_change(self, val):
        vol = int(float(val))
        for player in (self.player, self.bgm_player):
            player.audio_set_volume(vol)
            player.audio_set_mute(False)
        if self.mode == "gap" and self.gap_playing:
            self.gap_player.audio_set_volume(vol)
            self.gap_player.audio_set_mute(False)

    # ── Helpers ─────────────────────────────────────────────────────────

    @staticmethod
    def _format_duration(seconds) -> str:
        if not seconds:
            return "--:--"
        seconds = int(seconds)
        m, s = divmod(seconds, 60)
        h, m = divmod(m, 60)
        if h:
            return f"{h}:{m:02d}:{s:02d}"
        return f"{m}:{s:02d}"


def main():
    root = tk.Tk()
    KaraokeApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
