# NASUtils

A collection of utilities for personal NAS management, organized into focused sub-projects for file organization, archive creation, ROM management, and YouTube video downloading.

## Project Structure

The repository is organized into specialized sub-projects:

- **`file-organizer/`** - File organization daemon with Docker support
- **`youtube-downloader/`** - YouTube video downloader with multi-language audio
- **`video-converter/`** - Video format and codec conversion tools
- **`video-editor/`** - Video editing utilities (speed, etc.)
- **`cbz-creator/`** - Comic book archive (CBZ) creation utility
- **`playlist-cleanup/`** - Playlist file cleanup tool
- **`roms/`** - ROM file management suite
- **`changes-detector/`** - Website change monitoring service

## File Organizer (`file-organizer/`)

Daemon process that continuously organizes files by date into YYYY/MM directory structure, with a web dashboard (port 8310) for the largest and newest files, preview, delete-to-trash, and pausing/configuring the sorter. See [file-organizer/README.md](file-organizer/README.md).

### Docker Commands

```sh
# Build the image
cd file-organizer
docker build -t file-organizer .

# Run container locally
docker run -d --name file-organizer-container \
  -v /path/to/input:/input_directory \
  -v /path/to/output:/output_parent_directory \
  file-organizer
```

### Direct Usage

```sh
python file-organizer/filesOrganizer.py /input_directory /output_parent_directory
```

## YouTube Downloader (`youtube-downloader/`)

C# .NET 8 console application that downloads highest quality video with multi-language audio tracks and popular subtitles.

### Features

- **Playlist Support**: Automatically detects playlist URLs and downloads all videos with numbered filenames and progress tracking
- **Item Selection**: Download specific playlist items by index, range, or combination (e.g. `--items 1,3-5,8`)
- **Smart Quality Selection**: Downloads highest quality video format available
- **Multi-Language Audio**: Automatically detects and downloads best audio track for each unique language with proper track titles
- **Popular Subtitles**: Downloads subtitles for 12 popular languages to avoid hundreds of auto-generated tracks
- **Rate Limiting**: Built-in delays and retry logic to handle YouTube's rate limiting (auto-retries without subtitles on 429 errors)
- **Duplicate Prevention**: Skips downloads if video already exists
- **Organized Output**: Creates unique folders per video using video ID; playlists grouped into a folder by playlist ID with numbered files
- **MKV Container**: Merges all tracks into single file with embedded subtitles and metadata
- **Clean Output**: Automatically removes temporary files and standalone subtitle files after embedding

### Requirements

- `yt-dlp` installed and available in PATH
- `ffmpeg` installed and available in PATH (for video/audio processing and metadata)
- .NET 8 runtime

### Usage

```sh
# Download a single video
cd youtube-downloader && dotnet run "https://youtube.com/watch?v=VIDEO_ID" [output_directory]

# Download all videos from a playlist
cd youtube-downloader && dotnet run "https://youtube.com/playlist?list=PLAYLIST_ID" [output_directory]

# Download specific playlist items
cd youtube-downloader && dotnet run "https://youtube.com/playlist?list=PLAYLIST_ID" --items 3        # single
cd youtube-downloader && dotnet run "https://youtube.com/playlist?list=PLAYLIST_ID" --items 1,3,5    # multiple
cd youtube-downloader && dotnet run "https://youtube.com/playlist?list=PLAYLIST_ID" --items 2-7      # range
cd youtube-downloader && dotnet run "https://youtube.com/playlist?list=PLAYLIST_ID" --items 1,3-5,8  # combined
```

If no output directory is specified, downloads to `youtube-downloader/downloads/` folder.

## Video Converter (`video-converter/`)

Converts videos to QuickTime-friendly formats, smart about existing codecs.

### Usage

```sh
# Convert to .mov (probes source, re-encodes if needed, preserves if H.264)
video-converter/to-mov.sh input.mkv
video-converter/to-mov.sh input.mkv output.mov
video-converter/to-mov.sh input.mkv --crf 16      # higher quality
video-converter/to-mov.sh /path/to/folder         # batch-convert directory
```

Useful for YouTube downloads (often AV1 in `.mkv`) that won't open in QuickTime.

## Video Editor (`video-editor/`)

Tools for editing video properties. Currently includes speed adjustment.

### Speed Change

Re-time a video by a speed factor (2 = twice as fast, 0.5 = half speed). Pitch is preserved via audio tempo adjustment.

```sh
# Make a video faster or slower
video-editor/speed.sh clip.mp4 2                 # 2x speed -> clip_2x.mp4
video-editor/speed.sh clip.mp4 0.5               # half speed
video-editor/speed.sh clip.mp4 8 --mute          # 8x timelapse, no audio
video-editor/speed.sh /path/to/folder 2          # batch-retime directory
```

Options: `--mute` (drop audio), `--crf N` (quality, default 18), `--preset NAME` (encode speed).

## Other Utilities

### CBZ Creator (`cbz-creator/`)
```sh
python cbz-creator/cbzify.py /path/to/comic/directories
```
Recursively converts image directories into CBZ comic book archives.

### Playlist Cleanup (`playlist-cleanup/`)
```sh
python playlist-cleanup/playlist_cleanup.py /playlist/directory "prefix_to_remove"
```
Cleans playlist files by removing path prefixes with backup creation.

### ROM Management (`roms/`)
```sh
# Count ROM files by extension
python roms/countRoms.py /rom/directory .nes .smc .iso

# Organize ROMs by system
python roms/organizeRoms.py /mixed/rom/directory

# Extract all ZIP files recursively
python roms/unzipRoms.py /rom/directory

# Fill one shared box art folder (all systems, or only the named ones)
python roms/scrapeBoxart.py /rom/directory --dry-run
python roms/scrapeBoxart.py /rom/directory N64 "Sega Saturn"
```

#### Box art for RetroArch and Daijishou

`scrapeBoxart.py` writes `thumbnails/<RetroArch playlist>/Named_Boxarts/<ROM filename>.png` inside the ROM directory, so it syncs with the ROMs. Art comes from [libretro-thumbnails](https://github.com/libretro-thumbnails/libretro-thumbnails), matched by title and region, or from a system's own `Imgs/` folder. PICO-8 carts use their own art: a `.p8.png` cart is the image, else the cart image from the [Lexaloffle BBS](https://www.lexaloffle.com/bbs/?cat=7) (the filename as a cart id, else the newest `<name>-N`), else the label stored in the `.p8` file. Re-running only fills gaps and lists ROMs with no match. Existing images are never overwritten, so fix a wrong or missing one by saving a PNG under the ROM's filename.

- **RetroArch** (1.17+): set Settings > Directory > Thumbnails to the `thumbnails` folder. Playlist names must match its subfolders. Do not run the playlist thumbnail downloader, which overwrites custom art.
- **Daijishou**: for each platform, choose Edit > Import Preview Media and select that playlist's `Named_Boxarts` folder. Import again after adding games.

- **No match**: rename the ROM closer to its No-Intro title, or save a cover by hand. The [LaunchBox Games Database](https://gamesdb.launchbox-app.com) is a good source for ROM hacks, prototypes and homebrew.

ROM folder names map to playlists in `SYSTEMS` at the top of the script; edit it to match your library. A full run makes about 30 GitHub API calls against an anonymous limit of 60 per hour, so set `GITHUB_TOKEN` if you run it repeatedly. Self-check: `cd roms && python test_scrapeBoxart.py`.

#### RetroDECK on the Steam Deck

`roms/retrodeck-link.sh` runs on the Steam Deck and points RetroDECK at the Syncthing-synced `sync/roms`, `sync/bios`, `sync/RT-Saves` and `sync/RT-States` on the SD card, so nothing is copied. ROM folders are linked per system (`SNES` -> `snes`, `PS1` -> `psx`), BIOS files RetroDECK lacks are linked, RetroDECK's RetroArch saves into the synced folders sorted by core, like a standalone RetroArch, and the box art from `scrapeBoxart.py` is linked into ES-DE's `downloaded_media/<system>/covers/`, the layout ES-DE reads (one link per ROM, plus one per game folder). Replaced folders go to `retrodeck/backups/pre-sync-links/`, the old `retroarch.cfg` to `retroarch.cfg.pre-sync-links`.

```sh
~/bin/retrodeck-link.sh           # dry run: prints what it would link
~/bin/retrodeck-link.sh --apply   # re-run after adding BIOS files or box art, or a RetroDECK update
```

Saves only carry over when RetroDECK runs the same core that made them, since RetroArch files saves by core name. Pick the matching core in ES-DE (Other Settings > Alternative Emulators); standalone emulators such as DuckStation keep their own saves.

- **`changes-detector/`** - Website change monitoring service

## Changes Detector (`changes-detector/`)

Website change monitoring service using changedetection.io with Docker support.

### Docker Commands

```sh
# Start the service
cd changes-detector
docker compose up -d

# View logs
docker compose logs -f

# Stop the service
docker compose down
```

Access the web interface at `http://<NAS_IP>:8300` (set `NAS_IP` in `changes-detector/.env`).

## NAS Deployment

Services are deployed to a **Synology DS423** running DSM 7.x via **SSH + CLI** (`docker compose`). The Container Manager GUI can monitor containers but should not be used to edit CLI-deployed services.

> **Setup:** Copy `.env.example` to `.env` at the repo root and fill in `NAS_IP`, `NAS_USER`, and `NAS_SUBNET`. Commands below reference these variables.

### Deploying file-organizer

The file-organizer monitors `/volume1/Assets/Photos/Photosync` (including subfolders) and organizes files by date into `/volume1/Assets/Photos/Archive/YYYY/MM/`. It also serves a dashboard on port 8310 (largest/new files, preview, delete to trash, pause/configure the sorter).

```sh
# Copy project files to NAS (use -O flag for Synology SCP compatibility)
scp -O -r file-organizer/docker-compose.yml file-organizer/.env.example file-organizer/Dockerfile \
  file-organizer/filesOrganizer.py file-organizer/library.py file-organizer/service.py \
  file-organizer/static \
  $NAS_USER@$NAS_IP:/volume1/docker/file-organizer/

# SSH into NAS and deploy
ssh $NAS_USER@$NAS_IP
cd /volume1/docker/file-organizer

# Create .env and set DASHBOARD_PASSWORD (the dashboard can delete files) and TZ
cp -n .env.example .env
mkdir -p trash config

/usr/local/bin/docker compose up -d --build
/usr/local/bin/docker logs file-organizer
```

See `file-organizer/README.md` for the dashboard, trash and Backblaze notes.

Other services (changes-detector, immich) follow the same pattern — each has its own `docker-compose.yml`.

> **Note:** `docker` is at `/usr/local/bin/docker` on the NAS and is not in the default PATH for non-root users.

### Secure Remote Access

**Tailscale** (recommended) provides zero-config VPN access with no port forwarding:

1. Install Tailscale from Synology Package Center
2. Authenticate: `sudo tailscale up`
3. Optional subnet routing: `sudo tailscale up --advertise-routes=$NAS_SUBNET`
4. Connect from anywhere: `ssh $NAS_USER@<tailscale-ip>` or use MagicDNS (`ssh $NAS_USER@<nas-hostname>`)

Alternatives: Synology VPN Server (OpenVPN), Cloudflare Tunnel, DDNS + HTTPS.

### Best Practices

- Use `docker compose` for all deployments — never bare `docker run`
- Configure **log rotation** on every service (`max-size: 10m`, `max-file: 3`) to prevent filling the volume
- Use `.env` files for paths and secrets, keep `.env.example` in the repo
- Set `restart: unless-stopped` and `TZ` (from `.env`) on all services
- Pin image versions in production, use `:latest` only for testing
- **SSH hardening**: custom port, key-only auth, disable password login
- **Enable 2FA** and auto-block for failed logins in DSM Control Panel
- **Never expose SSH/DSM directly** to the internet — use Tailscale or VPN
- **Back up** `/volume1/docker/` regularly with Hyper Backup
- Test containers locally before deploying to NAS