"""Inter-song gap clip prefetch, single-player playback, and BGM fallback.

Every gap phase (clip, BGM fallback, waiting for the next song) is
one attempt. Starting a phase cancels the previous phase's timers;
leaving the gap invalidates the attempt, so a callback already
queued by a skipped/finished clip is ignored instead of advancing
a later gap.
"""

import random
import struct
import threading
import time

import ktv_settings as cfg
from ktv.media import video_duration


def _local_mp4_duration(path: str) -> float:
    """Read duration in seconds from an MP4 file's moov/mvhd box (0 if unavailable)."""
    try:
        with open(path, "rb") as f:
            data = f.read()
        idx = data.find(b"mvhd")
        if idx < 0 or idx + 24 > len(data):
            return 0.0
        version = data[idx + 4]
        if version == 0 and idx + 24 <= len(data):
            timescale, duration = struct.unpack(">II", data[idx + 16:idx + 24])
        elif version == 1 and idx + 36 <= len(data):
            timescale, duration = struct.unpack(">IQ", data[idx + 24:idx + 36])
        else:
            return 0.0
        return float(duration) / float(timescale) if timescale else 0.0
    except OSError:
        return 0.0


class GapMixin:
    """Manages inter-song gap clip transitions on the single VLC player."""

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

    def _prepare_gap_clip(self):
        """Prefetch gap clip stream URL & random start offset (no second VLC player)."""
        if getattr(self, "_gap_prepare_failures", 0) >= 3:
            return  # give up; transition falls back to BGM
        if self.mode != "song":
            return  # only prepare while a queued song is playing
        if self.gap_preload and self.gap_preload.get("ready"):
            return
        if getattr(self, "_gap_preparing", False):
            return
        section = random.choice(cfg.GAP_SECTIONS) if cfg.GAP_SECTIONS else None
        if not section:
            return  # e.g. local assets/ not present: BGM fallback
        self._gap_preparing = True
        length = section.get("random_length", cfg.GAP_SECONDS)
        source = section["source"]

        def work():  # network off UI thread
            try:
                if source.startswith("http"):
                    video_url, audio_url, _t = self._get_stream(source)
                    duration = self._gap_durations.get(source)
                    if duration is None:
                        duration = video_duration(source) or 60
                        self._gap_durations[source] = duration
                else:
                    video_url = source
                    audio_url = None
                    duration = self._gap_durations.get(source)
                    if duration is None:
                        duration = _local_mp4_duration(source)
                        self._gap_durations[source] = duration
            except Exception:
                self._gap_prepare_failures = getattr(self, "_gap_prepare_failures", 0) + 1
                self._forget_stream(source)
                self._ui(lambda: setattr(self, "_gap_preparing", False))
                return

            if duration > 0:
                lo = cfg.GAP_RANDOM_SKIP_START
                hi = max(lo, duration - cfg.GAP_RANDOM_SKIP_END - length)
                start = random.uniform(lo, hi) if hi > lo else 0
            else:
                start = 0

            def ok():
                self._gap_preparing = False
                if self.mode != "song":
                    return
                self.gap_preload = {
                    "video_url": video_url,
                    "audio_url": audio_url,
                    "start": start,
                    "length": length,
                    "ready": True,
                }

            self._ui(ok)

        threading.Thread(target=work, daemon=True).start()

    _preload_gap_clip = _prepare_gap_clip

    def _begin_song_transition(self):
        if not self.queue:
            self._play_next()  # no transition; resumes BGM + 沒歌啦
            return
        self.transition_active = True
        self._prefetch_queue_next()
        self._start_gap_clip()

    def _start_gap_clip(self):
        attempt = self._gap_begin_attempt()
        self.mode = "gap"
        self._bgm_suspend()
        self._prefetch_queue_next()  # pre-resolve next song during the 10s gap
        nxt = self.queue[0]["title"] if self.queue else ""
        self._set_bgm_overlay(f"{cfg.NEXT_SONG_PREFIX}{nxt}")
        self.now_playing_var.set(f"{cfg.NEXT_SONG_PREFIX}{nxt}")

        pre, self.gap_preload = self.gap_preload, None
        if pre and pre.get("ready"):
            length = pre.get("length", cfg.GAP_SECONDS)
            start = pre.get("start") or 0
            end = start + length if length else None

            def on_result(result):
                if result == -1 and attempt == self._gap_attempt \
                        and self.mode == "gap":
                    self._transition_bgm_fallback()

            self._load_media(
                pre["video_url"],
                pre["audio_url"],
                start=start or None,
                end=end,
                caching_ms=cfg.GAP_NETWORK_CACHING_MS,
                on_result=on_result,
            )
            self.gap_playing = True
            token = self._play_token
            # Let VLC's :stop-time + MediaPlayerEndReached finish after the
            # full 10s of actual playback; keep a generous safety timeout only
            # in case EndReached never fires (accounts for remote open/seek).
            self.gap_timer = self._gap_after(
                attempt, int((length + 8.0) * 1000),
                self._finish_song_transition)
            self._gap_after(attempt, 4000, lambda: self._gap_check(token))
        else:
            self._transition_bgm_fallback()

    def _gap_check(self, token: int):
        """Fallback to BGM only if the gap clip truly failed/stalled after opening."""
        if self.mode == "gap" and self.gap_playing and token == self._play_token:
            state = self.player.get_state()
            vol = self.player.audio_get_volume()
            # On a single player, cold-opening & seeking a remote YouTube clip
            # can still be in Opening/Buffering; vol == -1 means audio output
            # has not initialized yet, not that it is muted.
            alive = state in (
                self.vlc.State.Opening,
                self.vlc.State.Buffering,
                self.vlc.State.Playing,
            )
            muted_while_playing = state == self.vlc.State.Playing and vol == 0
            if not alive or muted_while_playing:
                self.log.warning(
                    "Gap check fallback (token=%d, state=%s, vol=%s)",
                    token,
                    state,
                    vol,
                )
                self._transition_bgm_fallback()

    def _transition_bgm_fallback(self):
        attempt = self._gap_begin_attempt()  # clip timers die here
        self.mode = "gap"
        self.gap_playing = False
        self.transition_active = True
        self._stop_player()
        self.bgm_active = False
        self._bgm_resume()  # BGM plays SONG_TRANSITION_MS, same caption
        self._show_over_bgm(self._bgm_overlay_text or "")
        self.gap_timer = self._gap_after(
            attempt, cfg.SONG_TRANSITION_MS, self._finish_song_transition)

    def _gap_audio_failed(self, attempt: int | None = None):
        for sec in cfg.GAP_SECTIONS:
            self._forget_stream(sec["source"])  # never retry same URL
        if self.mode == "gap" and attempt in (None, self._gap_attempt) \
                and self.gap_playing:
            self._status("Gap clip failed — BGM transition fallback")
            self._transition_bgm_fallback()

    def _gap_watch_end(self, attempt: int | None = None):
        if attempt is not None and attempt != self._gap_attempt:
            return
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
        was_gap_playing = self.gap_playing
        self.gap_playing = False
        if was_gap_playing:
            self._stop_player()
        if self.queue and self._stream_ready(self.queue[0]["url"]):
            self._bgm_suspend()  # in case BGM filled in
            self._set_bgm_overlay(None)
            self._set_caption("")
        # else BGM keeps playing through the load (or into idle);
        # _play_next shows it under the caption and
        # _start_vlc_playback suspends it.
        self._play_next()

    def _gap_wait_for_next(self):
        attempt = self._gap_begin_attempt()
        self.gap_playing = False
        self.transition_active = True
        nxt = self.queue[0]
        self._gap_wait_url = nxt["url"]
        self._gap_wait_deadline = time.monotonic() + cfg.NEXT_SONG_WAIT_S
        self._set_bgm_overlay(f"{cfg.NEXT_SONG_PREFIX}{nxt['title']}")
        self.now_playing_var.set(f"{cfg.NEXT_SONG_PREFIX}{nxt['title']}")
        self._prefetch_queue_next()
        if not self.bgm_active:
            # Gap clip held the player; hand it to BGM for the wait.
            self._stop_player()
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
            self._prefetch_queue_next()
        with self._stream_lock:
            failed = head["url"] in self._stream_failed
            pending = (head["url"] in self._stream_inflight) \
                or (head["url"] in self._downloading)
        if self._stream_ready(head["url"]) or (failed and not pending) \
                or time.monotonic() >= self._gap_wait_deadline:
            # Ready, or give up waiting: the normal load path (with
            # BGM still running) retries and reports any error.
            self._finish_song_transition(force=True)
            return
        if not pending:
            self._prefetch_queue_next()
        self._gap_after(attempt, 500, lambda: self._gap_wait_poll(attempt))
