#!/usr/bin/env python3
"""Fill one shared box art folder for a ROM library, usable by RetroArch and Daijishou.

Usage: scrapeBoxart.py ROM_DIR [SYSTEM ...] [--dry-run]
       SYSTEM is a folder name under ROM_DIR (default: every known one).

Writes ROM_DIR/thumbnails/<RetroArch playlist>/Named_Boxarts/<ROM filename>.png from the
libretro-thumbnails repos, or from the system's own Imgs/ folder when it has one. PICO-8 carts
use their own art: a .p8.png cart is the image, else the cart image from the Lexaloffle BBS, else
the label stored in the .p8 file. Never touches
ROMs and never overwrites art: to fix a wrong or missing image, drop in a PNG named like the ROM.
A full run makes about 30 GitHub API calls (limit 60/hour); set GITHUB_TOKEN if you hit the limit.
"""
import argparse
import http.client
import json
import os
import struct
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
import zlib
from pathlib import Path

ARCADE = "FBNeo - Arcade Games"
SYSTEMS = {  # ROM folder -> RetroArch playlist (also the libretro-thumbnails repo, with "_" for " ")
    "3DO": "The 3DO Company - 3DO",
    "3DS": "Nintendo - Nintendo 3DS",
    "Atari2600": "Atari - 2600",
    "Atari5200": "Atari - 5200",
    "Atari7800": "Atari - 7800",
    "AtariLynx": "Atari - Lynx",
    "CPS1": ARCADE,
    "CPS2": ARCADE,
    "CPS3": ARCADE,
    "Dos": "DOS",
    "Dreamcast": "Sega - Dreamcast",
    "GB": "Nintendo - Game Boy",
    "GBA": "Nintendo - Game Boy Advance",
    "GBC": "Nintendo - Game Boy Color",
    "GC": "Nintendo - GameCube",
    "GameGear": "Sega - Game Gear",
    "MAME": "MAME",
    "MD": "Sega - Mega Drive - Genesis",
    "MSX": "Microsoft - MSX",
    "MasterSystem": "Sega - Master System - Mark III",
    "N64": "Nintendo - Nintendo 64",
    "NDS": "Nintendo - Nintendo DS",
    "NES": "Nintendo - Nintendo Entertainment System",
    "NeoGeo": ARCADE,
    "NeoGeoPocket": "SNK - Neo Geo Pocket",
    "NeoGeoPocketColor": "SNK - Neo Geo Pocket Color",
    "PCEngine": "NEC - PC Engine - TurboGrafx 16",
    "Pico 8": "PICO-8",
    "PS1": "Sony - PlayStation",
    "PS2": "Sony - PlayStation 2",
    "PSP": "Sony - PlayStation Portable",
    "SNES": "Nintendo - Super Nintendo Entertainment System",
    "Sega Saturn": "Sega - Saturn",
    "Sega32x": "Sega - 32X",
    "SegaCD": "Sega - Mega-CD - Sega CD",
    "SegaSG1000": "Sega - SG-1000",
    "VARCADE": ARCADE,
    "VirtualBoy": "Nintendo - Virtual Boy",
    "Wii": "Nintendo - Wii",
    "Wonderswan": "Bandai - WonderSwan",
    "WonderswanColor": "Bandai - WonderSwan Color",
}
ALSO_SEARCH = {"GB": SYSTEMS["GBC"]}  # .gbc files kept in the GB folder
EXTS = set("""32x 3ds 7z a26 a52 a78 bin cci cdi chd cia cso cue fds gb gba gbc gcm gdi gen gg img iso lnx m3u
mdf mx1 mx2 n64 nds nes ngc ngp p8 pbp pce rar rom rvz sfc sg smc sms v64 vb wbfs ws wsc z64 zip""".split())
SKIP_DIRS = {"imgs", "media", "updates", "@eadir"}
NEOGEO_DAT = ("https://raw.githubusercontent.com/libretro/FBNeo/master/dats/"
              "FinalBurn Neo (ClrMame Pro XML, Neogeo only).dat")
PNG = b"\x89PNG\r\n\x1a\n"
BBS = "https://www.lexaloffle.com/bbs/cposts/{}/{}.p8.png"  # cart id, e.g. celeste-1: its first 2 chars
PICO = [(0, 0, 0), (29, 43, 83), (126, 37, 83), (0, 135, 81), (171, 82, 54), (95, 87, 79), (194, 195, 199),
        (255, 241, 232), (255, 0, 77), (255, 163, 0), (255, 236, 39), (0, 228, 54), (41, 173, 255),
        (131, 118, 156), (255, 119, 168), (255, 204, 170),  # 0-f, then the secret palette g-v
        (41, 24, 20), (17, 29, 53), (66, 33, 54), (18, 83, 89), (116, 47, 41), (73, 51, 59), (162, 136, 121),
        (243, 239, 125), (190, 18, 80), (255, 108, 36), (168, 231, 46), (0, 181, 67), (6, 90, 181),
        (117, 70, 101), (255, 110, 89), (255, 157, 129)]
ROMAN = ["", "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix"]
REGIONS = {"U": "USA", "E": "Europe", "J": "Japan", "W": "World"}
UNWANTED = re.compile(r"\((?:[^)]*\b)?(beta|proto|demo|sample|kiosk|pirate|unl|aftermarket|hack|alt)\b", re.I)


def scrub(name):
    """RetroArch replaces these characters with "_" before it looks for a thumbnail."""
    return re.sub(r'[&*/:`"<>?\\|]', "_", name)


def title_key(name):
    """'Legend of Zelda, The - X (U) [!]' and 'The Legend of Zelda - X (USA)' -> the same key."""
    s = re.sub(r"^\d{4} - ", "", name)  # NDS release numbers
    s = re.sub(r"[(\[].*", "", s).lower()
    s = re.sub(r"\bdis[ck] \d.*|\b(32x|ps2|version)\b|\bdisney's\b", "", s)
    s = re.sub(r"\b(the|an?|and)\b", "", s)
    s = re.sub(r"\b(iii|ii|iv|viii|vii|vi|v|ix)\b", lambda m: str(ROMAN.index(m[1])), s)  # not x: Mega Man X
    return re.sub(r"[^a-z0-9]", "", s)


def regions(name):
    found = set()
    for tag in re.findall(r"\(([^)]*)\)", name):
        if re.fullmatch(r"[UEJW]{1,3}", tag):
            found |= {REGIONS[c] for c in tag}
        found |= {r for r in REGIONS.values() if r in tag.split(", ")}
    return found


def index_art(art):
    """-> {title key: [art names]}, {key of the part before or after the first " - ": {title keys}}"""
    by_title, by_part = {}, {}
    for a in art:
        key = title_key(a)
        by_title.setdefault(key, []).append(a)
        for part in re.sub(r"[(\[].*", "", a).split(" - ", 1):
            by_part.setdefault(title_key(part), set()).add(key)
    return by_title, by_part


def best_match(rom, art, index):
    """Art name for a ROM name: exact, else same title with the closest region, else None."""
    if scrub(rom) in art:
        return scrub(rom)
    by_title, by_part = index
    want = regions(rom)
    order = ["USA", "World", "Europe", "Japan"]

    def rank(a):
        have = regions(a)
        return (bool(UNWANTED.search(a)) and not UNWANTED.search(rom), not (want & have),
                min((order.index(r) for r in have), default=9), len(a), a)

    key = title_key(rom)
    if key not in by_title and len(by_part.get(key, ())) == 1:  # "Wave Race 64" vs "Wave Race 64 - Kawasaki Jet Ski"
        key = next(iter(by_part[key]))
    return min(by_title.get(key, ()), key=rank, default=None) if key else None


def rom_names(folder):
    names = set()
    for dirpath, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS and not d.startswith(".")]
        exts = {f.rpartition(".")[2].lower() for f in files}
        for f in files:
            stem, _, ext = f.rpartition(".")
            ext = ext.lower()
            if f.startswith(".") or not (ext in EXTS or (ext == "md" and Path(folder).name == "MD")
                                         or f.lower().endswith(".p8.png")):  # PICO-8 cart, stem "x.p8"
                continue
            if ext in ("bin", "img") and exts & {"cue", "gdi", "ccd"}:
                continue  # disc tracks; the cue/gdi is the game
            names.add(stem)
    return sorted(names)


def get(url):
    req = urllib.request.Request(urllib.parse.quote(url, safe=":/"), headers={"User-Agent": "boxart-scraper"})
    if url.startswith("https://api.github.com/") and os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
    for attempt in range(3):
        try:
            return urllib.request.urlopen(req, timeout=60).read()
        except (OSError, http.client.HTTPException) as e:  # URLError, HTTPError, timeouts, cut-off bodies
            if attempt == 2 or 400 <= getattr(e, "code", 0) < 500:
                raise


def art_names(playlist):
    repo = playlist.replace(" ", "_")
    tree = json.loads(get(f"https://api.github.com/repos/libretro-thumbnails/{repo}/git/trees/master:Named_Boxarts"))
    if tree["truncated"]:
        print(f"  warning: GitHub cut the {playlist} art list short, some games may be missed")
    return {t["path"][:-4] for t in tree["tree"] if t["path"].endswith(".png")}


def fetch_art(playlist, name):
    base = f"https://raw.githubusercontent.com/libretro-thumbnails/{playlist.replace(' ', '_')}/master/Named_Boxarts/"
    data = get(base + name + ".png")
    for _ in range(3):  # aliases are git symlinks: the "image" is the target's filename
        if data.startswith(PNG) or len(data) > 300:
            break
        data = get(base + data.decode().strip())
    if not data.startswith(PNG) or b"IEND" not in data[-64:]:  # a few upstream files are broken
        raise ValueError("not a complete PNG")
    return data


def png(rows):
    """RGB rows -> PNG bytes."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = b"".join(b"\0" + bytes(c for px in row for c in px) for row in rows)
    head = struct.pack(">IIBBBBB", len(rows[0]), len(rows), 8, 2, 0, 0, 0)
    return PNG + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def pico_label(cart, scale=4):
    """The 128x128 label of a .p8 text cart as a PNG (scaled up, pixels kept sharp), or None."""
    m = re.search(r"^__label__\n((?:[0-9a-v]{128}\n){127}[0-9a-v]{128})", cart, re.M)
    if not m:
        return None
    return png([[PICO[int(c, 32)] for c in line for _ in range(scale)]
                for line in m[1].split() for _ in range(scale)])


def bbs_cart(stem):
    """(cart id, image) from the Lexaloffle BBS: the stem as a cart id, else the newest <name>-N."""
    def fetch(cart_id):
        try:
            return get(BBS.format(cart_id[:2], cart_id))
        except urllib.error.HTTPError:
            return None

    # celeste_2 is celeste2-0, xzero1.2 is xzero-3: drop "_" before dropping a version number
    for base in dict.fromkeys([stem, stem.replace("_", ""), re.sub(r"[-_]?\d+(?:[.-]\d+)*$", "", stem)]):
        if base and (data := fetch(base)):
            return base, data
        found = None
        for n in range(10):  # versions are numbered from 0 without gaps
            if not (data := fetch(f"{base}-{n}")):
                break
            found = f"{base}-{n}", data
        if found:
            return found
    return None


def pico_art(folder, rom, dry_run):
    """Loader for a PICO-8 cart's art, or None."""
    if (cart := folder / f"{rom}.png").exists():  # x.p8.png: the cart is the image
        return cart.read_bytes
    if found := bbs_cart(rom[:-3] if rom.endswith(".p8") else rom):  # no removesuffix: the NAS has 3.8
        if dry_run:
            print(f"  {rom}  ->  BBS {found[0]}")
        return lambda: found[1]
    path = folder / f"{rom}.p8"
    label = path.exists() and pico_label(path.read_text(errors="replace"))
    return (lambda: label) if label else None


def save(dest, rom, data):
    """RetroArch looks for the scrubbed name, Daijishou for the exact one; they differ for e.g. '&'."""
    for name in {rom, scrub(rom)}:
        path = dest / f"{name}.png"
        if not path.exists():
            tmp = dest / f".{name}.tmp"
            tmp.write_bytes(data)
            tmp.replace(path)


def scrape(rom_dir, system, dry_run):
    playlist = SYSTEMS[system]
    dest = rom_dir / "thumbnails" / playlist / "Named_Boxarts"
    roms = rom_names(rom_dir / system)
    todo = [r for r in roms if not all((dest / f"{n}.png").exists() for n in {r, scrub(r)})]
    if not todo:
        if roms:
            print(f"{system}: {len(roms)} ROMs, all have art")
        return 0

    local = {p.stem: p for p in (rom_dir / system / "Imgs").glob("*.png") if not p.name.startswith(".")}
    jobs = {r: local[r].read_bytes for r in todo if r in local}
    if system == "Pico 8":
        for r in todo:
            if r not in jobs and (art := pico_art(rom_dir / system, r, dry_run)):
                jobs[r] = art
    rest = [r for r in todo if r not in jobs and system != "Pico 8"]
    if rest:
        titles = {}
        if system == "NeoGeo":  # romsets have short names (mslug), art uses full titles
            titles = {g.get("name"): g.findtext("description") for g in ET.fromstring(get(NEOGEO_DAT)) if g.get("name")}
        for source in filter(None, [playlist, ALSO_SEARCH.get(system)]):
            art = art_names(source)
            index = index_art(art)
            for r in rest:
                match = r not in jobs and best_match(titles.get(r) or r, art, index)
                if match:
                    jobs[r] = lambda src=source, m=match: fetch_art(src, m)
                    if dry_run and match != scrub(r):
                        print(f"  {r}  ->  {match}")

    failed = []
    if not dry_run and jobs:
        dest.mkdir(parents=True, exist_ok=True)
        (rom_dir / "thumbnails" / ".nomedia").touch()  # keep box art out of Android galleries

        def run(item):
            try:
                save(dest, item[0], item[1]())
            except (OSError, ValueError, http.client.HTTPException) as e:
                failed.append(f"{item[0]} ({e})")

        with ThreadPoolExecutor(8) as pool:
            list(pool.map(run, jobs.items()))

    missing = [r for r in todo if r not in jobs]
    print(f"{system}: {len(roms)} ROMs, {len(roms) - len(todo)} already had art, "
          f"{len(jobs) - len(failed)} {'would be added' if dry_run else 'added'}, "
          f"{len(missing)} no match, {len(failed)} failed")
    for r in missing:
        print(f"  no match: {r}")
    for f in sorted(failed):
        print(f"  failed: {f}")
    return len(failed)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rom_dir", type=Path)
    ap.add_argument("systems", nargs="*", metavar="SYSTEM")
    ap.add_argument("--dry-run", action="store_true", help="show matches, write nothing")
    args = ap.parse_args()
    if not args.rom_dir.is_dir():
        ap.error(f"not a directory: {args.rom_dir}")
    present = [s for s in SYSTEMS if (args.rom_dir / s).is_dir()]
    if bad := set(args.systems) - set(present):
        ap.error(f"unknown or absent: {', '.join(sorted(bad))}. Available: {', '.join(present)}")
    failed = 0
    for system in args.systems or present:
        try:
            failed += scrape(args.rom_dir, system, args.dry_run)
        except (OSError, ValueError, http.client.HTTPException, ET.ParseError) as e:
            print(f"{system}: FAILED ({e})")
            failed += 1
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
