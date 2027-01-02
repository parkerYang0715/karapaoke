# Karaoke Player

A desktop karaoke system that uses YouTube as the video source. Search for karaoke versions of songs in any language, queue them up, and play them back with full video and lyrics on screen.

![Karaoke Player with lyrics and queue, and a QR code for the mobile remote](docs/screenshot.png)

## Features

- Single VLC player for songs, background music, and gap clips.
- Mobile QR remote on LAN — scan to request songs or skip from your phone (same Wi-Fi).
- Background pre-download of queued songs; paste a YouTube URL to queue it.
- Responsive UI; run with `uv run karaoke.py`; optional local assets in `assets/`.

## Prerequisites

On Windows, install **uv** (which automatically manages Python 3.12 and dependencies) and **VLC Media Player (64-bit)** from PowerShell with winget, then **close and reopen PowerShell** so the new commands are on your PATH:

```powershell
winget install -e --id astral-sh.uv --accept-source-agreements --accept-package-agreements
winget install -e --id VideoLAN.VLC --accept-source-agreements --accept-package-agreements
```

1. **uv** — manual install fallback: https://docs.astral.sh/uv/getting-started/installation/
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

From inside the project folder (the one containing `pyproject.toml`):

```powershell
uv sync
```

## Usage

```powershell
uv run karaoke.py
```

1. Type a song name in the search box and press **Enter** (or click **Search**).
2. The app automatically appends "karaoke" to your search to find karaoke versions.
3. Double-click a search result (or select it and click **Add to Queue**) to add it to your queue.
4. The first song added will start playing automatically.
5. Add more songs at any time — they'll play in order after the current song finishes.

## Background music, gap clips & captions

- When no queued song is playing, **background music** plays automatically. It alternates turns: one random song from the [background playlist](https://youtube.com/playlist?list=PLcZqaKFEWUQJDO3-7YzmzO5NdnAjkSIsH), then one random "single" drawn from your favorites + history (falling back to the playlist when that pool is empty), and so on.
- Ordering a song saves the background music's playback position. When the queue empties, it **resumes from the exact same spot** on the single VLC player.
- **Between queued songs**, a random 10-second clip from local `assets/gap_the_ocean.mp4` plays with a `下一首: <next song>` caption (upper-left, transition only). The next song is prefetched while the current song/gap plays; if the gap clip is missing or fails, background music fills in instead. Startup likewise uses local `assets/startup_take_me_hand.mp4` when present, else the BGM playlist — both assets are optional.
- Captions: `請點歌` before the first song is ordered, then `沒歌啦` whenever the queue is empty.

## Reliability

- Prefers **combined H.264 (avc1)** audio+video streams (split streams last), with a **2-second** network buffer.
- Stream links are cached 30 minutes, prefetched for the next song, and forgotten/re-fetched after a failure.
- A song stuck loading/Opening times out and is retried up to **two times** before being skipped.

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
├── karaoke.py                  # Entry point — launches KaraokeApp from ktv/
├── ktv_settings.py             # Shared settings — edit here to change BGM lists,
│                               #   gap clips, captions, buffer/retries/timings
├── ktv/                        # Application package (modularized by component)
│   ├── app.py                  # KaraokeApp composition, state, single VLC instance/player, main()
│   ├── media/
│   │   ├── vlc_loader.py       # Bundled/system VLC DLL discovery & architecture match
│   │   └── youtube.py          # yt-dlp search, 12-client H.264 stream & Range probe
│   ├── storage/
│   │   └── persistence.py      # karaoke_data.json load/save, history & favorites
│   ├── ui/
│   │   ├── layout.py           # Split-pane layout, tabs, queue, single video surface
│   │   ├── controls.py         # Shortcuts, fullscreen, pause/skip/volume, captions
│   │   └── actions.py          # Search, queue management (+ next-song prefetch), favorites
│   └── playback/
│       ├── stream.py           # Stream URL cache (30m TTL), queue prefetch, VLC loader
│       ├── bgm.py              # BGM shuffle-bag, saved-position resume, retries
│       ├── gap.py              # Gap URL prefetch, 10s intermission, BGM fallback
│       └── song.py             # Queued song playback, 2s audio/stall watchdog
├── assets/                     # Optional local startup/gap videos
├── build_exe.ps1               # Windows PyInstaller packaging script (uses uv)
├── build_exe.bat               # Double-click launcher for build_exe.ps1
├── docs/
│   ├── architecture.html       # Interactive architecture & data-flow diagram
│   └── screenshot.png          # README screenshot
├── karaoke_data.json           # Auto-created — history & favorites
├── pyproject.toml              # Project metadata & dependencies (uv)
├── uv.lock                     # Locked dependency versions (uv)
├── .python-version             # Pinned Python version (3.12)
└── README.md                   # This file
```

`karaoke.py` launches the `ktv/` package and reads user configuration from `ktv_settings.py`. To change the background playlist, gap-clip video, captions, or timings, edit **`ktv_settings.py`** only.

## Packaging (Windows `.exe`)

You can package the app into a standalone Windows executable using the included PyInstaller scripts (`build_exe.ps1` / `build_exe.bat`). The script uses `uv sync --group build` and `uv run --group build pyinstaller` to manage the environment automatically.

### Option 1 — Single-file `.exe` (default)

Double-click **`build_exe.bat`**, or run in PowerShell from the project folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
```

- Output: `dist\KaraokePlayer.exe`
- Target PCs still need the matching-architecture (64-bit) VLC Media Player installed.

### Option 2 — Portable folder with VLC bundled (no VLC install needed on target PC)

```powershell
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1 -BundleVlc -OneDir
```

- Output: `dist\KaraokePlayer\KaraokePlayer.exe` (with `libvlc.dll`, `libvlccore.dll`, and `plugins/` bundled under `vlc\`).
- Copy the entire `dist\KaraokePlayer\` folder to any 64-bit Windows PC and run `KaraokePlayer.exe`.

### Build Script Flags

| Flag | Description |
|---|---|
| `-OneDir` | Output a folder (`dist\KaraokePlayer\`) instead of a single `.exe` (faster startup, recommended with `-BundleVlc`). |
| `-BundleVlc` | Bundle local VLC DLLs and `plugins/` into the build so target PCs do not need VLC pre-installed. |
| `-SkipTools` | Skip copying local JS runtimes (`deno` / `node` / `bun`) and `ffmpeg` into `tools\` beside the `.exe`. |
| `-Clean` | Remove previous `build/`, `dist/`, and `.spec` artifacts before building. |
| `-Console` | Keep a console window open alongside the app for debugging output. |

By default, `build_exe.ps1` copies any installed JS runtimes (`deno.exe`, `node.exe`, `bun.exe`) and `ffmpeg.exe` into `tools\` next to `KaraokePlayer.exe` so `yt-dlp` can solve YouTube JS challenges and pre-download 720p MP4s on target PCs without installing them. When running the packaged `.exe`, `karaoke_data.json` is automatically saved in the same folder as `KaraokePlayer.exe`.

## Troubleshooting

- **"VLC not found"** — Make sure VLC 64-bit is installed. Restart the app after installing.
- **No video / black screen** — Check your internet connection. Try a different search query.
- **Audio but no video** — Update VLC to the latest version.
- **No audio** — Make sure VLC architecture matches Python (both 64-bit or both 32-bit).
