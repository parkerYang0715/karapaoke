"""History and favorites persistence backed by karaoke_data.json."""

import json
import os
import sys
from datetime import datetime

import ktv_settings as cfg
from ktv_settings import clean_title


class PersistenceMixin:
    """Manages loading, saving, and mutating history & favorites."""

    def _data_path(self) -> str:
        if getattr(sys, "frozen", False):
            base_dir = os.path.dirname(sys.executable)
        else:
            # ktv/storage/persistence.py -> project root
            base_dir = os.path.dirname(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            )
        return os.path.join(base_dir, "karaoke_data.json")

    def _load_data(self):
        path = self._data_path()
        if not os.path.isfile(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.history = data.get("history", [])
            self.favorites = data.get("favorites", [])
            for entry in self.history + self.favorites:
                entry["title"] = clean_title(entry.get("title", "Unknown"))
        except (json.JSONDecodeError, OSError):
            self.history = []
            self.favorites = []

    def _save_data(self):
        path = self._data_path()
        for entry in self.history + self.favorites:
            entry["title"] = clean_title(entry.get("title", "Unknown"))
        data = {"history": self.history, "favorites": self.favorites}
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def _add_to_history(self, song: dict):
        entry = {
            "title": clean_title(song.get("title", "Unknown")),
            "url": song.get("url", ""),
            "duration": song.get("duration"),
            "channel": song.get("channel", ""),
            "played_at": datetime.now().isoformat(timespec="seconds"),
        }
        self.history.insert(0, entry)
        self.history = self.history[:cfg.HISTORY_MAX]
        self._save_data()
        self._refresh_history_view()

    def _add_to_favorites(self, song: dict):
        if self._is_favorite(song.get("url", "")):
            return
        entry = {
            "title": clean_title(song.get("title", "Unknown")),
            "url": song.get("url", ""),
            "duration": song.get("duration"),
            "channel": song.get("channel", ""),
        }
        self.favorites.append(entry)
        self._save_data()
        self._refresh_favorites_view()

    def _remove_from_favorites_by_url(self, url: str):
        self.favorites = [f for f in self.favorites if f.get("url") != url]
        self._save_data()
        self._refresh_favorites_view()

    def _is_favorite(self, url: str) -> bool:
        return any(f.get("url") == url for f in self.favorites)
