# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

NASUtils is a collection of utilities for personal NAS management. The repository contains standalone scripts for file organization, archive creation, ROM management, and YouTube video downloading. Each utility is designed to be run independently via command line.

## GitHub Account

**Always use the `Abbabon` account for this repository.** Never `amitnglaive`, even when it is the
active `gh` account.

- Remote: `git@github.com:Abbabon/NASUtils.git` — this repo is **public**
- Before any `gh` command that writes (PRs, releases, repo settings), select the account explicitly:
  ```sh
  gh auth switch --user Abbabon
  # or per-command, without changing global state:
  GH_HOST=github.com gh <cmd>   # after confirming `gh auth status` shows Abbabon active
  ```
- `amitnglaive` also lacks the `workflow` scope, so pushes touching `.github/workflows/` will be
  rejected under that account.
- Commit identity is pinned **repo-locally** so the global work identity never leaks into this
  public history (the global config remains `amit@glaivegames.com` and is untouched):
  ```sh
  git config user.name  "Abbabon"
  git config user.email "netanel.amit@gmail.com"
  ```
  Verify with `git config user.email` before committing. History was rewritten on 2026-08-26 so
  every human commit is now `Abbabon <netanel.amit@gmail.com>`; no `amit@glaivegames.com` remains
  on any branch or tag.
- A `pre-commit` hook in `.githooks/` refuses any commit made under a different identity. It is
  checked in but hooks are not, so **enable it once per clone**:
  ```sh
  git config core.hooksPath .githooks
  ```
- Because the repo is public, never commit `.env`, NAS IPs, hostnames, or tokens. `.env` is
  gitignored and has never been committed — keep it that way.

## Architecture

The project is organized into focused sub-projects, each in its own directory:

### File Organizer (`file-organizer/` directory)
Stdlib only. The container runs `service.py`: the sort loop plus a dashboard on port 8310.
- **filesOrganizer.py** - Sort logic (`organize_files_by_date` + `Rules`): moves input files into `YYYY/MM` by mtime, skips `@` paths, dot-files (partial uploads) and files changed in the last `min_age_seconds` (ctime), never overwrites (`name (1).ext`). Still runnable standalone as the old 60 s daemon
- **library.py** - SQLite `Store` (arrival times, run history, trash index), cached `Library` scan of the archive (skips `@`/`#`/`.` dirs; arrival = recorded time, else ctime), `Trash` (delete moves to `TRASH_DIR` outside the archive, restore, purge), `safe_join` path guard
- **service.py** - Worker thread (pause, interval, Sort now) + `ThreadingHTTPServer` JSON API, Range-capable `/media/`, Synology `@eaDir` `/thumb/`, optional basic auth (`DASHBOARD_PASSWORD`), POSTs require `X-Requested-With: organizer`
- **static/index.html** - Dashboard (vanilla JS, no CDN): Largest / New grids, preview with delete + undo, Trash, Activity, Settings
- **test_service.py** - Self-check: sorter rules + full HTTP round trip on a temp tree (`python test_service.py`)
- **Dockerfile** / **docker-compose.yml** - Mounts input, archive, `/trash`, `/config`; healthcheck on `/healthz`
- **README.md** - Dashboard, sorting rules, delete vs Backblaze, deploy

### YouTube Downloader (`youtube-downloader/` directory)
- **Program.cs** - C# .NET 8 console application for downloading YouTube videos with multi-language audio and subtitles
- **YoutubeDownloader.csproj** - .NET project file
- **Dockerfile** - Docker configuration for containerized downloads
- **downloads/** - Default output directory for downloaded videos
- **yt-download.sh** - Legacy shell script (deprecated, use .NET version)
- **formats.txt** - Temporary file for format analysis

### Video Converter (`video-converter/` directory)
- **to-mov.sh** - Converts videos to a QuickTime-editable `.mov`. Probes the source codec: re-encodes AV1/VP9/other to H.264, or just remuxes if already H.264. Copies AAC audio (re-encodes otherwise) and sets `+faststart`. Useful for YouTube downloads, which are often AV1 in an `.mkv` that QuickTime can't open or trim. Supports `--crf`, `--preset`, and directory batch mode.
- **README.md** - Why AV1 won't open in QuickTime, usage, options, and behaviour

### Video Editor (`video-editor/` directory)
- **speed.sh** - Speeds up or slows down a video by a factor (e.g. `2`, `0.5x`). Rescales video timestamps with `setpts` and retimes audio with pitch preserved via chained `atempo` filters, so any factor works (8x timelapse, 0.25x slow-mo). Re-encodes to H.264/AAC, drops subtitle streams, supports `--mute`, `--crf`, `--preset`, and directory batch mode. A `video-speed` project skill (`.claude/skills/video-speed/`) wraps it.
- **README.md** - Usage, options, and behaviour notes

### Atlas Localizer (`atlas-localizer/` directory)
- **tpsheet.py** - Parse/write TexturePacker Unity `.tpsheet` files (stdlib; `roundtrip` self-test CLI)
- **slice_atlas.py** - Crops each atlas sprite to a PNG + manifest.json (y-origin defaults to `bottom`, the TexturePacker convention)
- **generate.sh** - One image via gpt-image-2 through the Codex CLI (ChatGPT subscription, no API key)
- **postprocess.py** - Edge flood-fill chroma key (#eeeeee) with enclosed-pocket clearing + fit to sprite rect; optional rembg escape hatch
- **compose_atlas.py** - Shelf-packs translated sprites (sizes preserved) into the smallest power-of-two canvas, writes `<Atlas>_<locale>.png` + `.tpsheet` with rewritten coordinates
- **work/** - Gitignored staging (slices, generated images, per-locale outputs)
- Orchestrated by the `localize-atlas` project skill (`.claude/skills/localize-atlas/`): detects baked-in-text sprites with Claude vision, translates (solaria catalogs first), regenerates per locale, QCs text character-for-character, composes per-locale atlases

### CBZ Creator (`cbz-creator/` directory)
- **cbzify.py** - Recursively converts image directories into CBZ comic book archives

### Podcast Downloader (`podcast-downloader/` directory)
- **podcast_downloader.py** - Downloads a podcast RSS feed's back catalogue as `YYYY-MM-DD - Title.mp3` (idempotent, `.part` then rename, retries, `--dry-run`, saves `cover.jpg`). Stdlib only.
- Runs headless/daily via `youtube-downloader/prolonged/` with a job config `TYPE=podcast` (same FDA launcher and mount guard). See its README.

### Podcast Transcriber (`podcast-transcriber/` directory)
- **podcast_transcriber.py** - Transcribes a podcast RSS feed with ElevenLabs Scribe (`scribe_v2`, Hebrew, diarized) into one Markdown note per episode with speaker turns and `[m:ss]` stamps. Raw API JSON is stored per episode (source of truth; done = raw exists, so re-runs only bill new episodes). `--season N`, `--keyterms FILE`, `--dry-run`, `--rerender` (no API calls). Optional `--polish` runs headless `claude -p` to apply exact-substring fixes and map speaker ids to names (`--context FILE` adds show-specific facts). Key: `ELEVENLABS_API_KEY` from env or root `.env`. Stdlib only.
- **test_podcast_transcriber.py** - Self-check of rendering, edits and chunking (`python test_podcast_transcriber.py`)
- **README.md** - Usage, output layout, `speakers.json` format, polish behaviour, cost notes
- Show-specific inputs (keyterms, context, speakers, outputs) live outside the repo.

### Podcast Maker (`podcast-maker/` directory)
- **podcast_maker.py** - Renders a hand-written script (`@voice A = <id>` lines plus `A: text` turns; one or two speakers) to one MP3 with ElevenLabs Text to Dialogue (`eleven_v4`, Hebrew). Packs turns into chunks under the 2,000-char request limit, caches each chunk's audio by a hash of model/voices/text (so edits only re-bill changed chunks), joins with ffmpeg. `--dry-run` prints chunk count, chars and estimated credits. Key: `ELEVENLABS_API_KEY` from env or root `.env`. Stdlib only.
- **test_podcast_maker.py** - Self-check of parsing, chunking and cache keys (`python test_podcast_maker.py`)
- **README.md** - Script format, usage, caching behaviour
- Scripts and outputs live outside the repo.
- A `podcast-digest` project skill (`.claude/skills/podcast-digest/`) chains transcriber and maker: episode page URL to transcript, vault digest and chat summary, plus an audio explainer only on request. Reads `VAULT_DIR` from the root `.env`; `check_script.py` checks scripts against the vault's pronunciation dictionary before rendering.

### Keyboard Shortcuts (`keyboard-shortcuts/` directory)
- **shortcuts.lua** - Hammerspoon config module with custom macOS shortcuts, loaded from `~/.hammerspoon/init.lua` via `dofile`. `ctrl+shift+cmd+Right` / `Left` move the focused window to the next / previous Space and follow it, doing nothing at either end (title-bar drag plus the system `ctrl+Right`/`ctrl+Left` shortcut, since `hs.spaces.moveWindowToSpace` is broken on macOS 14.5+)
- **README.md** - Install, prerequisites (Accessibility permission, Mission Control "Move left/right a space" enabled), and how to add shortcuts

### Playlist Cleanup (`playlist-cleanup/` directory)
- **playlist_cleanup.py** - Cleans playlist files by removing path prefixes with backup creation

### Sync Conflict Resolver (`sync-conflict-resolver/` directory)
- **sync_conflict_resolver.py** - Interactively resolves Syncthing `*.sync-conflict-*` files: recursively scans a path, shows a colored diff (small text files) or metadata comparison (binary/large), and prompts per conflict to keep original/conflict, skip, open in editor, or quit. Stdlib only.
- **favorites.example.json** - Sample favorites config (saved scan paths)
- **README.md** - Usage, key bindings, favorites format, and the one-device-at-a-time caveat

### Obtainium Config (`obtainium-config/` directory)
Generates per-device [Obtainium](https://github.com/ImranR98/Obtainium) app packs for Android retro handhelds, as a thin overlay on a pinned upstream base pack. Stdlib only.
- **base.lock.json** - Pinned upstream repo (`RJNY/Obtainium-Emulation-Pack`) + release tag and per-variant asset names
- **overlay.json** - Local additions, patches, and per-profile excludes; the only file normally edited. `additionalSettings` is authored as a nested object and serialized to Obtainium's JSON-encoded string at build time
- **profiles.json** - One entry per physical device (`thor`, `odin2`, `nova`) selecting a base variant
- **build.py** - Base + overlay → `dist/<profile>.json`; strips `*-creds` keys and `_`-prefixed notes; `--bump-base` adopts upstream's newest release, `--check` gates staleness
- **validate.py** - Structural checks (required keys, `additionalSettings` decodes, regexes compile, duplicate IDs) plus live GitHub release resolution confirming a matching APK asset exists
- **dist/** - Generated and committed; this is what gets imported on the device
- **.cache/** - Gitignored upstream release assets
- CI: `.github/workflows/obtainium-config.yaml` (weekly upstream bump + commit; on-push staleness gate)

### Calibre Import (`calibre-import/` directory)
Metadata enrichment for a live Calibre library in a Docker container on the NAS. Runs on the Mac over ssh + `docker exec`, writes only through the content server (`calibredb --with-library http://...`), never to `metadata.db`. Stdlib only. Reads `NAS_USER`, `NAS_IP`, `CALIBRE_PASSWORD` from the root `.env`; the password goes over stdin (`--password <f:/dev/stdin>`), never argv.
- **calibre_import.py** - Subcommands `backup`, `export`, `cleanup`, `lookup`, `excerpt`, `apply`, `correct` (replace wrong values, stale-checked), `report`. pipeline order cleanup -> agent -> lookup (`lookup --after agent.jsonl`); `apply` is dry-run unless `--apply`, needs a backup younger than 24h, fills empty fields only, gates on confidence 0.8 (below: `#needs_review`), journals every change to `work/journal.jsonl`
- **test_calibre_import.py** - Self-check of the pure logic (`python test_calibre_import.py`)
- **import_worker.py** + **calibre-import.menu-module.toml** - Menu Services module that imports new books: `pick` (file dialog) or `add FILE...` copies files into a queue under `~/.local/state/menu-services/calibre-import/`; the worker uploads, runs `calibredb add`, then cleanup -> excerpt -> headless `claude -p` (web tools only) -> lookup through `apply`. Jobs wait while the NAS is unreachable; 3 failed attempts move a job to `failed/` (Retry Now requeues)
- **test_import_worker.py** - Self-check of the queue with the NAS faked (`python test_import_worker.py`)
- **README.md** - Usage order, proposal file format (agents write it by hand), rules
- **work/** - Gitignored: export, baseline, journal, lookup cache, proposals, excerpt batches

### ROM Management Suite (`roms/` directory)
- **countRoms.py** - Counts ROM files by extension across directories
- **organizeRoms.py** - Automatically organizes ROM files into system-specific subdirectories based on file extensions
- **unzipRoms.py** - Recursively extracts ZIP archives and removes originals with logging
- **scrapeBoxart.py** - Fills `ROM_DIR/thumbnails/<RetroArch playlist>/Named_Boxarts/<ROM filename>.png`, one folder shared by RetroArch (1.17+, matches by ROM filename) and Daijishou (Import Preview Media). Matches ROM names to libretro-thumbnails by title + region, uses a system's `Imgs/` first; PICO-8 (`PICO-8` folder) uses the `.p8.png` cart itself, else the BBS cart image by id (`cposts/<2 chars>/<id>.p8.png`), else the `.p8` `__label__` rendered to PNG, never overwrites art or touches ROMs, lists misses. `--dry-run`; optional `GITHUB_TOKEN` for the API limit. Stdlib only
- **test_scrapeBoxart.py** - Self-check of matching and saving (`python test_scrapeBoxart.py`)
- **retrodeck-link.sh** - Runs on the Steam Deck: links RetroDECK's per-system ROM folders and missing BIOS files to the Syncthing-synced `sync/` folders on the SD card (name map `SNES`->`snes`, `PS1`->`psx`...) and points RetroDECK's RetroArch saves/states at `sync/RT-Saves`/`RT-States`, sorted by core. Links `thumbnails/<playlist>/Named_Boxarts` art into ES-DE's `downloaded_media/<system>/covers/<ROM path>.png` (playlist column in its map mirrors `scrapeBoxart.py` `SYSTEMS`). Dry run by default, `--apply` to act, safe to re-run

### Changes Detector (`changes-detector/` directory)
- **docker-compose.yml** - Docker Compose configuration for changedetection.io service
- Monitors websites for changes with configurable intervals and notifications
- Web-based interface accessible via port 8300

### Jellyfin (`jellyfin/` directory)
- **docker-compose.yml** - Managed Jellyfin media server (host networking, memory limit, auto-restart)
- **.env.example** - Paths, timezone, and memory ceiling
- **README.md** - Setup plus a 2026-06-07 crash post-mortem (OOM kill during library scan)

## Development Commands

### Docker (filesOrganizer)
```sh
# Build the Docker image (from file-organizer directory)
cd file-organizer
docker build -t file-organizer .

# Run container locally
docker run -d --name file-organizer-container -v /path/to/input:/input_directory -v /path/to/output:/output_parent_directory file-organizer
```

### Running Scripts
All Python scripts are standalone and follow the pattern:
```sh
python script_name.py <required_args> [optional_args]
```

Examples:
```sh
# File organization (runs as daemon)
python file-organizer/filesOrganizer.py /input_directory /output_parent_directory

# File organizer + dashboard (what the container runs), and its self-check
INPUT_DIR=./in OUTPUT_DIR=./archive TRASH_DIR=./trash CONFIG_DIR=./config python file-organizer/service.py
cd file-organizer && python test_service.py

# Create CBZ archives recursively
python cbz-creator/cbzify.py /path/to/comic/directories

# Clean playlists with custom prefix
python playlist-cleanup/playlist_cleanup.py /playlist/directory "C:\Music"

# Interactively resolve Syncthing conflict files (decide per conflict)
python sync-conflict-resolver/sync_conflict_resolver.py /path/to/folder

# Preview only / pick from saved favorites / bulk "original always wins"
python sync-conflict-resolver/sync_conflict_resolver.py /path/to/folder --dry-run
python sync-conflict-resolver/sync_conflict_resolver.py            # favorites menu
python sync-conflict-resolver/sync_conflict_resolver.py /path/to/folder --auto original

# Build per-device Obtainium packs (writes obtainium-config/dist/<profile>.json)
cd obtainium-config && python build.py
cd obtainium-config && python build.py --profile thor
cd obtainium-config && python build.py --bump-base     # adopt newest upstream release
cd obtainium-config && python build.py --check         # exit 1 if dist/ is stale

# Validate before importing on a handheld
cd obtainium-config && python validate.py                        # structure + local entries
cd obtainium-config && GITHUB_TOKEN=... python validate.py --scope all
cd obtainium-config && python validate.py --scope none           # offline only

# Speed up or slow down a video (pitch-preserved audio)
video-editor/speed.sh clip.mp4 2               # 2x faster  -> clip_2x.mp4
video-editor/speed.sh clip.mp4 0.5x            # half speed -> clip_0.5x.mp4
video-editor/speed.sh clip.mp4 8 --mute        # 8x timelapse, no audio
video-editor/speed.sh /path/to/folder 2        # batch-retime a directory

# Convert a video (e.g. an AV1 .mkv from the YouTube downloader) to a QuickTime-editable .mov
video-converter/to-mov.sh "youtube-downloader/downloads/VIDEO_ID/video.mkv"
video-converter/to-mov.sh "video.mkv" --crf 16        # higher quality re-encode
video-converter/to-mov.sh /path/to/folder             # batch-convert a directory

# Count ROM files by extension
python roms/countRoms.py /rom/directory .nes .smc .iso

# Organize ROMs by system
python roms/organizeRoms.py /mixed/rom/directory

# Extract all ZIP files recursively
python roms/unzipRoms.py /rom/directory

# Fill the shared RetroArch/Daijishou box art folder (dry-run first; default is every known system)
python roms/scrapeBoxart.py /rom/directory N64 --dry-run

# Download a podcast feed (dry-run first), or schedule it daily headless
python podcast-downloader/podcast_downloader.py https://feeds.megaphone.fm/harmontown /path/to/Audio --dry-run
youtube-downloader/prolonged/prolonged.sh install harmontown-audio   # job config with TYPE=podcast

# Transcribe a podcast feed (dry-run first; keyterms/context files are kept outside the repo)
python podcast-transcriber/podcast_transcriber.py FEED_URL OUT_DIR --season 1 --dry-run
python podcast-transcriber/podcast_transcriber.py FEED_URL OUT_DIR --season 1 --keyterms KEYTERMS.md --context CONTEXT.md --polish

# Render a script to MP3 (dry-run first; scripts and cache stay outside the repo)
python podcast-maker/podcast_maker.py SCRIPT.txt OUT.mp3 --cache-dir CACHE_DIR --dry-run

# Start changes detector service
cd changes-detector && docker compose up -d

# View changes detector logs
cd changes-detector && docker compose logs -f

# Download YouTube video with best quality and multi-language audio (.NET version)
cd youtube-downloader && dotnet run "https://youtube.com/watch?v=VIDEO_ID" [output_directory]

# Download all videos from a YouTube playlist
cd youtube-downloader && dotnet run "https://youtube.com/playlist?list=PLAYLIST_ID" [output_directory]

# Download specific playlist items (single, multiple, range, or combined)
cd youtube-downloader && dotnet run "https://youtube.com/playlist?list=PLAYLIST_ID" --items 3
cd youtube-downloader && dotnet run "https://youtube.com/playlist?list=PLAYLIST_ID" --items 1,3,5
cd youtube-downloader && dotnet run "https://youtube.com/playlist?list=PLAYLIST_ID" --items 2-7
cd youtube-downloader && dotnet run "https://youtube.com/playlist?list=PLAYLIST_ID" --items 1,3-5,8

# Slower pacing and browser cookies for long playlists (Arc: chrome:<profile path>)
cd youtube-downloader && dotnet run "https://youtube.com/playlist?list=PLAYLIST_ID" --delay 90
cd youtube-downloader && dotnet run "https://youtube.com/playlist?list=PLAYLIST_ID" --cookies-from-browser "chrome:<profile path>"
cd youtube-downloader && dotnet run "https://youtube.com/watch?v=VIDEO_ID" --cookies ~/cookies.txt   # exported Netscape cookies.txt

# Or build and run as executable
cd youtube-downloader && dotnet build && ./bin/Debug/net8.0/YoutubeDownloader "https://youtube.com/watch?v=VIDEO_ID" [output_directory]

# Docker version
cd youtube-downloader && docker build -t youtube-downloader . && docker run -v $(pwd)/downloads:/app/downloads youtube-downloader "https://youtube.com/watch?v=VIDEO_ID"
```

## Key Implementation Details

### Error Handling & Logging
- Most scripts use Python's `logging` module with both file and console output
- Playlist cleanup handles multiple text encodings (utf-8, cp1252, latin1)
- ROM scripts provide detailed success/error reporting

### File Processing Patterns
- Scripts use `pathlib.Path` for cross-platform path handling
- Recursive directory traversal with `rglob()` or `os.walk()`
- Backup creation before modifying files (playlist_cleanup creates numbered backups)
- Safe file operations with exception handling

### ROM System Detection
The `organizeRoms.py` uses a mapping of console systems to file extensions:
- NES: .nes, .NES
- SNES: .sfc, .smc  
- N64: .n64, .z64
- GBA: .gba
- Genesis: .gen, .bin, .md
- PlayStation: .bin, .iso, .cue, .img
- And more systems defined in `ROM_TYPES` dictionary

### Docker Integration
The file organizer, YouTube downloader, and changes detector have Docker support:

**File Organizer** (`file-organizer/service.py`):
- Python 3.12-slim base image
- Volume mounts for input, archive, trash and config directories
- Sorts every 60 seconds by default (configurable from the dashboard on port 8310)

**YouTube Downloader** (`youtube-downloader/Program.cs`):
- .NET 8 runtime base image
- Pre-installed yt-dlp and ffmpeg dependencies
- Volume mounts for downloads directory

**Changes Detector** (`changes-detector/docker-compose.yml`):
- Uses ghcr.io/dgtlmoon/changedetection.io image
- Persistent data storage via named volume
- Configurable environment variables for timezone, logging, and monitoring settings
- Optional Chrome browser support for JavaScript-heavy websites
- Web interface on port 8300

## NAS Deployment

### Target Environment
- **Hardware**: Synology DS423 (AMD Ryzen R1600)
- **OS**: DSM 7.x
- **Container runtime**: Container Manager (Synology's Docker package)
- **Local IP**: see `NAS_IP` in root `.env` (copy from `.env.example`)
- **Timezone**: see `TZ` in `.env` files (IANA format)

### Synology Path Conventions
- All shared folders live under `/volume1/` (primary storage volume)
- Docker project files: `/volume1/docker/<project-name>/`
- Common shared folders: `/volume1/Assets/`, `/volume1/homes/`, `/volume1/docker/`
- USB drives mount at `/volumeUSB1/`, `/volumeUSB2/`

### Deploying Services via SSH + CLI

Containers are managed via SSH and `docker compose` CLI. The Container Manager GUI (DSM web UI) can be used to monitor containers (start/stop/logs) but **do not mix CLI and GUI management** on the same container — it can cause config mismatches.

```sh
# SSH into NAS (key auth configured — see NAS_USER and NAS_IP in .env.example)
ssh $NAS_USER@$NAS_IP

# Docker binary location (not in default PATH)
/usr/local/bin/docker compose up -d
/usr/local/bin/docker compose logs -f
/usr/local/bin/docker ps
```

**Deploying from local machine:**
```sh
# Copy project files to NAS
scp -O <local-files> $NAS_USER@$NAS_IP:/volume1/docker/<project-name>/

# SSH in and start
ssh $NAS_USER@$NAS_IP
cd /volume1/docker/<project-name>
/usr/local/bin/docker compose up -d --build
```

**Note:** `docker` is at `/usr/local/bin/docker` on the NAS — it's not in the default PATH for non-root users. Use the full path or add it to your shell profile.

### File-Organizer Deployment
The file-organizer has a `docker-compose.yml` with env var defaults:
- **Input**: `/volume1/Assets/Photos/Photosync` (recursive scan of subfolders)
- **Output**: `/volume1/Assets/Photos/Archive` (organized into `YYYY/MM` structure; backed up to Backblaze, which has the daily upload cap)
- **Trash**: `./trash` next to the compose file (must stay outside the archive and out of the Backblaze task)
- **Config**: `./config` next to the compose file
- Deploy the project folder into the NAS `docker` shared folder (check which volume it is on before using `/volume1/docker/...` paths)
- **Dashboard**: port 8310; set `DASHBOARD_PASSWORD` in `.env`

```sh
# Deploy on NAS
cd /volume1/docker/file-organizer
# Optionally create .env from .env.example to override paths
docker compose up -d

# Check logs
docker logs file-organizer
```

### Secure Remote Access (Tailscale)

Tailscale is recommended for secure remote access — zero port forwarding, works behind CGNAT, free for personal use.

**Setup:**
1. Install Tailscale from Synology Package Center (DSM 7.x native package)
2. Authenticate: `sudo tailscale up`
3. Optional subnet routing: `sudo tailscale up --advertise-routes=$NAS_SUBNET`
4. Access from anywhere: `ssh $NAS_USER@<tailscale-ip>` or `ssh $NAS_USER@<nas-hostname>` (MagicDNS)

**Alternatives** (if Tailscale doesn't fit):
- **Synology VPN Server** (OpenVPN/L2TP) — requires port forwarding
- **Cloudflare Tunnel** — zero open ports, runs as a container, good for web services
- **Synology QuickConnect** — DSM web UI only, no SSH/CLI access
- **DDNS + HTTPS** — Let's Encrypt via DSM, requires port forwarding

### NAS Best Practices

**Container management:**
- Always use `docker compose` (not bare `docker run`) for reproducibility
- Pin image versions in production (e.g., `python:3.9-slim`), use `:latest` only for testing
- Set `restart: unless-stopped` on all services
- Configure log rotation on every service to prevent filling the volume:
  ```yaml
  logging:
    driver: "json-file"
    options:
      max-size: "10m"
      max-file: "3"
  ```
- Use `.env` files for paths and secrets, never hard-code Synology paths in compose files
- Use `TZ` environment variable consistently across all services (set in each project's `.env`)
- Run containers as non-root when possible (`user: "1026:100"` for Synology default user UID:GID)

**Testing and deployment:**
- Test containers locally before deploying to NAS
- Keep compose files in this repo, deploy by copying to `/volume1/docker/<project>/`
- Monitor container health via Container Manager UI or `docker ps` / `docker logs`

**Security:**
- SSH hardening: change default port (e.g., 2222), use key-only auth, disable password login
- Enable 2FA in DSM: Control Panel → User & Group → Advanced → 2-Factor Authentication
- Enable auto-block for failed logins: Control Panel → Security → Account
- Configure DSM firewall: Control Panel → Security → Firewall (deny all, allow specific ports)
- Keep DSM and all packages updated
- Never expose SSH or DSM directly to the internet — use Tailscale or VPN

**Backups:**
- Back up `/volume1/docker/` regularly using Hyper Backup
- Include compose files, `.env` files, and persistent data volumes
- Test restores periodically

### YouTube Download Features
The YouTube downloader (`youtube-downloader/Program.cs`) provides:
- **Playlist Support**: Automatically detects playlist URLs and downloads all videos sequentially with progress tracking and summary report
- **Item Selection**: Download specific playlist items by index (`--items 3`), multiple (`--items 1,3,5`), range (`--items 2-7`), or combined (`--items 1,3-5,8`)
- **Pacing**: `--delay <seconds>` sets the base pause between playlist videos (default 60, +/-25% random jitter) to avoid YouTube's "confirm you're not a bot" block on long runs
- **Browser Cookies**: `--cookies-from-browser <browser>` passes cookies to yt-dlp (e.g. `chrome`, `firefox`, `safari`); for Arc use `chrome:<profile path>`
- **Cookies File**: `--cookies <file>` passes a Netscape-format `cookies.txt` to yt-dlp (use when browser cookie decryption fails, e.g. Arc, for age-restricted videos); errors if the file is missing or combined with `--cookies-from-browser`. `cookies.txt` is a secret: never commit it (gitignored)
- **Bot-block Stop**: `--max-consecutive-failures <n>` stops a playlist after n consecutive "not a bot" failures and exits 2 (age-gate and other failures don't count)
- **Prolonged Jobs**: `youtube-downloader/prolonged/prolonged.sh` runs a playlist in batches via a LaunchAgent (install/uninstall/status/missing); see `youtube-downloader/prolonged/README.md`
- **Smart Quality Selection**: Downloads highest quality video format available
- **Multi-Language Audio**: Automatically detects and downloads best audio track for each unique language with proper track titles
- **Popular Subtitles**: Downloads English subtitles only (`en`, manual or auto-generated); extra languages trigger HTTP 429 throttling
- **Rate Limiting**: Built-in delays and retry logic to handle YouTube's rate limiting (HTTP 429 errors)
- **Duplicate Prevention**: Skips downloads if video already exists in output directory
- **Organized Output**: Creates unique folders per video using video ID extraction
- **Temporary Downloads**: Uses temp directory during download then moves to final location
- **MKV Container**: Merges all tracks into single MKV file with embedded subtitles and metadata
- **Clean Output**: Automatically removes temporary files and standalone subtitle files after embedding

#### Dependencies
- Requires `yt-dlp` to be installed and available in PATH
- Requires `deno` JavaScript runtime (used by yt-dlp for YouTube extraction)
- Requires the `yt-dlp-ejs` challenge solver (`pip install -U "yt-dlp[default]"`); without it, logged-in (`--cookies`) requests only return image formats
- Requires `ffmpeg` to be installed and available in PATH (for video/audio processing and metadata)
- .NET 8 runtime
- Cross-platform compatibility (Windows, macOS, Linux)