"""Karaoke Player V1.0 — Desktop karaoke with YouTube search, VLC playback, history & favorites."""

import ctypes
import json
import os
import platform
import struct
import sys
import threading
import tkinter as tk
from datetime import datetime
from tkinter import ttk, messagebox


def _setup_vlc_path():
    """Locate VLC and handle 32-bit Python / 64-bit VLC mismatch."""
    python_bits = struct.calcsize("P") * 8  # 32 or 64

    # Common VLC install locations on Windows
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


vlc_path = _setup_vlc_path()

try:
    import vlc
except (FileNotFoundError, OSError) as exc:
    python_bits = struct.calcsize("P") * 8
    msg = (
        f"Could not load VLC.\n\n"
        f"Your Python is {python_bits}-bit but VLC may be a different architecture.\n"
        f"Please install the {python_bits}-bit version of VLC, or install "
        f"{'64' if python_bits == 32 else '32'}-bit Python to match your VLC.\n\n"
        f"VLC download: https://www.videolan.org/vlc/\n\n"
        f"Error: {exc}"
    )
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror("VLC Not Found", msg)
    sys.exit(1)

import yt_dlp

HISTORY_MAX = 100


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

        # Persistent data
        self.history: list[dict] = []
        self.favorites: list[dict] = []
        self._load_data()

        # VLC
        self.vlc_instance = vlc.Instance("--no-xlib")
        self.player = self.vlc_instance.media_player_new()

        events = self.player.event_manager()
        events.event_attach(vlc.EventType.MediaPlayerEndReached, self._on_song_end)

        self._build_ui()
        self._bind_keys()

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
        except (json.JSONDecodeError, OSError):
            self.history = []
            self.favorites = []

    def _save_data(self):
        path = self._data_path()
        data = {"history": self.history, "favorites": self.favorites}
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def _add_to_history(self, song: dict):
        entry = {
            "title": song.get("title", "Unknown"),
            "url": song.get("url", ""),
            "duration": song.get("duration"),
            "channel": song.get("channel", ""),
            "played_at": datetime.now().isoformat(timespec="seconds"),
        }
        self.history.insert(0, entry)
        self.history = self.history[:HISTORY_MAX]
        self._save_data()
        self._refresh_history_view()

    def _add_to_favorites(self, song: dict):
        if self._is_favorite(song.get("url", "")):
            return
        entry = {
            "title": song.get("title", "Unknown"),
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
        # Video frame
        self.video_frame = ttk.Frame(parent, relief=tk.SUNKEN, borderwidth=2)
        self.video_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.idle_label = tk.Label(
            self.video_frame,
            text="🎤 Search for a song and add it to the queue to start!",
            font=("Segoe UI", 16),
            bg="black",
            fg="white",
        )
        self.idle_label.place(relx=0.5, rely=0.5, anchor=tk.CENTER)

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
        self.root.bind("<space>", lambda e: self._toggle_pause() if self.is_playing or self.player.get_state() == vlc.State.Paused else None)
        self.root.bind("n", lambda e: self._skip())
        self.root.bind("N", lambda e: self._skip())
        self.root.bind("f", lambda e: self._favorite_current())
        self.root.bind("F", lambda e: self._favorite_current())

    # ── Search ──────────────────────────────────────────────────────────

    def _on_search(self):
        query = self.search_var.get().strip()
        if not query:
            return

        self.search_btn.config(state=tk.DISABLED)
        self.status_var.set(f"Searching for '{query} karaoke'...")

        def do_search():
            search_query = f"ytsearch10:{query} karaoke"
            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                "extract_flat": True,
                "skip_download": True,
            }
            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(search_query, download=False)
                    entries = info.get("entries", []) if info else []
                results = []
                for e in entries:
                    if e:
                        results.append({
                            "title": e.get("title", "Unknown"),
                            "url": e.get("url") or e.get("webpage_url") or f"https://www.youtube.com/watch?v={e.get('id', '')}",
                            "duration": e.get("duration"),
                            "channel": e.get("channel") or e.get("uploader") or "",
                        })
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
        self.queue.append(song)
        self._refresh_queue_view()
        self.status_var.set(f"Added: {song['title']}")
        if not self.is_playing and self.current_song is None:
            self._play_next()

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

    # ── Playback ────────────────────────────────────────────────────────

    def _play_next(self):
        if not self.queue:
            self.is_playing = False
            self.current_song = None
            self.now_playing_var.set("Nothing playing")
            self.pause_btn.config(state=tk.DISABLED)
            self.skip_btn.config(state=tk.DISABLED)
            self.fav_btn.config(state=tk.DISABLED)
            self.idle_label.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
            self.status_var.set("Queue empty — add more songs!")
            return

        song = self.queue.pop(0)
        self._refresh_queue_view()
        self.current_song = song
        self.now_playing_var.set(f"Loading: {song['title']}")
        self.status_var.set(f"Extracting stream URL for: {song['title']}")

        def extract_and_play():
            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                "format": "bestvideo[height<=720]+bestaudio/best[height<=720]/best",
                "skip_download": True,
            }
            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(song["url"], download=False)
                    video_url = None
                    audio_url = None

                    formats = info.get("requested_formats")
                    if formats and len(formats) >= 2:
                        video_url = formats[0].get("url")
                        audio_url = formats[1].get("url")
                    elif formats and len(formats) == 1:
                        video_url = formats[0].get("url")
                    else:
                        video_url = info.get("url")

                    if not video_url:
                        raise RuntimeError("Could not extract stream URL")
                self.root.after(0, lambda: self._start_vlc_playback(video_url, song, audio_url))
            except Exception as exc:
                self.root.after(0, lambda: self._playback_error(song, str(exc)))

        threading.Thread(target=extract_and_play, daemon=True).start()

    def _start_vlc_playback(self, stream_url: str, song: dict, audio_url: str | None = None):
        self.idle_label.place_forget()

        media = self.vlc_instance.media_new(stream_url)
        if audio_url:
            media.add_option(f":input-slave={audio_url}")
        self.player.set_media(media)
        handle = self.video_frame.winfo_id()
        self.player.set_hwnd(handle)

        self.player.audio_set_volume(self.volume_var.get())
        self.player.play()

        self.is_playing = True
        self.current_song = song
        self.now_playing_var.set(f"♪ {song['title']}")
        self.pause_btn.config(state=tk.NORMAL, text="⏸ Pause")
        self.skip_btn.config(state=tk.NORMAL)
        self.fav_btn.config(state=tk.NORMAL)
        self.status_var.set(f"Now playing: {song['title']}")

        # Record in history
        self._add_to_history(song)

    def _playback_error(self, song: dict, msg: str):
        self.status_var.set(f"Error playing '{song['title']}': {msg}")
        self.current_song = None
        self.is_playing = False
        self.root.after(500, self._play_next)

    def _on_song_end(self, event):
        self.root.after(0, self._on_song_end_main)

    def _on_song_end_main(self):
        self.is_playing = False
        self.current_song = None
        self._play_next()

    # ── Controls ────────────────────────────────────────────────────────

    def _toggle_pause(self):
        state = self.player.get_state()
        if state == vlc.State.Playing:
            self.player.pause()
            self.pause_btn.config(text="▶ Resume")
            self.status_var.set("Paused")
        elif state == vlc.State.Paused:
            self.player.pause()
            self.pause_btn.config(text="⏸ Pause")
            self.status_var.set(f"Now playing: {self.current_song['title']}" if self.current_song else "Playing")

    def _skip(self):
        if self.current_song is None and not self.queue:
            return
        self.player.stop()
        self.is_playing = False
        self.current_song = None
        self._play_next()

    def _on_volume_change(self, val):
        vol = int(float(val))
        self.player.audio_set_volume(vol)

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
