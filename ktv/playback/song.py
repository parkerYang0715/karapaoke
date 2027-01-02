"""Queued song playback, loading deadlines, 2s health watchdog, retries.

A song is "loading" from extraction until VLC confirms Playing
(health check), under a deadline per phase; only then is it
"playing" (is_playing). Each attempt has an ID: extraction
completions and VLC events from a skipped/superseded attempt are
ignored. Resume positions are recorded per song while it plays —
never read back from a player that may still hold the previous
song (or the BGM filling the load, on the single player).
"""

import threading
import tkinter as tk

import ktv_settings as cfg


class SongMixin:
    """Manages playing queued songs, monitoring playback health, and error recovery."""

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
        self._stop_lyrics_loop()
        self._hide_lyrics()
        if getattr(self, "_pitch_timer", None):
            self.root.after_cancel(self._pitch_timer)
            self._pitch_timer = None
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
        self._prefetch_queue_next()

    def _play_next(self):
        if not self.queue:
            self._end_song_attempt()
            self._clear_lyrics()
            self._current_song_media = None
            self.pitch_shift = 0
            self._update_pitch_ui()
            self.mode = "bg"
            self.current_song = None
            self.transition_active = False
            self.gap_playing = False
            self._set_bgm_overlay(self._idle_caption())
            self._bgm_resume()  # resume from saved spot + 沒歌啦
            return
        song = self.queue.pop(0)
        self._refresh_queue_view()
        self.pitch_shift = 0
        self._update_pitch_ui()
        self._adjust_lyrics_offset(0)
        self._clear_lyrics()
        self._current_song_media = None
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
            # BGM fills the load on the single player (no dead air);
            # it is suspended exactly where it is on VLC start.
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
                video_url, audio_url, _title = self._get_song_source(song["url"])
                self._ui(self._start_vlc_playback, video_url, song,
                         audio_url, start, attempt)
            except Exception as exc:
                self._ui(self._playback_error, song, str(exc), attempt)

        threading.Thread(target=work, daemon=True).start()

    def _start_vlc_playback(
        self,
        stream_url: str,
        song: dict,
        audio_url: str | None = None,
        start: float | None = None,
        attempt: int | None = None,
    ):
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
        self._bgm_suspend()  # save BGM timestamp before taking over the player
        self._set_bgm_overlay(None)
        self._show_song_video()

        def on_result(result):
            if result == -1 and attempt == self._song_attempt \
                    and self.current_song is song:
                self._playback_error(
                    song, "VLC could not start playback", attempt)

        self._current_song_media = (stream_url, audio_url)
        token = self._load_media(
            stream_url,
            audio_url,
            start=start,
            on_result=on_result,
            pitch_shift=self.pitch_shift,
        )
        self._schedule_song_health(song, attempt, token)
        self._load_song_lyrics(song)
        self._prefetch_queue_next()  # resolve next while this plays
        self.now_playing_var.set(f"Loading: {song['title']}")
        self.pause_btn.config(text="⏸ Pause")
        for btn in (self.pause_btn, self.skip_btn, self.fav_btn):
            btn.config(state=tk.NORMAL)
        self._status(f"Loading: {song['title']}")

    def _schedule_song_health(self, song: dict, attempt: int, token: int):
        if self._song_health_timer:
            self.root.after_cancel(self._song_health_timer)
        song["_health_pos"] = -1
        song["_health_stall"] = 0
        song["_health_no_audio"] = 0
        song["_health_age"] = 0
        song["_audio_stat"] = None
        song["_audio_stall"] = 0
        self._song_health_timer = self.root.after(
            2000, lambda: self._song_health_check(song, attempt, token))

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
            stats = self.vlc.MediaStats()
            if media.get_stats(stats) in (0, -1, False):
                return None
            count = getattr(stats, "decoded_audio", None)
            if count is None:
                count = getattr(stats, "played_abuffers", None)
            return count
        except Exception:
            return None

    def _song_health_check(self, song: dict, attempt: int, token: int):
        """Every 2s: song started, still audible and advancing?

        Split video+input-slave audio streams can lose the audio
        slave midway (403/expiry) while video keeps playing. Detect
        mute/volume drift, missing audio track, a stalled position,
        or decoded-audio frames stopping, and reload a fresh stream
        at the current spot. Before Playing is confirmed this only
        watches for the start (the deadline handles a stuck load).
        The play token guards the async worker load: until this
        attempt's media is the player's, state/position may still
        be the BGM/previous song's and must not confirm the song.
        """
        self._song_health_timer = None
        if self.current_song is not song or self.mode != "song" \
                or attempt != self._song_attempt or self._song_reloading \
                or self.song_state not in ("loading", "playing"):
            return
        if token != self._play_token or not self._media_active:
            # Worker has not started this media yet (or a newer load
            # superseded it); deadline still guards a stuck load.
            if token == self._play_token:
                self._song_health_timer = self.root.after(
                    2000,
                    lambda: self._song_health_check(song, attempt, token))
            return
        state = self.player.get_state()
        pos = self.player.get_time()
        if state in (self.vlc.State.Playing, self.vlc.State.Paused):
            self._confirm_song_playing(song, attempt)
            if pos and pos > 0:
                song["_resume_pos_s"] = pos / 1000.0
        if state == self.vlc.State.Paused:
            self._song_health_timer = self.root.after(
                2000, lambda: self._song_health_check(song, attempt, token))
            return  # user paused: not a failure
        song["_health_age"] = song.get("_health_age", 0) + 1
        # Re-assert slider volume/mute if anything drifted it.
        if self.player.audio_get_mute() \
                or self.player.audio_get_volume() != self.volume_var.get():
            self._assert_audio()
        prev_pos = song.get("_health_pos", -1)
        stalled = state == self.vlc.State.Playing and pos >= 0 \
            and pos <= prev_pos
        song["_health_stall"] = song.get("_health_stall", 0) + 1 if stalled else 0
        song["_health_pos"] = pos
        no_audio = self.song_state == "playing" \
            and song["_health_age"] >= 3 \
            and state in (self.vlc.State.Playing, self.vlc.State.Buffering) \
            and self.player.audio_get_track() == -1
        song["_health_no_audio"] = \
            song.get("_health_no_audio", 0) + 1 if no_audio else 0
        # Near the end of a song (silent outro / end card), split audio tracks
        # often finish a few seconds before the video track. Never treat that
        # as mid-song audio loss or reload the final few seconds in a loop.
        length_ms = self.player.get_length() or 0
        dur_s = float(song.get("duration") or 0)
        total_ms = length_ms if length_ms > 0 else int(dur_s * 1000)
        near_end = total_ms > 0 and pos >= max(0, total_ms - 25000)

        # Audio decoding stalled while video/position advance.
        audio_stalled = False
        if not near_end and self.song_state == "playing" and state == self.vlc.State.Playing \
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
        if not near_end and (
            song["_health_no_audio"] >= 2
            or song["_health_stall"] >= 3
            or song["_audio_stall"] >= 3
        ):
            resume = song.get("_resume_pos_s") or max(pos, 0) / 1000.0
            self._reload_song_audio(song, resume, attempt)
            return
        self._song_health_timer = self.root.after(
            2000, lambda: self._song_health_check(song, attempt, token))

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
        vlc_started = self._song_vlc_started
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
        if vlc_started:
            # A stuck Opening must not start later. If extraction
            # failed instead, the single player may hold BGM filling
            # the load — leave it running through the retry.
            self._stop_player()
        self._forget_stream(song["url"])
        self.log.warning(
            "Playback error for '%s': %s (retries=%d/%d)",
            song.get("title", ""),
            msg,
            song.get("_retries", 0),
            cfg.SONG_RETRIES,
        )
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

    def _on_song_error(self, song: dict, attempt: int):
        if song is not None and self.current_song is song \
                and attempt == self._song_attempt:
            self._playback_error(song, "playback failed", attempt)

    def _on_song_end(self, song: dict, attempt: int):
        if song is not None and self.current_song is song \
                and attempt == self._song_attempt:
            finished = self.current_song
            self._end_song_attempt()
            self.current_song = None
            if finished and finished.get("url"):
                self._release_cached_song(finished["url"])
            self._begin_song_transition()
