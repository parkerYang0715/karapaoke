"""Stream URL cache, background song pre-download, and deadlock-safe single-VLC loader."""

import hashlib
import os
import threading
import time

import ktv_settings as cfg
from ktv.media import download_song, extract_stream


class StreamMixin:
    """Stream extraction caching, local song pre-download, and VLC media loading.

    Cache rules (from main): one expiry check serves every path, an
    expired entry never blocks a prefetch, concurrent callers share
    one extraction, and forgetting a URL bumps its generation so an
    extraction already in flight cannot repopulate the cache with
    the invalidated link when it finishes.
    """

    def _fresh_stream(self, url: str):
        """Cached (video_url, audio_url, title) if still fresh."""
        with self._stream_lock:
            hit = self._stream_cache.get(url)
            if hit and time.time() - hit[0] < cfg.STREAM_CACHE_TTL_S:
                return hit[1]
        return None

    def _stream_ready(self, url: str) -> bool:
        if url and not url.startswith("http"):
            return os.path.isfile(url)  # local file: nothing to resolve
        cached = self._file_cache.get(url)
        if cached and os.path.isfile(cached):
            return True
        return self._fresh_stream(url) is not None

    def _get_stream(self, url: str):
        """Return (video_url, audio_url, title), cached for STREAM_CACHE_TTL_S."""
        if url and not url.startswith("http") and os.path.isfile(url):
            title = os.path.splitext(os.path.basename(url))[0]
            return url, None, title
        for _ in range(3):  # re-loop only if invalidated while waiting
            fresh = self._fresh_stream(url)
            if fresh is not None:
                return fresh
            with self._stream_lock:
                gen = self._stream_gen.get(url, 0)
                entry = self._stream_inflight.get(url)
                if entry is None:
                    entry = {"gen": gen, "event": threading.Event(),
                             "result": None, "error": None}
                    self._stream_inflight[url] = entry
                    self._stream_failed.pop(url, None)
                    leader = True
                else:
                    leader = False
            if not leader:
                entry["event"].wait()
                with self._stream_lock:
                    invalidated = self._stream_gen.get(url, 0) != entry["gen"]
                if invalidated:
                    continue  # link was forgotten: fetch a fresh one
                if entry["error"] is not None:
                    raise entry["error"]
                return entry["result"]
            try:
                result = extract_stream(url)
            except Exception as exc:
                with self._stream_lock:
                    if self._stream_inflight.get(url) is entry:
                        del self._stream_inflight[url]
                    if self._stream_gen.get(url, 0) == gen:
                        self._stream_failed[url] = time.time()
                    entry["error"] = exc
                    entry["event"].set()
                raise
            with self._stream_lock:
                if self._stream_inflight.get(url) is entry:
                    del self._stream_inflight[url]
                if self._stream_gen.get(url, 0) == gen:
                    self._stream_cache[url] = (time.time(), result)
                    self._stream_failed.pop(url, None)
                # else: forgotten mid-flight — result is dropped,
                # waiters see the generation change and re-fetch.
                entry["result"] = result
                entry["event"].set()
            if self._stream_gen.get(url, 0) != gen:
                continue
            return result
        raise RuntimeError(f"stream link kept being invalidated: {url}")

    def _get_song_source(self, url: str):
        """Return pre-downloaded local file if ready, otherwise fall back to streaming."""
        cached_path = self._file_cache.get(url)
        if cached_path and os.path.isfile(cached_path):
            self.log.info("Song cache HIT -> playing local file: %s", os.path.basename(cached_path))
            title = os.path.splitext(os.path.basename(cached_path))[0]
            return cached_path, None, title
        return self._get_stream(url)

    def _forget_stream(self, url: str):
        with self._stream_lock:
            self._stream_cache.pop(url, None)
            self._stream_failed.pop(url, None)
            self._stream_gen[url] = self._stream_gen.get(url, 0) + 1
            # Orphan any in-flight extraction: it may finish, but its
            # generation no longer matches, so it cannot re-cache.
            self._stream_inflight.pop(url, None)
        self._release_cached_song(url)

    def _prefetch(self, url: str):
        if not url or not url.startswith("http"):
            return
        if self._stream_ready(url):
            return  # expired entries fall through and re-fetch
        with self._stream_lock:
            if url in self._stream_inflight:
                return  # already resolving

        def work():
            try:
                self._get_stream(url)
            except Exception:
                pass  # recorded in _stream_failed by _get_stream

        threading.Thread(target=work, daemon=True).start()

    def _predownload_song(self, url: str):
        """Download a queued YouTube song into the temp cache dir in the background."""
        if not url or not url.startswith("http"):
            return
        cached = self._file_cache.get(url)
        if cached and os.path.isfile(cached):
            return
        failed_set = getattr(self, "_download_failed", None)
        if failed_set is None:
            failed_set = set()
            self._download_failed = failed_set
        if url in failed_set:
            self._prefetch(url)  # fall back to stream prefetch if download failed once
            return
        if url in self._downloading:
            return
        self._downloading.add(url)
        file_stem = "song_" + hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]

        def work():
            try:
                path = download_song(url, self._cache_dir, file_stem)
                self._file_cache[url] = path
            except Exception as exc:
                self.log.warning("Pre-download failed (falling back to stream): %s", exc)
                failed_set.add(url)
                self._prefetch(url)
            finally:
                self._downloading.discard(url)

        threading.Thread(target=work, daemon=True).start()

    def _prefetch_queue_next(self):
        """Pre-download the next queued song to disk for instant, stutter-free transitions."""
        if self.queue:
            self._predownload_song(self.queue[0].get("url", ""))

    def _release_cached_song(self, url: str):
        """Queue a finished song's temp file for deletion once VLC releases its handle."""
        if any(s.get("url") == url for s in self.queue):
            return  # keep cached file if the same song is still queued
        path = self._file_cache.pop(url, None)
        if path and path not in self._pending_delete:
            self._pending_delete.append(path)
        self._cleanup_pending_files()

    def _cleanup_pending_files(self):
        remaining = []
        for path in self._pending_delete:
            if not os.path.exists(path):
                continue
            try:
                os.remove(path)
                self.log.info("Deleted temp song cache: %s", os.path.basename(path))
            except OSError:
                remaining.append(path)  # still locked by VLC; retry on next media switch
        self._pending_delete = remaining

    _prefetch_next_song = _prefetch_queue_next

    def _stop_player(self):
        """Stop the single VLC player off the UI thread (Win32 HWND deadlock)."""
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
        on_result=None,
        pitch_shift: int = 0,
    ) -> int:
        """Queue stop/load/play on the VLC worker; returns the play token.

        on_result(result) runs on the UI thread with VLC play()'s
        return (0 = started, -1 = refused), only if this load is
        still the current one — callers fail over on -1.
        """
        self._play_token += 1
        token = self._play_token
        self._media_active = False  # armed once VLC starts the new media

        self.root.update_idletasks()
        hwnd = self.video_surface.winfo_id()
        vol = self.volume_var.get()
        cache_ms = cfg.NETWORK_CACHING_MS if caching_ms is None else caching_ms
        is_http = video_url.startswith("http")
        self.video_surface.tkraise()
        self.caption_label.lift()
        if hasattr(self, "lyrics_label") and self.lyrics_label.cget("text"):
            self.lyrics_label.lift()
        self.log.info(
            "Scheduling VLC load (token=%d, mode=%s, start=%s, end=%s, local=%s, split=%s, cache=%dms, pitch=%+d)",
            token,
            self.mode,
            start,
            end,
            not is_http,
            bool(audio_url),
            cache_ms if is_http else 150,
            pitch_shift,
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
            if is_http:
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
            if pitch_shift:
                media.add_option(":audio-filter=scaletempo_pitch")
                media.add_option(f":pitch-shift={pitch_shift:.1f}")
            self.player.set_hwnd(hwnd)
            self.player.set_media(media)
            result = self.player.play()  # 0 = started, -1 = VLC refused
            self.player.audio_set_mute(False)
            self.player.audio_set_volume(vol)
            self._ui(self._on_media_started, token, result, on_result)

        self._post_vlc(do_load)
        return token

    def _on_media_started(self, token: int, result=0, on_result=None):
        if token != self._play_token:
            return
        if result == -1:
            self._media_active = False
            if on_result is not None:
                on_result(result)
            return
        self._media_active = True
        self._assert_audio()
        self._cleanup_pending_files()
        self.root.after(
            600, lambda: self._assert_audio() if token == self._play_token else None
        )
        self.root.after(
            300,
            lambda: self.player.set_hwnd(self.video_surface.winfo_id())
            if token == self._play_token
            else None,
        )
        if on_result is not None:
            on_result(result)

    def _assert_audio(self):
        self.player.audio_set_mute(False)
        self.player.audio_set_volume(self.volume_var.get())
