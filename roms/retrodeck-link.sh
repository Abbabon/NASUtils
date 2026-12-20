#!/bin/bash
# Point RetroDECK (Steam Deck) at the Syncthing-synced folders on its SD card:
#   SD/sync/roms/<System>  -> SD/retrodeck/roms/<system>  (link per system, names mapped below)
#   SD/sync/bios           -> SD/retrodeck/bios           (link per missing file)
#   SD/sync/RT-Saves, RT-States -> RetroDECK's RetroArch save/state dirs, sorted by core
#   SD/sync/roms/thumbnails/<playlist>/Named_Boxarts -> ES-DE covers (link per ROM)
# Run on the Deck. Safe to re-run. Usage: retrodeck-link.sh [--apply]   (default is a dry run)
set -euo pipefail
SD=$(sed -n 's/.*"sdcard": "\(.*\)".*/\1/p' ~/.var/app/net.retrodeck.retrodeck/config/retrodeck/retrodeck.json)
RD=$SD/retrodeck; S=$SD/sync
BAK=$RD/backups/pre-sync-links/roms
run() { if [ "${1:-}" = --apply ]; then shift; "$@"; else shift; echo "  would: $*"; fi; }
MODE=${1:-}

# synced folder | RetroDECK (ES-DE) system folder | box art playlist(s) under sync/roms/thumbnails (see scrapeBoxart.py)
MAP='3DO|3do|The 3DO Company - 3DO
3DS|n3ds|Nintendo - Nintendo 3DS
Atari2600|atari2600|Atari - 2600
Atari5200|atari5200|Atari - 5200
Atari7800|atari7800|Atari - 7800
AtariLynx|atarilynx|Atari - Lynx
CPS1|cps1|FBNeo - Arcade Games
CPS2|cps2|FBNeo - Arcade Games
CPS3|cps3|FBNeo - Arcade Games
Dos|dos|DOS
Dreamcast|dreamcast|Sega - Dreamcast
FBA|fba|
GB|gb|Nintendo - Game Boy;Nintendo - Game Boy Color
GBA|gba|Nintendo - Game Boy Advance
GBC|gbc|Nintendo - Game Boy Color
GC|gc|Nintendo - GameCube
GameGear|gamegear|Sega - Game Gear
MAME|mame|MAME
MD|megadrive|Sega - Mega Drive - Genesis
MSX|msx|Microsoft - MSX
MasterSystem|mastersystem|Sega - Master System - Mark III
N64|n64|Nintendo - Nintendo 64
NDS|nds|Nintendo - Nintendo DS
NES|nes|Nintendo - Nintendo Entertainment System
NeoGeo|neogeo|FBNeo - Arcade Games
NeoGeoPocket|ngp|SNK - Neo Geo Pocket
NeoGeoPocketColor|ngpc|SNK - Neo Geo Pocket Color
PCEngine|pcengine|NEC - PC Engine - TurboGrafx 16
PS1|psx|Sony - PlayStation
PS2|ps2|Sony - PlayStation 2
PSP|psp|Sony - PlayStation Portable
Pico 8|pico8|PICO-8
SNES|snes|Nintendo - Super Nintendo Entertainment System
Sega Saturn|saturn|Sega - Saturn
Sega32x|sega32x|Sega - 32X
SegaCD|segacd|Sega - Mega-CD - Sega CD
SegaSG1000|sg-1000|Sega - SG-1000
Switch|switch|
VARCADE|arcade|FBNeo - Arcade Games
VirtualBoy|virtualboy|Nintendo - Virtual Boy
Wii|wii|Nintendo - Wii
Wonderswan|wonderswan|Bandai - WonderSwan
WonderswanColor|wonderswancolor|Bandai - WonderSwan Color'

echo "ROMs:"
while IFS='|' read -r src dst _; do
  [ -d "$S/roms/$src" ] || { echo "  skip $src (missing)"; continue; }
  [ -L "$RD/roms/$dst" ] && { echo "  ok   $dst (already linked)"; continue; }
  # RetroDECK's stub holds only systeminfo.txt + .directory; keep it in backups
  [ -d "$RD/roms/$dst" ] && run "$MODE" mkdir -p "$BAK" && run "$MODE" mv "$RD/roms/$dst" "$BAK/$dst"
  run "$MODE" ln -s "../../sync/roms/$src" "$RD/roms/$dst"
done <<< "$MAP"

# BIOS: link every synced file RetroDECK doesn't already have; its own files win.
echo "BIOS:"
if [ "$MODE" = --apply ]; then
  # RetroDECK links some emulator subfolders (pcsx2/memcards...) elsewhere; cp can't merge into those, theirs win
  cp -rsn "$S/bios/." "$RD/bios/" 2> >(grep -v "cannot overwrite non-directory" >&2) || true
  # Flycast reads bios/dc/, the synced Dreamcast BIOS sits at the bios root
  for f in dc_boot.bin dc_flash.bin; do [ -e "$RD/bios/dc/$f" ] || ln -s "$S/bios/$f" "$RD/bios/dc/$f"; done
  echo "  linked $(find "$RD/bios" -type l -lname "$S/bios/*" | wc -l) files"
else
  n=0; while IFS= read -r f; do [ -e "$RD/bios/${f#$S/bios/}" ] || n=$((n+1)); done < <(find "$S/bios" -type f)
  echo "  would link $n of $(find "$S/bios" -type f | wc -l) synced files (rest already exist in RetroDECK)"
fi

# Saves: RetroDECK's RetroArch uses the synced folders, sorted by core like the standalone RetroArch
echo "Saves:"
CFG=~/.var/app/net.retrodeck.retrodeck/config/retroarch/retroarch.cfg
if [ "$MODE" = --apply ]; then
  [ -e "$CFG.pre-sync-links" ] || cp "$CFG" "$CFG.pre-sync-links"
  sed -i -e "s|^savefile_directory = .*|savefile_directory = \"$S/RT-Saves\"|" \
         -e "s|^savestate_directory = .*|savestate_directory = \"$S/RT-States\"|" \
         -e 's#^sort_save\(files\|states\)_enable = .*#sort_save\1_enable = "true"#' \
         -e 's#^sort_save\(files\|states\)_by_content_enable = .*#sort_save\1_by_content_enable = "false"#' "$CFG"
fi
grep -E '^(savefile_directory|savestate_directory|sort_save)' "$CFG" | sed 's/^/  /'

# Covers: ES-DE wants downloaded_media/<system>/covers/<ROM path without extension>.png, the
# RetroArch art is thumbnails/<playlist>/Named_Boxarts/<ROM name, &*:`"<>?\| as _>.png
echo "Covers:"
MEDIA=$(sed -n 's/.*"downloaded_media_path": "\(.*\)".*/\1/p' ~/.var/app/net.retrodeck.retrodeck/config/retrodeck/retrodeck.json)
total=0
link() { [ -e "$2" ] || [ -L "$2" ] && return; n=$((n+1)); [ "$MODE" != --apply ] || { mkdir -p "${2%/*}"; ln -s "$1" "$2"; }; }
while IFS='|' read -r src dst pls; do
  [ -n "$pls" ] && [ -d "$S/roms/$src" ] || continue
  n=0
  while IFS= read -r f; do
    rel=${f#"$S/roms/$src/"}; stem=${rel%.*}; base=${stem##*/}; name=${base//[\&\*:\`\"<>?\\|]/_}
    art=; IFS=';' read -ra list <<< "$pls"
    for pl in "${list[@]}"; do [ -e "$S/roms/thumbnails/$pl/Named_Boxarts/$name.png" ] && { art=$S/roms/thumbnails/$pl/Named_Boxarts/$name.png; break; }; done
    [ -n "$art" ] || continue
    link "$art" "$MEDIA/$dst/covers/$stem.png"
    # a game in its own folder (SNES/Game (U)/Game (U).smc) shows as a folder entry: cover it too
    [ "$rel" != "${rel%/*}" ] && link "$art" "$MEDIA/$dst/covers/${rel%/*}.png"
  done < <(find "$S/roms/$src" -type f ! -path '*/@eaDir/*' ! -path '*/Imgs/*')
  [ $n -gt 0 ] && echo "  $dst: $n" && total=$((total+n))
done <<< "$MAP"
echo "  total: $total"
