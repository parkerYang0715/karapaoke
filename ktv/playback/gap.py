"""Inter-song gap clip URL prefetch, single-player playback, and BGM fallback."""

import random
import struct
import threading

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

    def _prepare_gap_clip(self):
        """Prefetch gap clip stream URL & random start offset (no second VLC player)."""
        if getattr(self, "_gap_prepare_failures", 0) >= 3:
            return  # give up; transition falls back to BGM
        if self.mode != "song":
            return  # only prepare while a queued song is playing
        if self.gap_preload and self.gap_preload.get("ready"):
            return
        section = random.choice(cfg.GAP_SECTIONS) if cfg.GAP_SECTIONS else None
        if not section:
            return
        length = section.get("random_length", cfg.GAP_SECONDS)
        source = section["source"]

        def work():  # network off UI thread
            try:
                if source.startswith("http"):
                    video_url, audio_url, _t = self._get_stream(source)
                    dur_cache = getattr(self, "_gap_durations", None)
                    if dur_cache is None:
                        dur_cache = {}
                        self._gap_durations = dur_cache
                    duration = dur_cache.get(source)
                    if duration is None:
                        duration = video_duration(source) or 60
                        dur_cache[source] = duration
                else:
                    video_url = source
                    audio_url = None
                    dur_cache = getattr(self, "_gap_durations", None)
                    if dur_cache is None:
                        dur_cache = {}
                        self._gap_durations = dur_cache
                    duration = dur_cache.get(source)
                    if duration is None:
                        duration = _local_mp4_duration(source)
                        dur_cache[source] = duration
            except Exception:
                self._gap_prepare_failures = getattr(self, "_gap_prepare_failures", 0) + 1
                self._forget_stream(source)
                return

            if duration > 0:
                lo = cfg.GAP_RANDOM_SKIP_START
                hi = max(lo, duration - cfg.GAP_RANDOM_SKIP_END - length)
                start = random.uniform(lo, hi) if hi > lo else 0
            else:
                start = 0

            def ok():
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
        self._start_gap_clip()

    def _start_gap_clip(self):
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
            self._load_media(
                pre["video_url"],
                pre["audio_url"],
                start=start or None,
                end=end,
                caching_ms=cfg.GAP_NETWORK_CACHING_MS,
            )
            self.gap_playing = True
            token = self._play_token
            # Let VLC's :stop-time + MediaPlayerEndReached finish after the
            # full 10s of actual playback; keep a generous safety timeout only
            # in case EndReached never fires (accounts for remote open/seek).
            self.gap_timer = self.root.after(
                int((length + 8.0) * 1000),
                self._finish_song_transition,
            )
            self.root.after(4000, lambda: self._gap_check(token))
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
        self.gap_playing = False
        self.transition_active = True
        if self.gap_timer:
            self.root.after_cancel(self.gap_timer)
            self.gap_timer = None
        self._stop_player()
        self.bgm_active = False
        self._bgm_resume()  # BGM plays SONG_TRANSITION_MS, same caption
        self._show_over_bgm(self._bgm_overlay_text or "")
        self.gap_timer = self.root.after(
            cfg.SONG_TRANSITION_MS, self._finish_song_transition
        )

    def _gap_audio_failed(self):
        for sec in cfg.GAP_SECTIONS:
            self._forget_stream(sec["source"])  # never retry same URL
        if self.mode == "gap":
            self._status("Gap clip failed — BGM transition fallback")
            self._transition_bgm_fallback()

    def _gap_watch_end(self, token: int | None = None):
        if token is not None and token != self._play_token:
            return
        if self.mode == "gap" and self.gap_playing:
            self._finish_song_transition()

    _on_gap_end = _gap_watch_end

    def _finish_song_transition(self):
        if self.mode != "gap":
            return
        self.transition_active = False
        self.gap_playing = False
        if self.gap_timer:
            self.root.after_cancel(self.gap_timer)
            self.gap_timer = None
        self._bgm_suspend()  # save BGM spot if BGM fallback filled in
        self._stop_player()
        self._set_bgm_overlay(None)
        self._set_caption("")
        self._play_next()
