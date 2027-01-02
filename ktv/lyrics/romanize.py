"""Synced LRC lyrics fetcher (LRCLIB) and Chinese/Japanese/Korean romanizer."""

import json
import logging
import re
import urllib.parse
import urllib.request

_log = logging.getLogger("karapaoke")

# ── Korean Hangul Revised Romanization (pure Python, zero deps) ────────
_KR_INITIALS = [
    "g", "kk", "n", "d", "tt", "r", "m", "b", "pp", "s",
    "ss", "", "j", "jj", "ch", "k", "t", "p", "h",
]
_KR_MEDIALS = [
    "a", "ae", "ya", "yae", "eo", "e", "yeo", "ye", "o", "wa",
    "wae", "oe", "yo", "u", "wo", "we", "wi", "yu", "eu", "ui", "i",
]
_KR_FINALS = [
    "", "k", "k", "k", "n", "n", "n", "t", "l", "l", "l", "l", "l", "l",
    "l", "l", "m", "p", "p", "t", "t", "ng", "t", "t", "k", "t", "p", "t",
]

_RE_HANGUL = re.compile(r"[\uAC00-\uD7A3]")
_RE_KANA = re.compile(r"[\u3040-\u30FF]")
_RE_CJK = re.compile(r"[\u4E00-\u9FFF]")
_RE_LRC_LINE = re.compile(r"\[(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\]")

_KAKASI = None


def _get_kakasi():
    global _KAKASI
    if _KAKASI is None:
        try:
            import pykakasi

            _KAKASI = pykakasi.kakasi()
        except Exception:
            _KAKASI = False
    return _KAKASI or None


def _romanize_korean(text: str) -> str:
    out = []
    for ch in text:
        code = ord(ch)
        if 0xAC00 <= code <= 0xD7A3:
            s = code - 0xAC00
            ini = s // 588
            med = (s % 588) // 28
            fin = s % 28
            out.append(_KR_INITIALS[ini] + _KR_MEDIALS[med] + _KR_FINALS[fin])
        else:
            out.append(ch)
    return re.sub(r"\s{2,}", " ", "".join(out)).strip()


def _romanize_japanese(text: str) -> str:
    kks = _get_kakasi()
    if not kks:
        return ""
    parts = [item.get("hepburn", "") for item in kks.convert(text)]
    return re.sub(r"\s{2,}", " ", " ".join(p.strip() for p in parts if p.strip())).strip()


def _romanize_chinese(text: str) -> str:
    try:
        from pypinyin import Style, lazy_pinyin

        parts = lazy_pinyin(text, style=Style.TONE, errors="default")
        return re.sub(r"\s{2,}", " ", " ".join(p.strip() for p in parts if p.strip())).strip()
    except Exception:
        return ""


def romanize_line(text: str) -> str:
    """Return romanized pronunciation for ZH/JP/KR lyrics; empty for pure English."""
    s = (text or "").strip()
    if not s:
        return ""
    if _RE_HANGUL.search(s):
        return _romanize_korean(s)
    if _RE_KANA.search(s):
        return _romanize_japanese(s)
    if _RE_CJK.search(s):
        return _romanize_chinese(s)
    return ""


# ── LRCLIB Search & LRC Parser ─────────────────────────────────────────
_SEARCH_NOISE = re.compile(
    r"(?i)"
    r"原版伴奏|原唱|去人聲|無人聲|純音樂|高音質|高清歌詞|動態歌詞|國語歌詞|拼音|卡拉\s*ok|卡啦\s*ok"
    r"|官方|伴奏|伴唱|跟住唱|男原調|女原調|降調|升調|mmo[a-z]*"
    r"|カラオケ|歌詞付き|歌詞付|オフボーカル|歌ってみた|アニメ映画|主題歌|挿入歌|フル"
    r"|\b(?:karaoke|ktv|instrumental|lyrics|pinyin|no\s*vocal|off\s*vocal|ver\.?|version|hd|4k|1080p|mv|pv|official|audio|music|sing\s*along|original\s*key|full|ed|op|cover)\b"
)


def _strip_noise(text: str) -> str:
    s = re.sub(r"[【\[（\(][^】\]）\)]*[】\]）\)]", " ", text or "")
    s = re.sub(r"[《》〈〉「」『』#]", " ", s)
    s = _SEARCH_NOISE.sub(" ", s)
    s = re.sub(r"[-—–_·/]+", " ", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def _candidate_queries(title: str) -> list[str]:
    """Generate progressively focused LRCLIB search queries from a YouTube title."""
    raw = (title or "").split("|")[0].split("｜")[0].strip()
    candidates = []

    def add(q: str):
        q = _strip_noise(q)
        if q and len(q) >= 2 and q not in candidates:
            candidates.append(q)

    # 1. Full cleaned title
    add(raw)
    # 2. Handle " - " segments smartly (avoid querying bare artist name alone)
    dash_parts = [p.strip() for p in re.split(r"\s[-—–]\s", raw) if p.strip()]
    if len(dash_parts) >= 2:
        # e.g. "Utada Hikaru - Merry Christmas Mr. Lawrence - FYI" -> first 2 parts, then part 2 (song title)
        add(f"{dash_parts[0]} {dash_parts[1]}")
        add(dash_parts[1])
        # Only use part 1 alone if it already contains "/" (e.g. "机さする / 青木遥 - アニメ映画...")
        if "/" in dash_parts[0]:
            add(dash_parts[0])
    # 3. Before "/" (e.g. "YOASOBI / 夜に駆ける" -> try both sides)
    if "/" in raw:
        p0, p1 = raw.split("/", 1)
        add(p1)
        add(p0)
    # 4. Primary CJK/JP/KR phrase (e.g. "大齡女子 Daring" -> "大齡女子")
    first_cjk = re.findall(r"[\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7A3]+", _strip_noise(raw))
    if first_cjk:
        if len(first_cjk) >= 2:
            add(f"{first_cjk[0]} {first_cjk[1]}")
        add(first_cjk[0])

    return candidates


def _track_matches_title(yt_title: str, track_name: str) -> bool:
    """Reject obvious false-positive LRCLIB matches whose track name doesn't appear in yt_title."""
    norm_yt = _strip_noise(yt_title).lower()
    norm_tr = _strip_noise(track_name).lower()
    if not norm_yt or not norm_tr:
        return True
    if norm_tr in norm_yt:
        return True
    # Check meaningful tokens (CJK runs >=2 chars or Latin words >=3 chars)
    tokens = re.findall(
        r"[\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7A3]{2,}|[a-z0-9]{3,}", norm_tr
    )
    if not tokens:
        return True
    hits = sum(1 for tok in tokens if tok in norm_yt)
    return hits >= max(1, (len(tokens) + 1) // 2)


def parse_lrc(lrc_text: str) -> list[tuple[float, str, str]]:
    """Parse LRC text into sorted [(timestamp_s, original, romanized), ...]."""
    entries: list[tuple[float, str, str]] = []
    for raw_line in (lrc_text or "").splitlines():
        matches = list(_RE_LRC_LINE.finditer(raw_line))
        if not matches:
            continue
        lyric = _RE_LRC_LINE.sub("", raw_line).strip()
        if not lyric:
            continue
        roma = romanize_line(lyric)
        for m in matches:
            mins = int(m.group(1))
            secs = int(m.group(2))
            frac = m.group(3) or "0"
            frac_s = int(frac) / (10 ** len(frac))
            entries.append((mins * 60.0 + secs + frac_s, lyric, roma))
    entries.sort(key=lambda x: x[0])
    return entries


def _query_lrclib(query: str) -> list[dict]:
    url = "https://lrclib.net/api/search?q=" + urllib.parse.quote(query)
    req = urllib.request.Request(url, headers={"User-Agent": "Karapaoke/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            return json.loads(resp.read().decode("utf-8")) or []
    except Exception as exc:
        _log.info("LRCLIB lookup failed for '%s': %s", query, exc)
        return []


def fetch_synced_lyrics(
    title: str, duration: float | None = None
) -> list[tuple[float, str, str]]:
    """Search LRCLIB with progressive query fallbacks and return [(time_s, text, romanized), ...]."""
    queries = _candidate_queries(title)
    if not queries:
        return []

    for query in queries:
        items = _query_lrclib(query)
        synced = [
            it for it in items
            if it.get("syncedLyrics") and _track_matches_title(title, it.get("trackName", ""))
        ]
        if not synced:
            continue
        if duration:
            synced.sort(key=lambda it: abs(float(it.get("duration") or 0) - float(duration)))
        best = synced[0]
        lines = parse_lrc(best["syncedLyrics"])
        _log.info(
            "LRCLIB: loaded %d synced lines via '%s' (matched: %s - %s)",
            len(lines),
            query,
            best.get("artistName", ""),
            best.get("trackName", ""),
        )
        return lines

    _log.info("LRCLIB: no synced lyrics for queries=%s", queries)
    return []
