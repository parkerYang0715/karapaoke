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
        if text:
            self._set_caption(text)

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
            self._next_bgm()
        elif self.mode == "gap":
            if self.gap_timer:
                self.root.after_cancel(self.gap_timer)
                self.gap_timer = None
            self._stop_player()
            self.transition_active = False
            self.gap_playing = False
            self._bgm_loaded = False
            self.bgm_active = False
            self._set_caption("")
            self._play_next()
        elif self.mode == "song":
            self._stop_player()
            self.is_playing = False
            self.current_song = None
            self._begin_song_transition()

    def _on_volume_change(self, val):
        vol = int(float(val))
        self.player.audio_set_volume(vol)
        self.player.audio_set_mute(False)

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
