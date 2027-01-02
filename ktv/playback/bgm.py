"""Background music (BGM) shuffle-bag, saved-position resume, and error recovery."""

import os
import random
import threading
import tkinter as tk

import ktv_settings as cfg
from ktv.media import playlist_tracks
from ktv_settings import clean_title


class BgmMixin:
    """Manages background music playlist, shuffle-bag, saved-spot resume, and retries."""

    def _build_local_singles(self, seen: set[str] | None = None) -> list[dict]:
        seen = set(seen or ())
        singles = [{"title": "背景音樂", "url": u} for u in cfg.BGM_SINGLES]
        singles += [e for e in self.favorites + self.history if e.get("url")]
        out = []
        n = 0
        for e in singles:
            if e["url"] not in seen:
                seen.add(e["url"])
                n += 1
                out.append({**e, "label": f"S{n}"})
        return out

    def _resolve_local_media(self, path: str) -> str | None:
        if not path:
            return None
        if os.path.isabs(path):
            return path if os.path.isfile(path) else None
        base_dir = os.path.dirname(self._data_path())
        full = os.path.join(base_dir, path)
        return full if os.path.isfile(full) else None

    def _startup_bgm(self):
        """Start BGM immediately from local startup video (or local singles) while playlist loads."""
        local_pool = self._build_local_singles()
        startup_path = self._resolve_local_media(getattr(cfg, "STARTUP_BGM_VIDEO", ""))
        if startup_path:
            startup_track = {
                "label": "LOCAL",
                "url": startup_path,
                "title": os.path.splitext(os.path.basename(startup_path))[0],
            }
            self._bgm_list = local_pool or [startup_track]
            self._bgm_bag = []
            self._bgm_track = startup_track
            if local_pool:
                self._bgm_upcoming = self._pick_bgm()
                self._prefetch(self._bgm_upcoming["url"])
            if self._bgm_wanted:
                self._bgm_resume()
        elif local_pool:
            self._bgm_list = local_pool
            self._bgm_bag = []
            if self._bgm_wanted:
                self._bgm_resume()
        self._load_bgm_list()

    def _load_bgm_list(self):
        """Fetch the playlist (L1, L2, ...) in background; retried."""
        def work():
            try:
                tracks = playlist_tracks(cfg.BGM_LIST_URL, cfg.BGM_LIST_LIMIT)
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
        # Merge playlist tracks (L1..Ln) with local singles (S1..Sm).
        pool = list(tracks) + self._build_local_singles({t["url"] for t in tracks})
        self._bgm_list = pool
        self._bgm_bag = []
        if self._bgm_wanted and not self.bgm_active:
            self._bgm_resume()

    def _pick_bgm(self) -> dict:
        """Next background song: random order, every song once before repeats."""
        if not self._bgm_bag:
            self._bgm_bag = random.sample(self._bgm_list, len(self._bgm_list))
            last = self._bgm_track
            if len(self._bgm_bag) > 1 and last and self._bgm_bag[-1]["url"] == last["url"]:
                self._bgm_bag[0], self._bgm_bag[-1] = self._bgm_bag[-1], self._bgm_bag[0]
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
        """BGM owns the screen: no queued song loading/playing and no transition."""
        return self.bgm_active and self.current_song is None and not self._transition_active()

    def _transition_active(self) -> bool:
        return self.transition_active

    def _bgm_resume(self):
        """Start or resume background music from its saved position."""
        if self.bgm_active:
            return
        if not self._bgm_list:
            self._bgm_wanted = True  # starts when playlist arrives
            return
        self._bgm_wanted = False
        self.bgm_active = True
        self._bgm_failures = 0
        self._bgm_loaded = False
        start = None
        track = self._current_bgm()
        if self._bgm_saved and self._bgm_saved[0] == track["url"]:
            start = self._bgm_saved[1]
        self._play_bgm_track(start)

    def _bgm_suspend(self):
        """Save current BGM playback position before yielding the single player."""
        self._bgm_wanted = False
        if not self.bgm_active:
            return
        if self._bgm_loaded:
            pos_ms = self.player.get_time()
            if pos_ms and pos_ms > 0:
                self._bgm_saved = (self._current_bgm()["url"], pos_ms / 1000.0)
        self.bgm_active = False
        self._bgm_loaded = False

    _pause_background = _bgm_suspend

    def _next_bgm(self):
        if not self._bgm_list:
            return  # playlist still loading (e.g. N pressed at startup)
        self._bgm_loaded = False
        self._bgm_saved = None
        self._advance_bgm()
        if self.bgm_active:
            self._play_bgm_track()

    def _play_bgm_track(
        self, start: float | None = None, expected_token: int | None = None
    ):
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
                self._ui(
                    self._start_bgm_playback,
                    token,
                    track,
                    video_url,
                    audio_url,
                    title,
                    start,
                )
            except Exception as exc:
                self._ui(self._bgm_error, token, str(exc))
        threading.Thread(target=extract, daemon=True).start()

    def _start_bgm_playback(
        self,
        token: int,
        track: dict,
        video_url: str,
        audio_url: str | None,
        title: str,
        start: float | None,
    ):
        if token != self._bgm_token or not self.bgm_active:
            return  # superseded, or a song started meanwhile
        self._bgm_loaded = True
        self.root.after(5000, lambda: self._bgm_confirm_playing(token))
        self._bgm_title = f"[{track.get('label', 'BGM')}] {clean_title(title)}"

        def on_result(result):
            if result == -1 and token == self._bgm_token and self.bgm_active:
                self._bgm_loaded = False
                self._bgm_error(token, "VLC could not start playback")

        self._load_media(video_url, audio_url, start, track.get("end"),
                         on_result=on_result)
        if self._bgm_in_foreground():
            self._show_bgm_foreground()
        else:
            if self._bgm_overlay_text:
                self._show_over_bgm(self._bgm_overlay_text)
            if self.current_song is None:
                self.now_playing_var.set(f"🎵 BGM: {self._bgm_title}")

    def _bgm_confirm_playing(self, token: int):
        if (
            token == self._bgm_token
            and self._bgm_loaded
            and self.bgm_active
            and self.player.get_state() == self.vlc.State.Playing
        ):
            self._bgm_failures = 0
            track = self._current_bgm()
            track.pop("_retried", None)

    def _show_bgm_foreground(self):
        self._set_bgm_overlay(self._idle_caption())
        self._show_bgm_video()
        self.now_playing_var.set(f"🎵 BGM: {self._bgm_title}")
        self.pause_btn.config(
            text="▶ Resume" if self.player.get_state() == self.vlc.State.Paused
            else "⏸ Pause"
        )
        self.pause_btn.config(state=tk.NORMAL)
        self.skip_btn.config(state=tk.NORMAL)
        self.fav_btn.config(state=tk.DISABLED)
        self._status("Background music — add a song to the queue to start singing!")

    def _on_bgm_end(self):
        if self._bgm_loaded and self.bgm_active:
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
            track["_retried"] = True
            self._bgm_track = track
            start = (
                self._bgm_saved[1]
                if self._bgm_saved and self._bgm_saved[0] == track["url"]
                else None
            )
            delay = min(cfg.BGM_RETRY_MS * 2 ** self._bgm_failures, 8000)
            self.root.after(delay, lambda: self._play_bgm_track(start, token))
            return
        if self._bgm_failures >= cfg.BGM_MAX_FAILURES:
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
