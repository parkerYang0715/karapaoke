"""Queued song playback, 2-second audio/stall health watchdog, and retry logic."""

import threading
import tkinter as tk

import ktv_settings as cfg


class SongMixin:
    """Manages playing queued songs, monitoring playback health, and error recovery."""

    def _play_next(self):
        if not self.queue:
            self.mode = "bg"
            self.is_playing = False
            self.current_song = None
            self.transition_active = False
            self.gap_playing = False
            self._set_bgm_overlay(self._idle_caption())
            self._bgm_resume()  # resume from saved spot + 沒歌啦
            return
        song = self.queue.pop(0)
        self._refresh_queue_view()
        self.mode = "song"
        self.current_song = song
        self._set_caption("")
        self.now_playing_var.set(f"Loading: {song['title']}")
        self._load_song(song)
        self._prefetch_queue_next()  # pre-resolve the following song in queue

    def _load_song(self, song: dict, start: float | None = None):
        def work():
            try:
                video_url, audio_url, _title = self._get_stream(song["url"])
                self._ui(self._start_vlc_playback, video_url, song, audio_url, start)
            except Exception as exc:
                self._ui(self._playback_error, song, str(exc))
        threading.Thread(target=work, daemon=True).start()

    def _start_vlc_playback(
        self,
        stream_url: str,
        song: dict,
        audio_url: str | None = None,
        start: float | None = None,
    ):
        if self.current_song is not song:
            return
        self._song_reloading = False
        self.idle_label.place_forget()
        self._bgm_suspend()  # save BGM timestamp before taking over the player
        self._set_bgm_overlay(None)
        self._show_song_video()
        self._load_media(stream_url, audio_url, start=start)
        self._schedule_song_health(song)
        self.is_playing = True
        self.now_playing_var.set(f"♪ {song['title']}")
        self.pause_btn.config(text="⏸ Pause")
        for btn in (self.pause_btn, self.skip_btn, self.fav_btn):
            btn.config(state=tk.NORMAL)
        self._status(f"Now playing: {song['title']}")
        if not start:  # fresh song, not an audio-loss reload
            self._add_to_history(song)
            self._gap_prepare_failures = 0
            self._prepare_gap_clip()
            self._prefetch_queue_next()

    def _schedule_song_health(self, song: dict):
        if self._song_health_timer:
            self.root.after_cancel(self._song_health_timer)
        song["_health_pos"] = -1
        song["_health_stall"] = 0
        song["_health_no_audio"] = 0
        song["_health_age"] = 0
        self._song_health_timer = self.root.after(
            2000, lambda: self._song_health_check(song)
        )

    def _song_health_check(self, song: dict):
        """Every 2s: song still audible and advancing?

        Split video+input-slave audio streams can lose the audio
        slave midway (403/expiry) while video keeps playing. Detect
        mute/volume drift, missing audio track, or a stalled
        position, and reload a fresh stream at the current spot.
        """
        self._song_health_timer = None
        if (
            self.current_song is not song
            or self.mode != "song"
            or not self.is_playing
            or self._song_reloading
        ):
            return
        state = self.player.get_state()
        if state == self.vlc.State.Paused:
            self._song_health_timer = self.root.after(
                2000, lambda: self._song_health_check(song)
            )
            return  # user paused: not a failure
        song["_health_age"] = song.get("_health_age", 0) + 1
        # Re-assert slider volume/mute if anything drifted it.
        if (
            self.player.audio_get_mute()
            or self.player.audio_get_volume() != self.volume_var.get()
        ):
            self._assert_audio()
        pos = self.player.get_time()
        stalled = (
            state == self.vlc.State.Playing
            and pos >= 0
            and pos <= song.get("_health_pos", -1)
        )
        song["_health_stall"] = song.get("_health_stall", 0) + 1 if stalled else 0
        song["_health_pos"] = pos
        no_audio = (
            song["_health_age"] >= 3
            and state in (self.vlc.State.Playing, self.vlc.State.Buffering)
            and self.player.audio_get_track() == -1
        )
        song["_health_no_audio"] = song.get("_health_no_audio", 0) + 1 if no_audio else 0
        if song["_health_no_audio"] >= 2 or song["_health_stall"] >= 3:
            self._reload_song_audio(song, max(pos, 0) / 1000.0)
            return
        self._song_health_timer = self.root.after(
            2000, lambda: self._song_health_check(song)
        )

    def _reload_song_audio(self, song: dict, pos_s: float):
        """Fresh stream, resume at pos_s; max 2 reloads per song."""
        if song.get("_audio_reloads", 0) >= 2:
            self._status("Song audio lost again — skipping")
            self._playback_error(song, "audio lost")
            return
        song["_audio_reloads"] = song.get("_audio_reloads", 0) + 1
        self._song_reloading = True
        self._forget_stream(song["url"])  # never reuse the dead link
        self._status(f"Song audio lost — reloading at {int(pos_s)}s...")

        def work():
            try:
                video_url, audio_url, _t = self._get_stream(song["url"])
                self._ui(self._start_vlc_playback, video_url, song, audio_url, pos_s)
            except Exception as exc:
                self._song_reloading = False
                self._ui(self._playback_error, song, str(exc))

        threading.Thread(target=work, daemon=True).start()

    def _playback_error(self, song: dict, msg: str):
        if self.current_song is not song:
            return
        self._forget_stream(song["url"])
        if song.get("_retries", 0) < cfg.SONG_RETRIES:
            song["_retries"] = song.get("_retries", 0) + 1
            self.is_playing = False
            self._status(f"Retrying '{song['title']}'...")
            pos_s = max(self.player.get_time(), 0) / 1000.0
            resume = pos_s if pos_s > 5 else None  # don't restart midway
            self.root.after(
                cfg.SONG_RETRY_DELAY_MS * 2 ** (song["_retries"] - 1),
                lambda: self._load_song(song, resume) if self.current_song is song else None,
            )
            return
        self._status(f"Error playing '{song['title']}': {msg}")
        self.is_playing = False
        self.current_song = None
        self._begin_song_transition()

    def _on_song_error(self):
        if self.is_playing and self.current_song:
            self._playback_error(self.current_song, "playback failed")

    def _on_song_end(self):
        if self.is_playing:
            self.is_playing = False
            self.current_song = None
            self._begin_song_transition()
