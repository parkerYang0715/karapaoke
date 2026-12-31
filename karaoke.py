"""Karaoke Player — Tkinter app.

Settings live in ktv_settings.py (edit there to change BGM/gap/timings);
YouTube + VLC helpers live in ktv_media.py.
"""

import json
import os
import random
import sys
import threading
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
        self.is_playing = False
        self.current_song: dict | None = None
        self.mode = "bg"  # bg | song | gap
        self.ever_ordered = False
        self.bg_turn = "playlist"  # alternates playlist <-> single
        self.bg_current: dict | None = None
        self.playlist_cache: list[dict] = []
        self.gap_preload: dict | None = None
        self.gap_timer = None
        self.song_retries = 0
        # Transition/BGM state (design): only one player audible.
        self.transition_active = False
        self.gap_playing = False
        self.bgm_active = True
        self._bgm_saved_ms = 0
        self._gap_health_timer = None
        self.fullscreen = False

        # Persistent data
        self.history: list[dict] = []
        self.favorites: list[dict] = []
        self._load_data()

        # VLC: ONE shared instance, three media players (song/bg/gap).
        # Separate instances each opened their own video window.
        self.vlc_instance = vlc.Instance(*cfg.VLC_OPTIONS)
        self.player = self.vlc_instance.media_player_new()
        self.bg_player = self.vlc_instance.media_player_new()
        self.bg_instance = self.vlc_instance
        # Gap clip: own VLC instance starting at volume 0 (own audio
        # output), so a preloaded clip can never be heard before the
        # transition actually starts it at slider volume.
        self.gap_instance = vlc.Instance(*cfg.VLC_OPTIONS, "--volume=0")
        self.gap_player = self.gap_instance.media_player_new()

        self.player.event_manager().event_attach(
            vlc.EventType.MediaPlayerEndReached, self._on_song_end)
        self.player.event_manager().event_attach(
            vlc.EventType.MediaPlayerEncounteredError, self._on_song_error)
        self.bg_player.event_manager().event_attach(
            vlc.EventType.MediaPlayerEndReached, self._on_bg_end)
        self.gap_player.event_manager().event_attach(
            vlc.EventType.MediaPlayerEncounteredError, self._on_gap_error)

        self._build_ui()
        self._bind_keys()
        # Realize/map the video frame, then bind every player to it BEFORE
        # any play() — otherwise VLC opens a separate top-level window.
        self.root.update_idletasks()
        self.root.update()
        self._bind_surfaces()
        self._set_caption(cfg.CAPTION_BEFORE_FIRST)
        self.root.after(500, self._start_background)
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
            self.video_frame, text="", font=("Segoe UI", cfg.CAPTION_FONT_SIZE, "bold"),
            bg="black", fg="yellow")
        self.caption_label.place(relx=0.5, rely=cfg.CAPTION_RELY, anchor=tk.CENTER)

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
                id(self.bg_player): self.bgm_surface,
                id(self.gap_player): self.gap_surface}[id(player)]

    def _bind_surfaces(self):
        self.root.update_idletasks()
        for player in (self.player, self.bg_player, self.gap_player):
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
        self.ever_ordered = True
        self.queue.append(song)
        self._refresh_queue_view()
        self.status_var.set(f"Added: {song['title']}")
        if self.mode == "bg":
            # Queued song only pauses background music (exact spot kept).
            self._pause_background()
            self._play_next()
        elif self.mode == "gap" and self.queue:
            self._set_caption(f"{cfg.CAPTION_NEXT_PREFIX}{self.queue[0]['title']}")

    def _remove_from_queue(self):
        sel = self.queue_tree.selection()
        if not sel:
            return
        idx = self.queue_tree.index(sel[0])
        if idx < len(self.queue):
            removed = self.queue.pop(idx)
            self._refresh_queue_view()
            self.status_var.set(f"Removed: {removed['title']}")

    def _move_up(self):
        sel = self.queue_tree.selection()
        if not sel:
            return
        idx = self.queue_tree.index(sel[0])
        if idx > 0:
            self.queue[idx], self.queue[idx - 1] = self.queue[idx - 1], self.queue[idx]
            self._refresh_queue_view()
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

    # ── Stream extraction (fresh link every play, H.264 preferred) ─────

    def _extract_stream(self, url: str, on_ok, on_err):
        """Re-extract a fresh stream URL each time; never cache URLs."""
        def work():
            try:
                video_url, audio_url, info = ktv_media.extract_stream(url)
                self.root.after(0, lambda: on_ok(video_url, audio_url, info))
            except Exception as exc:
                self.root.after(0, lambda: on_err(str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def _play_on(self, player, instance, video_url, audio_url=None, start_ms=None):
        media = instance.media_new(video_url)
        media.add_option(f":network-caching={cfg.BUFFER_SECONDS * 1000}")
        media.add_option(f":http-user-agent={cfg.VLC_USER_AGENT}")
        if audio_url:
            media.add_option(f":input-slave={audio_url}")
        if start_ms:
            media.add_option(f":start-time={start_ms / 1000:.1f}")
        self.root.update_idletasks()
        player.set_hwnd(self._surface_for(player).winfo_id())
        self._raise_surface(player)
        player.set_media(media)
        player.play()
        # Volume/mute set before playback starts are silently dropped
        # (no audio output yet) — set after play() and re-assert shortly.
        self._assert_audio(player)
        self.root.after(600, lambda: self._assert_audio(player))
        self.root.after(300, lambda: player.set_hwnd(self._surface_for(player).winfo_id()))

    def _assert_audio(self, player):
        if player is self.gap_player and self.mode != "gap":
            return  # gap preload stays muted until it actually plays
        player.audio_set_mute(False)
        player.audio_set_volume(self.volume_var.get())

    # ── Background music ────────────────────────────────────────────────
    # Alternates turns: one random song from cfg.BGM_LIST_URL, then one
    # random "single" from favorites+history (falls back to the playlist
    # when that pool is empty), and so on.

    def _start_background(self):
        if self.mode != "bg":
            return
        turn, self.bg_turn = self.bg_turn, ("single" if self.bg_turn == "playlist" else "playlist")
        if turn == "single":
            pool, seen = [], set()
            for url in cfg.BGM_SINGLES:
                pool.append({"title": "背景音樂", "url": url})
                seen.add(url)
            for e in self.favorites + self.history:
                if e.get("url") and e["url"] not in seen:
                    seen.add(e["url"]); pool.append(e)
            if pool:
                self._play_background(random.choice(pool))
                return
        self._play_background_from_playlist()

    def _play_background_from_playlist(self):
        def pick(entries):
            if entries and self.mode == "bg":
                self._play_background(random.choice(entries))
        if self.playlist_cache:
            pick(self.playlist_cache); return
        def work():
            try:
                entries = ktv_media.playlist_tracks(cfg.BGM_LIST_URL)
                self.playlist_cache = entries
                self.root.after(0, lambda: pick(entries))
            except Exception as exc:
                self.root.after(0, lambda: self.status_var.set(f"Background playlist error: {exc}"))
        threading.Thread(target=work, daemon=True).start()

    def _play_background(self, song: dict):
        if self.mode != "bg":
            return
        self.bg_current = song
        self.now_playing_var.set(f"🎵 背景音樂: {song['title']}")
        self._set_caption(cfg.CAPTION_BEFORE_FIRST if not self.ever_ordered else cfg.CAPTION_QUEUE_EMPTY)
        self._extract_stream(
            song["url"],
            lambda v, a, info: self.mode == "bg" and self._play_on(self.bg_player, self.bg_instance, v, a),
            lambda msg: self.root.after(1000, self._start_background))

    def _bgm_suspend(self):
        """Pause BGM (never stop); save position for exact-spot resume."""
        self.bgm_active = False
        try:
            self._bgm_saved_ms = max(0, self.bg_player.get_time())
        except Exception:
            pass
        if self.bg_player.get_state() == vlc.State.Playing:
            self.bg_player.pause()

    _pause_background = _bgm_suspend

    def _resume_background(self):
        self.mode = "bg"
        self.transition_active = False
        self.gap_playing = False
        self.bgm_active = True
        self.is_playing = False
        self.current_song = None
        self.now_playing_var.set(
            f"🎵 背景音樂: {self.bg_current['title']}" if self.bg_current else "Nothing playing")
        self._set_caption(cfg.CAPTION_BEFORE_FIRST if not self.ever_ordered else cfg.CAPTION_QUEUE_EMPTY)
        self.pause_btn.config(state=tk.NORMAL, text="⏸ Pause")
        self.skip_btn.config(state=tk.DISABLED)
        self.fav_btn.config(state=tk.DISABLED)
        if self.bg_player.get_state() == vlc.State.Paused:
            self.bg_player.set_hwnd(self.bgm_surface.winfo_id())
            self._raise_surface(self.bg_player)
            self.bg_player.play()  # resumes at the paused position
            self._assert_audio(self.bg_player)
        elif self.bg_player.get_state() not in (vlc.State.Playing, vlc.State.Opening, vlc.State.Buffering):
            self._start_background()

    def _on_bg_end(self, event):
        self.root.after(0, lambda: self.mode == "bg" and self._start_background())

    # ── Gap clip (between songs) ────────────────────────────────────────

    def _preload_gap_clip(self):
        """Silently preload a random 10s gap clip on its own player.

        Only while a queued song is playing — never at startup / idle,
        where only BGM may be audible.
        """
        if self.mode != "song":
            return
        if self.gap_preload and self.gap_preload.get("ready"):
            return
        def ok(video_url, audio_url, info):
            duration = info.get("duration") or 60
            start = random.uniform(0, max(0, duration - cfg.GAP_SECONDS - 1))
            self.gap_preload = {"video_url": video_url, "audio_url": audio_url,
                                "start_ms": int(start * 1000), "ready": True}
            # Buffer it muted/paused so it starts instantly later.
            media = self.gap_instance.media_new(video_url)
            media.add_option(f":network-caching={cfg.BUFFER_SECONDS * 1000}")
            media.add_option(f":http-user-agent={cfg.VLC_USER_AGENT}")
            media.add_option(f":start-time={start:.1f}")
            if audio_url:
                media.add_option(f":input-slave={audio_url}")
            if self.mode != "song":
                return  # song ended meanwhile; URLs kept, player untouched
            self.root.update_idletasks()
            self.gap_player.set_hwnd(self.gap_surface.winfo_id())
            self.gap_player.set_media(media)
            self.gap_player.audio_set_mute(True)
            self.gap_player.audio_set_volume(0)
            self.gap_player.play()
            # Mute/volume set around play() can be dropped before the
            # audio output exists — re-assert, then park it paused.
            self.gap_player.audio_set_mute(True)
            self.gap_player.audio_set_volume(0)
            self.root.after(300, self._silence_gap_preload)
            self.root.after(800, self._pause_gap_preload)
            self._schedule_gap_health()
        self._extract_stream(random.choice(cfg.GAP_CLIPS), ok, lambda msg: None)

    def _schedule_gap_health(self):
        if self._gap_health_timer:
            self.root.after_cancel(self._gap_health_timer)
        self._gap_health_timer = self.root.after(cfg.GAP_HEALTH_CHECK_MS, self._gap_health_check)

    def _gap_health_check(self):
        """Every 2s: if prepared clip dropped, re-prepare it."""
        self._gap_health_timer = None
        if self.mode == "gap":
            return
        if self.gap_preload and self.gap_preload.get("ready"):
            if self.gap_player.get_state() in (vlc.State.Error, vlc.State.Stopped, vlc.State.Ended):
                self.gap_preload = None
                if self.mode == "song":
                    self._preload_gap_clip()
                return
            self._silence_gap_preload()  # parked clip: never audible
            self._schedule_gap_health()

    def _silence_gap_preload(self):
        if self.mode != "gap":
            self.gap_player.audio_set_mute(True)
            self.gap_player.audio_set_volume(0)

    def _pause_gap_preload(self):
        self._silence_gap_preload()
        if self.mode != "gap" and self.gap_player.get_state() == vlc.State.Playing:
            self.gap_player.pause()

    def _begin_song_transition(self):
        """Between two queued songs only; last song -> straight BGM."""
        if not self.queue:
            self._resume_background()  # no transition, 沒歌啦
            return
        self.transition_active = True
        self._start_gap_clip()

    def _start_gap_clip(self):
        """Play the preloaded random 10s clip with 下一首 caption."""
        self.mode = "gap"
        self._bgm_suspend()  # only one player audible
        nxt = self.queue[0]["title"] if self.queue else ""
        self._set_caption(f"{cfg.CAPTION_NEXT_PREFIX}{nxt}")
        self.now_playing_var.set(f"{cfg.CAPTION_NEXT_PREFIX}{nxt}")
        pre = self.gap_preload
        self.gap_preload = None
        if pre and pre.get("ready"):
            self.gap_player.set_hwnd(self.gap_surface.winfo_id())
            self._raise_surface(self.gap_player)
            self.gap_player.audio_set_mute(False)
            self.gap_player.audio_set_volume(self.volume_var.get())
            if self.gap_player.get_state() == vlc.State.Paused:
                self.gap_player.play()
                self._assert_audio(self.gap_player)
                self.root.after(600, lambda: self._assert_audio(self.gap_player))
            else:
                self._play_on(self.gap_player, self.gap_instance,
                              pre["video_url"], pre["audio_url"], pre["start_ms"])
            self.gap_playing = True
            # Safety timer: clip length + 2.5s; watch-end ends it sooner.
            self.gap_timer = self.root.after(int((cfg.GAP_SECONDS + 2.5) * 1000),
                                             self._finish_song_transition)
            self.root.after(3000, self._gap_check)  # no sound in 3s -> fallback
        else:
            self._transition_bgm_fallback()
        # Next clip prepares while the next song plays (_start_vlc_playback).

    def _gap_check(self):
        if self.mode == "gap" and self.gap_playing:
            if self.gap_player.get_state() not in (vlc.State.Playing, vlc.State.Buffering) \
                    or self.gap_player.audio_get_volume() <= 0:
                self._transition_bgm_fallback()

    def _transition_bgm_fallback(self):
        """No clip / no sound: BGM fills SONG_TRANSITION_MS, same caption."""
        self.gap_playing = False
        self.bgm_active = True
        self.transition_active = True
        if self.gap_timer:
            self.root.after_cancel(self.gap_timer)
        self.gap_player.stop()
        self._raise_surface(self.bg_player)
        if self.bg_player.get_state() == vlc.State.Paused:
            self.bg_player.play()
            self._assert_audio(self.bg_player)
        self.gap_timer = self.root.after(cfg.SONG_TRANSITION_MS,
                                         self._finish_song_transition)

    def _on_gap_error(self, event):
        self.root.after(0, self._gap_audio_failed)

    def _gap_audio_failed(self):
        if self.mode == "gap":
            self.status_var.set("Gap clip failed — BGM transition fallback")
            self._transition_bgm_fallback()

    def _gap_watch_end(self):
        self._finish_song_transition()

    _on_gap_end = _gap_watch_end

    def _finish_song_transition(self):
        if self.mode != "gap":
            return
        self.transition_active = False
        self.gap_playing = False
        self.gap_player.stop()
        self._bgm_suspend()  # in case BGM filled in
        self._set_caption("")
        self._play_next()

    _end_gap_clip = _finish_song_transition

    # ── Queued songs ────────────────────────────────────────────────────

    def _play_next(self):
        if not self.queue:
            self._resume_background()
            return
        song = self.queue.pop(0)
        self._refresh_queue_view()
        self.mode = "song"
        self.current_song = song
        self.song_retries = 0
        # Transition/BGM state (design): only one player audible.
        self.transition_active = False
        self.gap_playing = False
        self.bgm_active = True
        self._bgm_saved_ms = 0
        self._gap_health_timer = None
        self._set_caption("")
        self.now_playing_var.set(f"Loading: {song['title']}")
        self._attempt_song(song)

    def _attempt_song(self, song: dict):
        self._extract_stream(
            song["url"],
            lambda v, a, info: self._start_vlc_playback(v, song, a),
            lambda msg: self._playback_error(song, msg))

    def _start_vlc_playback(self, stream_url: str, song: dict, audio_url: str | None = None):
        self.idle_label.place_forget()
        self._bgm_suspend()
        self._play_on(self.player, self.vlc_instance, stream_url, audio_url)
        self.is_playing = True
        self.current_song = song
        self.now_playing_var.set(f"♪ {song['title']}")
        self.pause_btn.config(state=tk.NORMAL, text="⏸ Pause")
        self.skip_btn.config(state=tk.NORMAL)
        self.fav_btn.config(state=tk.NORMAL)
        self.status_var.set(f"Now playing: {song['title']}")
        self._add_to_history(song)
        self._preload_gap_clip()

    def _playback_error(self, song: dict, msg: str):
        # Up to two retries with a fresh link before skipping.
        if self.song_retries < cfg.MAX_RETRIES:
            self.song_retries += 1
            self.status_var.set(f"Retry {self.song_retries}/{cfg.MAX_RETRIES}: {song['title']}")
            self.root.after(500, lambda: self._attempt_song(song))
            return
        self.status_var.set(f"Error playing '{song['title']}': {msg} — skipping")
        self.current_song = None
        self.is_playing = False
        self.root.after(500, self._after_song)

    def _on_song_error(self, event):
        self.root.after(0, lambda: self.current_song and
                        self._playback_error(self.current_song, "VLC playback error"))

    def _after_song(self):
        """Song finished/skipped/failed: gap clip if more queued, else bg."""
        self.is_playing = False
        self.current_song = None
        if self.queue:
            self._begin_song_transition()
        else:
            self._resume_background()  # last song: no transition

    def _on_song_end(self, event):
        self.root.after(0, self._after_song)

    # ── Controls ────────────────────────────────────────────────────────

    def _active_player(self):
        return {"song": self.player, "gap": self.gap_player}.get(self.mode, self.bg_player)

    def _toggle_pause(self):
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
        if self.mode == "gap":
            if self.gap_timer:
                self.root.after_cancel(self.gap_timer)
            self.gap_player.stop()
            self._pause_background()
            self._set_caption("")
            self._play_next()
        elif self.mode == "song":
            self.player.stop()
            self._after_song()

    def _on_volume_change(self, val):
        vol = int(float(val))
        for player in (self.player, self.bg_player):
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
