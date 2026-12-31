# Karaoke Player

A desktop karaoke system that uses YouTube as the video source. Search for karaoke versions of songs in any language, queue them up, and play them back with full video and lyrics on screen.

## Prerequisites

On Windows, install both from PowerShell with winget, then **close and
reopen PowerShell** so the new commands are on your PATH:

```powershell
winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
winget install -e --id VideoLAN.VLC --accept-source-agreements --accept-package-agreements
```

1. **Python 3.10+** (64-bit recommended) — manual download fallback:
   https://www.python.org/downloads/
2. **VLC Media Player (64-bit)** — manual download fallback:
   https://www.videolan.org/vlc/
   - Make sure VLC architecture matches your Python (both 64-bit or both
     32-bit). The winget packages above are 64-bit.

## Get the code on Windows (PowerShell)

### Option A — Git (recommended, easy to update later)

Needs [Git for Windows](https://git-scm.com/download/win). If you don't have
it, install it with winget, then **close and reopen PowerShell** so `git` is
on your PATH:

```powershell
winget install -e --id Git.Git
```

Then clone the repo:

```powershell
git clone https://github.com/parkerYang0715/karapaoke.git
cd karapaoke
```

To get future updates, run `git pull` inside the `karapaoke` folder.

### Option B — No Git, download the ZIP

```powershell
Invoke-WebRequest https://github.com/parkerYang0715/karapaoke/archive/refs/heads/main.zip -OutFile karapaoke.zip
Expand-Archive karapaoke.zip
cd karapaoke\karapaoke-main
```

## Setup

From inside the project folder (the one containing `karaoke.py`):

```powershell
pip install -r requirements.txt
```

## Usage

```powershell
py karaoke.py
```

1. Type a song name in the search box and press **Enter** (or click **Search**).
2. The app automatically appends "karaoke" to your search to find karaoke versions.
3. Double-click a search result (or select it and click **Add to Queue**) to add it to your queue.
4. The first song added will start playing automatically.
5. Add more songs at any time — they'll play in order after the current song finishes.

## Background music, gap clips & captions

- When no queued song is playing, **background music** plays automatically. It alternates turns: one random song from the [background playlist](https://youtube.com/playlist?list=PLcZqaKFEWUQJDO3-7YzmzO5NdnAjkSIsH), then one random "single" drawn from your favorites + history (falling back to the playlist when that pool is empty), and so on.
- Ordering a song only **pauses** the background music. When the queue empties, it **resumes from the exact same spot** (separate VLC player, paused — never stopped).
- **Between queued songs**, a random 10-second clip from [this video](https://www.youtube.com/watch?v=Cvxu9yd_-YY) plays with a `下一首: <next song>` caption. The clip is preloaded silently ahead of time on its own player/audio output; if its sound fails, the background music fills in.
- Captions: `請點歌` before the first song is ordered, then `沒歌啦` whenever the queue is empty.

## Reliability

- Prefers **H.264 (avc1)** streams for VLC compatibility, with a **2-second** network buffer.
- A **fresh stream link** is extracted on every play (no cached URLs).
- A failing song is retried up to **two times** before being skipped.

## Song names & data

- `KTV`, `伴唱` and `karaoke` (case-insensitive) are stripped from song names everywhere they are displayed or saved.
- History and favorites persist to `karaoke_data.json` in the same folder. Delete it to reset.

## Controls

| Action | Button | Keyboard |
|---|---|---|
| Search | Click Search | **Enter** (in search box) |
| Pause / Resume | Click Pause | **Space** |
| Skip to next | Click Skip | **N** |
| Favorite current song | Click ★ Fav | **F** |
| Fullscreen toggle | — | **F11** |
| Exit fullscreen | — | **Esc** |
| Queue management | Remove / ▲ Up / ▼ Down buttons | — |

Space, N and F are ignored while typing in the search box.

## History & Favorites

- **History** tab — automatically records every song you play (up to 100 most recent). Double-click or click "Add to Queue" to replay. Click "★ Favorite" to save it.
- **★ Favorites** tab — your saved songs, persisted across sessions. Click "Add to Queue" to play, "Remove" to unfavorite.

## File Structure

```
karapaoke/
├── karaoke.py          # Tkinter app: window, queue, 3 VLC players
│                       #   (song / background music / gap clip), captions,
│                       #   shortcuts, history & favorites
├── ktv_settings.py     # Shared settings — edit here to change BGM lists,
│                       #   gap clips, captions, buffer/retries/timings
├── ktv_media.py        # Shared YouTube + VLC helpers: find/load VLC,
│                       #   search, H.264 stream extraction, playlist tracks
├── karaoke_data.json   # Auto-created — history & favorites
├── requirements.txt    # yt-dlp, python-vlc
└── README.md           # This file
```

`karaoke.py` imports `ktv_settings.py` and `ktv_media.py`; keep all three
`.py` files in the same folder. To change the background playlist, gap-clip
video, captions or timings, edit **`ktv_settings.py`** only.

## Troubleshooting

- **"VLC not found"** — Make sure VLC 64-bit is installed. Restart the app after installing.
- **No video / black screen** — Check your internet connection. Try a different search query.
- **Audio but no video** — Update VLC to the latest version.
- **No audio** — Make sure VLC architecture matches Python (both 64-bit or both 32-bit).


## Transition vs BGM

Timeline: startup BGM + 請點歌 → song ordered (BGM keeps playing while
Loading) → song plays (BGM paused, never stopped) → transition between
two queued songs: ~10s gap clip + 下一首 caption → next song. After the
last song there is no transition: BGM resumes at the exact spot + 沒歌啦.
The gap clip is prepared ahead (paused, volume 0, own surface/output,
health-checked every 2s); if no clip is ready or it has no sound, BGM
fills a 5s transition with the same 下一首 caption. Only one player is
audible at a time.

Code structure (karaoke.py): BGM section (`_load_bgm_list` →
`_pick_bgm` shuffle-bag → `_play_bgm_track`/`_start_bgm_playback`,
`_bgm_suspend`/`_bgm_resume` exact-spot, `_bgm_error` fresh-link
retry), transition/gap section (`_prepare_gap_clip`,
`_begin_song_transition`, `_start_gap_clip`, BGM fallback), song
section (`_load_song`, `_start_vlc_playback`, `_playback_error`),
stream cache (`_get_stream`/`_forget_stream`/`_prefetch`,
`STREAM_CACHE_TTL_S`). Settings names live in `ktv_settings.py`
(`BGM_*`, `GAP_*`, `SONG_*`, `NETWORK_CACHING_MS`, captions,
`OVERLAY_*`, `VLC_ARGS`); YouTube/VLC helpers in `ktv_media.py`
(`search_youtube`, `extract_stream`, `video_duration`,
`playlist_tracks` with L1/L2 labels).
