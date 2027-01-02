"""Embedded LAN HTTP server for mobile song ordering, remote cut, and QR popup."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import socket
import threading
import tkinter as tk
from tkinter import ttk
from urllib.parse import parse_qs, urlparse

import ktv_settings as cfg
from ktv.media import fetch_url_info, is_youtube_url, search_youtube
from ktv.remote.web_ui import MOBILE_HTML


def _detect_lan_ip() -> str:
    """Return this machine's primary LAN IPv4 address (fallback: 127.0.0.1)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


class RemoteServerMixin:
    """Runs an embedded LAN web server and provides a desktop QR Code popup."""

    def _start_remote_server(self):
        self._remote_server = None
        self._remote_url = ""
        if not getattr(cfg, "REMOTE_ENABLED", True):
            return

        app = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass  # keep console clean

            def _send_json(self, payload: dict, status: int = 200):
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _read_json(self) -> dict:
                length = int(self.headers.get("Content-Length", "0") or "0")
                raw = self.rfile.read(length) if length > 0 else b"{}"
                return json.loads(raw.decode("utf-8"))

            def do_GET(self):
                parsed = urlparse(self.path)
                if parsed.path in ("/", "/index.html"):
                    body = MOBILE_HTML.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return

                if parsed.path == "/api/state":
                    self._send_json(app._remote_get_state())
                    return

                if parsed.path == "/api/search":
                    q = (parse_qs(parsed.query).get("q") or [""])[0].strip()
                    if not q:
                        self._send_json({"results": [], "is_url": False})
                        return
                    try:
                        if is_youtube_url(q):
                            info = fetch_url_info(q)
                            self._send_json({"results": [info], "is_url": True})
                        else:
                            results = search_youtube(q)
                            self._send_json({"results": results, "is_url": False})
                    except Exception as exc:
                        self._send_json({"error": str(exc)}, status=500)
                    return

                self._send_json({"error": "Not found"}, status=404)

            def do_POST(self):
                parsed = urlparse(self.path)
                try:
                    data = self._read_json()
                except Exception:
                    self._send_json({"error": "Invalid JSON"}, status=400)
                    return

                if parsed.path == "/api/enqueue":
                    if not data.get("url"):
                        self._send_json({"error": "Missing url"}, status=400)
                        return
                    top = bool(data.pop("top", False))
                    app._ui(app._remote_enqueue, data, top)
                    self._send_json({"ok": True})
                    return

                if parsed.path == "/api/control":
                    action = data.get("action", "")
                    value = data.get("value")
                    app._ui(app._remote_control, action, value)
                    self._send_json({"ok": True})
                    return

                self._send_json({"error": "Not found"}, status=404)

        base_port = int(getattr(cfg, "REMOTE_PORT", 8080))
        for port in range(base_port, base_port + 11):
            try:
                server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
                server.daemon_threads = True
                self._remote_server = server
                ip = _detect_lan_ip()
                self._remote_url = f"http://{ip}:{port}"
                threading.Thread(
                    target=server.serve_forever, name="remote-http", daemon=True
                ).start()
                self.log.info("Mobile remote server listening at %s", self._remote_url)
                return
            except OSError:
                continue
        self.log.warning("Could not bind mobile remote server on ports %d-%d", base_port, base_port + 10)

    def _stop_remote_server(self):
        srv = getattr(self, "_remote_server", None)
        if srv:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass
            self._remote_server = None

    def _remote_get_state(self) -> dict:
        paused = False
        try:
            paused = self.player.get_state() == self.vlc.State.Paused
        except Exception:
            pass
        return {
            "mode": self.mode,
            "is_playing": self.is_playing,
            "paused": paused,
            "now_playing": self.now_playing_var.get() if hasattr(self, "now_playing_var") else "",
            "volume": self.volume_var.get() if hasattr(self, "volume_var") else 80,
            "pitch_shift": getattr(self, "pitch_shift", 0),
            "lyrics_enabled": getattr(self, "lyrics_enabled", True),
            "lyrics_offset_s": getattr(self, "lyrics_offset_s", 0.0),
            "queue": [
                {"title": s.get("title", ""), "url": s.get("url", ""), "duration": s.get("duration")}
                for s in list(self.queue)
            ],
            "history": list(self.history[:30]),
            "favorites": list(self.favorites),
        }

    def _remote_enqueue(self, song: dict, top: bool = False):
        if top:
            self._enqueue_front(song)
        else:
            self._enqueue(song)

    def _remote_control(self, action: str, value=None):
        if action == "skip":
            self._skip()
        elif action == "pause":
            self._toggle_pause()
        elif action == "favorite":
            self._favorite_current()
        elif action == "volume" and value is not None:
            vol = max(0, min(100, int(value)))
            self.volume_var.set(vol)
            self._on_volume_change(vol)
        elif action == "remove" and value is not None:
            idx = int(value)
            if 0 <= idx < len(self.queue):
                removed = self.queue.pop(idx)
                self._refresh_queue_view()
                self._status(f"Removed: {removed['title']}")
                if idx == 0:
                    self._prefetch_queue_next()
        elif action == "move_top" and value is not None:
            idx = int(value)
            if 0 < idx < len(self.queue):
                song = self.queue.pop(idx)
                self.queue.insert(0, song)
                self._refresh_queue_view()
                self._prefetch_queue_next()
                self._status(f"⚡ Moved to next: {song['title']}")
        elif action == "move_up" and value is not None:
            idx = int(value)
            if 0 < idx < len(self.queue):
                self.queue[idx], self.queue[idx - 1] = self.queue[idx - 1], self.queue[idx]
                self._refresh_queue_view()
                if idx - 1 == 0:
                    self._prefetch_queue_next()
        elif action == "move_down" and value is not None:
            idx = int(value)
            if 0 <= idx < len(self.queue) - 1:
                self.queue[idx], self.queue[idx + 1] = self.queue[idx + 1], self.queue[idx]
                self._refresh_queue_view()
                if idx == 0:
                    self._prefetch_queue_next()
        elif action == "pitch_down":
            self._change_pitch(-1)
        elif action == "pitch_up":
            self._change_pitch(1)
        elif action == "pitch_reset":
            self._reset_pitch()
        elif action == "lyrics_toggle":
            self._toggle_lyrics()
        elif action == "lyrics_earlier":
            self._adjust_lyrics_offset(-0.5)
        elif action == "lyrics_later":
            self._adjust_lyrics_offset(0.5)
        elif action == "lyrics_reset":
            self._adjust_lyrics_offset(0)

    def _show_remote_dialog(self):
        """Show a popup with the LAN URL and scannable QR Code for phone ordering."""
        win = tk.Toplevel(self.root)
        win.title("📱 手機點歌 / 遠端卡歌")
        win.resizable(False, False)
        win.configure(bg="#131b31")
        win.transient(self.root)

        frame = ttk.Frame(win, style="Card.TFrame", padding=18)
        frame.pack(fill=tk.BOTH, expand=True)

        url = getattr(self, "_remote_url", "")
        if not url:
            ttk.Label(
                frame,
                text="手機點歌伺服器未啟動（請檢查 ktv_settings.py）",
                style="Card.TLabel",
            ).pack(pady=10)
            return

        ttk.Label(
            frame,
            text="用手機掃描 QR Code 即可點歌與遠端卡歌",
            style="Title.TLabel",
        ).pack(pady=(0, 12))

        # Render QR Code onto tk.Canvas using segno (pure Python, no Pillow needed)
        try:
            import segno

            qr = segno.make(url, error="M")
            matrix = qr.matrix
            n = len(matrix)
            scale = max(5, min(8, 240 // max(n, 1)))
            pad = 16
            size = n * scale + pad * 2
            canvas = tk.Canvas(frame, width=size, height=size, bg="white", highlightthickness=1)
            canvas.pack(pady=(0, 10))
            for r, row in enumerate(matrix):
                for c, bit in enumerate(row):
                    if bit:
                        x0 = pad + c * scale
                        y0 = pad + r * scale
                        canvas.create_rectangle(
                            x0, y0, x0 + scale, y0 + scale, fill="black", outline=""
                        )
        except Exception:
            ttk.Label(
                frame,
                text="(未安裝 segno，請直接輸入下方網址)",
                style="Muted.TLabel",
            ).pack(pady=6)

        url_row = ttk.Frame(frame, style="Card.TFrame")
        url_row.pack(fill=tk.X, pady=(0, 10))
        url_entry = ttk.Entry(url_row, width=32)
        url_entry.insert(0, url)
        url_entry.config(state="readonly")
        url_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        def copy_url():
            self.root.clipboard_clear()
            self.root.clipboard_append(url)
            copy_btn.config(text="已複製!")
            win.after(1500, lambda: copy_btn.config(text="複製網址") if win.winfo_exists() else None)

        copy_btn = ttk.Button(url_row, text="複製網址", style="Primary.TButton", command=copy_url)
        copy_btn.pack(side=tk.RIGHT)

        ttk.Label(
            frame,
            text="※ 請確認手機與電腦連在同一個 Wi-Fi\n若手機打不開，請於 Windows 防火牆允許此程式通過私人網路",
            style="Muted.TLabel",
            justify=tk.CENTER,
        ).pack()
