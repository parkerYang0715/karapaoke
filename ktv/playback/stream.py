"""Stream URL cache, background prefetching, and single-VLC media loading."""

import threading
import time

import ktv_settings as cfg
from ktv.media import extract_stream


class StreamMixin:
    """Handles stream extraction caching, queue prefetching, and VLC media loading."""

    def _get_stream(self, url: str):
        """Return (video_url, audio_url, title), cached for STREAM_CACHE_TTL_S."""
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
        if not url:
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
        """Stop the single VLC player while ignoring any trailing end/error events."""
        self._media_active = False
        self._play_token += 1
        self.player.stop()

    def _load_media(self, video_url, audio_url=None, start=None, end=None):
        self._play_token += 1
        token = self._play_token
        self._media_active = True

        media = self.vlc_instance.media_new(video_url)
        media.add_option(f":network-caching={cfg.NETWORK_CACHING_MS}")
        media.add_option(f":http-user-agent={cfg.VLC_USER_AGENT}")
        if audio_url:
            media.add_option(f":input-slave={audio_url}")
        if start:
            media.add_option(f":start-time={start:.1f}")
        if end:
            media.add_option(f":stop-time={end:.1f}")

        self.root.update_idletasks()
        self.player.set_hwnd(self.video_surface.winfo_id())
        self.video_surface.tkraise()
        self.caption_label.lift()
        self.player.set_media(media)
        self.player.play()
        # Volume/mute set before play() are dropped (no audio output yet).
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
