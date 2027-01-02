"""Synced romanized lyrics overlay mixin for KaraokeApp."""

import bisect
import threading

from ktv.lyrics.romanize import fetch_synced_lyrics


class LyricsMixin:
    """Fetches, syncs, and renders romanized lyrics over the playing song."""

    def _load_song_lyrics(self, song: dict):
        """Fetch synced lyrics off the UI thread for the currently playing song."""
        url = song.get("url", "")
        if self._lyrics_song_url == url:
            if self._lyrics_lines:
                self._start_lyrics_loop()
            return
        self._lyrics_song_url = url
        self._lyrics_lines = []
        self._lyrics_times = []
        self._hide_lyrics()

        title = song.get("title", "")
        duration = song.get("duration")

        def work():
            lines = fetch_synced_lyrics(title, duration)
            self._ui(self._on_lyrics_loaded, song, lines)

        threading.Thread(target=work, daemon=True).start()

    def _on_lyrics_loaded(self, song: dict, lines: list[tuple[float, str, str]]):
        if self.current_song is not song or self.mode != "song":
            return
        self._lyrics_lines = lines
        self._lyrics_times = [t for t, _, _ in lines]
        if lines:
            self._start_lyrics_loop()
        else:
            self._hide_lyrics()

    def _start_lyrics_loop(self):
        self._stop_lyrics_loop()
        if self.mode == "song" and self._lyrics_lines:
            self._update_lyrics_tick()

    def _stop_lyrics_loop(self):
        if getattr(self, "_lyrics_timer", None):
            self.root.after_cancel(self._lyrics_timer)
            self._lyrics_timer = None

    def _clear_lyrics(self):
        self._stop_lyrics_loop()
        self._lyrics_song_url = None
        self._lyrics_lines = []
        self._lyrics_times = []
        self._hide_lyrics()

    def _hide_lyrics(self):
        if hasattr(self, "lyrics_label"):
            self.lyrics_label.config(text="")
            self.lyrics_label.place_forget()

    def _update_lyrics_tick(self):
        self._lyrics_timer = None
        if self.mode != "song" or not self._lyrics_lines:
            self._hide_lyrics()
            return

        if not self.lyrics_enabled:
            self._hide_lyrics()
        else:
            pos_ms = self.player.get_time()
            if pos_ms and pos_ms >= 0:
                now_s = (pos_ms / 1000.0) + self.lyrics_offset_s
                idx = bisect.bisect_right(self._lyrics_times, now_s) - 1
                if 0 <= idx < len(self._lyrics_lines):
                    _t, orig, roma = self._lyrics_lines[idx]
                    display = f"{roma}\n{orig}" if roma else orig
                    if hasattr(self, "lyrics_label"):
                        self.lyrics_label.config(text=display)
                        self.lyrics_label.place(relx=0.5, rely=0.95, anchor="s")
                        self.lyrics_label.lift()
                else:
                    self._hide_lyrics()

        self._lyrics_timer = self.root.after(200, self._update_lyrics_tick)

    def _toggle_lyrics(self):
        self.lyrics_enabled = not self.lyrics_enabled
        if hasattr(self, "lyrics_toggle_btn"):
            self.lyrics_toggle_btn.config(
                text="🔤 拼音: 開" if self.lyrics_enabled else "🔤 拼音: 關"
            )
        if self.lyrics_enabled and self.mode == "song" and self._lyrics_lines:
            self._start_lyrics_loop()
        elif not self.lyrics_enabled:
            self._hide_lyrics()

    def _adjust_lyrics_offset(self, delta_s: float):
        if delta_s == 0:
            self.lyrics_offset_s = 0.0
        else:
            self.lyrics_offset_s = round(
                max(-15.0, min(15.0, self.lyrics_offset_s + delta_s)), 1
            )
        if hasattr(self, "lyrics_offset_var"):
            sign = "+" if self.lyrics_offset_s > 0 else ""
            self.lyrics_offset_var.set(f"{sign}{self.lyrics_offset_s:.1f}s")
        self._status(f"Lyrics sync offset: {self.lyrics_offset_s:+.1f}s")
