"""Keyboard shortcuts, playback controls, surface, captions, and UI marshalling."""

import ktv_settings as cfg


class ControlsMixin:
    """Handles key bindings, fullscreen, playback controls, and surface/caption helpers."""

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

    def _bind_surfaces(self):
        self.root.update_idletasks()
        self.player.set_hwnd(self.video_surface.winfo_id())

    def _rebind_hwnd(self):
        self.root.after(100, self._bind_surfaces)

    def _set_caption(self, text: str):
        if hasattr(self, "caption_label"):
            self.caption_label.config(text=text)
            if text:
                self.caption_label.lift()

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
        # Clearing the overlay must clear the label too, or the
        # 下一首 transition caption stays over the playing song.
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
        self.video_surface.tkraise()
        self._set_caption(text)

    def _show_song_video(self):
        self.video_surface.tkraise()
        self.caption_label.lift()

    def _show_bgm_video(self):
        self.video_surface.tkraise()
        self.caption_label.lift()

    def _idle_caption(self) -> str:
        return cfg.NO_SONG_MESSAGE if self._song_ordered else cfg.START_MESSAGE

    # ── Playback controls ─────────────────────────────────────────────

    def _toggle_pause(self):
        if self.mode == "song" and self.song_state == "loading":
            return  # nothing to pause yet (player may hold BGM/last song)
        state = self.player.get_state()
        if state == self.vlc.State.Playing:
            self.player.pause()
            self.pause_btn.config(text="▶ Resume")
            self.status_var.set("Paused")
        elif state == self.vlc.State.Paused:
            self.player.play()
            self.pause_btn.config(text="⏸ Pause")
            self.status_var.set("Playing")

    def _skip(self):
        if self.mode == "bg":
            self._next_bgm()  # no-op before the playlist loads
        elif self.mode == "gap":
            # Cancel/invalidate every timer of this gap attempt, not
            # just the safety timer, before the next phase starts.
            self._gap_end_attempt()
            was_gap_playing = self.gap_playing
            self.transition_active = False
            self.gap_playing = False
            if was_gap_playing:
                self._stop_player()
                self._bgm_loaded = False
                self.bgm_active = False
                self._set_bgm_overlay(None)
            # else BGM fallback/wait holds the player: keep it
            # running through the next song's load (no dead air).
            self._play_next()
        elif self.mode == "song":
            skipped = self.current_song
            vlc_started = self._song_vlc_started
            self._end_song_attempt()
            if vlc_started:
                self._stop_player()
            # else BGM is filling the extraction; keep it for the gap.
            self.current_song = None
            if skipped and skipped.get("url"):
                self._release_cached_song(skipped["url"])
            self._begin_song_transition()

    def _on_volume_change(self, val):
        vol = int(float(val))
        self._muted = False
        self.player.audio_set_volume(vol)
        self.player.audio_set_mute(False)
        if hasattr(self, "volume_pct_var"):
            self.volume_pct_var.set(f"{vol}%")
        if hasattr(self, "mute_btn"):
            self.mute_btn.config(text="🔇" if vol == 0 else "🔊")

    def _toggle_mute(self):
        muted = not getattr(self, "_muted", False)
        self._muted = muted
        self.player.audio_set_mute(muted)
        if not muted:
            self.player.audio_set_volume(self.volume_var.get())
        if hasattr(self, "mute_btn"):
            self.mute_btn.config(text="🔇" if muted else "🔊")

    def _update_pitch_ui(self):
        if hasattr(self, "pitch_var"):
            sign = "+" if self.pitch_shift > 0 else ""
            self.pitch_var.set(f"{sign}{self.pitch_shift}")

    def _schedule_pitch_reload(self):
        timer = getattr(self, "_pitch_timer", None)
        if timer:
            self.root.after_cancel(timer)
        sign = "+" if self.pitch_shift > 0 else ""
        self._status(f"Key: {sign}{self.pitch_shift} semitones")
        # Debounce rapid +/- clicks (400ms) so VLC only reloads once.
        self._pitch_timer = self.root.after(400, self._apply_pitch_reload)

    def _change_pitch(self, delta: int):
        new_pitch = max(-6, min(6, self.pitch_shift + delta))
        if new_pitch == self.pitch_shift:
            return
        self.pitch_shift = new_pitch
        self._update_pitch_ui()
        self._schedule_pitch_reload()

    def _reset_pitch(self):
        if self.pitch_shift == 0:
            return
        self.pitch_shift = 0
        self._update_pitch_ui()
        self._schedule_pitch_reload()

    def _apply_pitch_reload(self):
        self._pitch_timer = None
        if (
            self.mode != "song"
            or not self.current_song
            or not self._current_song_media
        ):
            return
        song = self.current_song
        stream_url, audio_url = self._current_song_media
        pos_ms = self.player.get_time()
        pos_s = (pos_ms / 1000.0) if (pos_ms and pos_ms > 0) else (song.get("_resume_pos_s") or 0.0)
        attempt = self._begin_song_attempt(song, cfg.SONG_START_TIMEOUT_S)
        self._start_vlc_playback(
            stream_url,
            song,
            audio_url,
            start=pos_s if pos_s > 0.5 else None,
            attempt=attempt,
        )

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
