"""Stream URL cache, background prefetching, and deadlock-safe single-VLC loader."""

import os
import threading
import time

import ktv_settings as cfg
from ktv.media import extract_stream


class StreamMixin:
    """Handles stream extraction caching, queue prefetching, and VLC media loading."""

    def _get_stream(self, url: str):
        """Return (video_url, audio_url, title), cached for STREAM_CACHE_TTL_S."""
        if url and not url.startswith("http") and os.path.isfile(url):
            title = os.path.splitext(os.path.basename(url))[0]
            return url, None, title
        hit = self._stream_cache.get(url)
        if hit and time.time() - hit[0] < cfg.STREAM_CACHE_TTL_S:
            return hit[1]
        video_url, audio_url, title = extract_stream(url)
        result = (video_url, audio_url, title)
        self._stream_cache[url] = (time.time(), result)
        return result

    def _forget_stream(self, url: str):
        self._stream_cache.pop(url, None)

    def _prefetch(self, url: str):
        if not url or not url.startswith("http"):
            return
        hit = self._stream_cache.get(url)
        if hit and time.time() - hit[0] < cfg.STREAM_CACHE_TTL_S:
            return
        if url in self._prefetching:
            return
        self._prefetching.add(url)

        def work():
            try:
                self._get_stream(url)
            except Exception:
                pass
            finally:
                self._prefetching.discard(url)

        threading.Thread(target=work, daemon=True).start()

    def _prefetch_queue_next(self):
        """Pre-resolve the next queued song's stream URL to minimize transition delay."""
        if self.queue:
            self._prefetch(self.queue[0].get("url", ""))

    def _stop_player(self):
        """Stop the single VLC player off the UI thread to prevent Win32 HWND deadlocks."""
        self._media_active = False
        self._play_token += 1
        token = self._play_token
        self.log.info("Scheduling VLC stop (token=%d, mode=%s)", token, self.mode)

        def do_stop():
            if token != self._play_token:
                return
            self.player.stop()

        self._post_vlc(do_stop)

    def _load_media(
        self,
        video_url,
        audio_url=None,
        start=None,
        end=None,
        caching_ms: int | None = None,
    ):
        self._play_token += 1
        token = self._play_token
        self._media_active = False  # armed once VLC starts the new media

        self.root.update_idletasks()
        hwnd = self.video_surface.winfo_id()
        vol = self.volume_var.get()
        cache_ms = cfg.NETWORK_CACHING_MS if caching_ms is None else caching_ms
        self.video_surface.tkraise()
        self.caption_label.lift()
        self.log.info(
            "Scheduling VLC load (token=%d, mode=%s, start=%s, end=%s, split=%s, cache=%dms)",
            token,
            self.mode,
            start,
            end,
            bool(audio_url),
            cache_ms,
        )

        def do_load():
            if token != self._play_token:
                return
            # Stop active playback on worker thread (skip redundant stop if already ended/stopped)
            state = self.player.get_state()
            if state not in (
                self.vlc.State.NothingSpecial,
                self.vlc.State.Stopped,
                self.vlc.State.Ended,
            ):
                self.player.stop()
            if token != self._play_token:
                return
            media = self.vlc_instance.media_new(video_url)
            if video_url.startswith("http"):
                media.add_option(f":network-caching={cache_ms}")
                media.add_option(f":http-user-agent={cfg.VLC_USER_AGENT}")
            else:
                media.add_option(":file-caching=150")
            if audio_url:
                media.add_option(f":input-slave={audio_url}")
            if start:
                media.add_option(f":start-time={start:.1f}")
            if end:
                media.add_option(f":stop-time={end:.1f}")
            self.player.set_hwnd(hwnd)
            self.player.set_media(media)
            self.player.play()
            self.player.audio_set_mute(False)
            self.player.audio_set_volume(vol)
            self._ui(self._on_media_started, token)

        self._post_vlc(do_load)

    def _on_media_started(self, token: int):
        if token != self._play_token:
            return
        self._media_active = True
        self._assert_audio()
        self.root.after(
            600, lambda: self._assert_audio() if token == self._play_token else None
        )
        self.root.after(
            300,
            lambda: self.player.set_hwnd(self.video_surface.winfo_id())
            if token == self._play_token
            else None,
        )

    def _assert_audio(self):
        self.player.audio_set_mute(False)
        self.player.audio_set_volume(self.volume_var.get())
