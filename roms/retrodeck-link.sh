#!/bin/bash
# Point RetroDECK (Steam Deck) at the Syncthing-synced folders on its SD card:
#   SD/sync/roms/<System>  -> SD/retrodeck/roms/<system>  (link per system, names mapped below)
#   SD/sync/bios           -> SD/retrodeck/bios           (link per missing file)
#   SD/sync/RT-Saves, RT-States -> RetroDECK's RetroArch save/state dirs, sorted by core
# Run on the Deck. Safe to re-run. Usage: retrodeck-link.sh [--apply]   (default is a dry run)
set -euo pipefail
SD=$(sed -n 's/.*"sdcard": "\(.*\)".*/\1/p' ~/.var/app/net.retrodeck.retrodeck/config/retrodeck/retrodeck.json)
RD=$SD/retrodeck; S=$SD/sync
BAK=$RD/backups/pre-sync-links/roms
run() { if [ "${1:-}" = --apply ]; then shift; "$@"; else shift; echo "  would: $*"; fi; }
MODE=${1:-}

# synced folder | RetroDECK (ES-DE) system folder
MAP='3DO|3do
3DS|n3ds
Atari2600|atari2600
Atari5200|atari5200
Atari7800|atari7800
AtariLynx|atarilynx
CPS1|cps1
CPS2|cps2
CPS3|cps3
Dos|dos
Dreamcast|dreamcast
FBA|fba
GB|gb
GBA|gba
GBC|gbc
GC|gc
GameGear|gamegear
MAME|mame
MD|megadrive
MSX|msx
MasterSystem|mastersystem
N64|n64
NDS|nds
NES|nes
NeoGeo|neogeo
NeoGeoPocket|ngp
NeoGeoPocketColor|ngpc
PCEngine|pcengine
PS1|psx
PS2|ps2
PSP|psp
Pico 8|pico8
SNES|snes
Sega Saturn|saturn
Sega32x|sega32x
SegaCD|segacd
SegaSG1000|sg-1000
Switch|switch
VARCADE|arcade
VirtualBoy|virtualboy
Wii|wii
Wonderswan|wonderswan
WonderswanColor|wonderswancolor'

echo "ROMs:"
while IFS='|' read -r src dst; do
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
