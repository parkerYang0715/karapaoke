"""User UI actions: YouTube search, queue management, and favorites commands."""

import threading
import tkinter as tk

import ktv_settings as cfg
from ktv.media import fetch_url_info, is_youtube_url, search_youtube
from ktv_settings import clean_title


class ActionsMixin:
    """Handles Search, Queue, and Favorites button/double-click actions."""

    # ── Search ──────────────────────────────────────────────────────────

    def _on_search(self):
        query = self.search_var.get().strip()
        if not query:
            return

        self.search_btn.config(state=tk.DISABLED)

        if is_youtube_url(query):
            self.status_var.set("Loading YouTube URL...")

            def do_url():
                try:
                    song = fetch_url_info(query)
                    self.root.after(0, lambda: self._on_url_loaded(song))
                except Exception as exc:
                    self.root.after(0, lambda: self._search_error(str(exc)))

            threading.Thread(target=do_url, daemon=True).start()
            return

        self.status_var.set(f"Searching for '{query} karaoke'...")

        def do_search():
            try:
                results = search_youtube(query)
                self.root.after(0, lambda: self._show_search_results(results))
            except Exception as exc:
                self.root.after(0, lambda: self._search_error(str(exc)))
        threading.Thread(target=do_search, daemon=True).start()

    def _on_url_loaded(self, song: dict):
        self._show_search_results([song])
        self.search_var.set("")
        self._enqueue(song)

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
            # saves BGM position and hands the single player to the song.
            self._play_next()
        else:
            self._prefetch_queue_next()
            self._refresh_gap_caption()

    def _enqueue_front(self, song: dict):
        """Insert a song at the very front of the queue (插播)."""
        song = dict(song)
        song["title"] = clean_title(song.get("title", "Unknown"))
        self._song_ordered = True
        self.queue.insert(0, song)
        self._refresh_queue_view()
        self._status(f"⚡ Inserted next: {song['title']}")
        if self.mode == "bg":
            self._play_next()
        else:
            self._prefetch_queue_next()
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
            self._prefetch_queue_next()  # head may have changed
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
            self._prefetch_queue_next()  # head may have changed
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
            self._prefetch_queue_next()  # head may have changed
            children = self.queue_tree.get_children()
            if children:
                self.queue_tree.selection_set(children[idx + 1])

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
