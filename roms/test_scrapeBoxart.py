"""Self-check for scrapeBoxart.py, no network: python test_scrapeBoxart.py"""
import tempfile
from pathlib import Path

import scrapeBoxart as s


def match(rom, *art):
    return s.best_match(rom, set(art), s.index_art(art))


dk = ("Donkey Kong 64 (USA) (Demo) (Kiosk)", "Donkey Kong 64 (Europe) (En,Fr,De,Es)",
      "Donkey Kong 64 (Japan)", "Donkey Kong 64 (USA)")
assert match("Donkey Kong 64 (U) [!]", *dk) == "Donkey Kong 64 (USA)"
assert match("Donkey Kong 64 (E) [!]", *dk) == "Donkey Kong 64 (Europe) (En,Fr,De,Es)"
assert match("Donkey Kong 64", *dk) == "Donkey Kong 64 (USA)"
assert match("1080 Snowboarding (JU) [!]", "1080 Snowboarding (Europe)", "1080 Snowboarding (Japan, USA)") \
    == "1080 Snowboarding (Japan, USA)"
assert match("The Legend of Zelda The Wind Waker", "Legend of Zelda, The - The Wind Waker (USA)")
assert match("0088 - Advance Wars - Dual Strike (USA)", "Advance Wars - Dual Strike (USA, Australia)")
assert match("Track & Field (U)", "Track _ Field (USA)") == "Track _ Field (USA)"
assert match("Mega Man 2 (U)", "Mega Man (USA)", "Mega Man 3 (USA)") is None
assert match("Mega Man III", "Mega Man 3 (USA)", "Mega Man X (USA)") == "Mega Man 3 (USA)"
assert match("Mega Man 10", "Mega Man X (USA)") is None
assert match("Wave Race 64 (U)", "Wave Race 64 - Kawasaki Jet Ski (USA)")
assert match("World is Not Enough, The (U)", "007 - The World Is Not Enough (USA)")
assert match("Castlevania (U)", "Castlevania - Bloodlines (USA)", "Castlevania - Legends (USA)") is None  # ambiguous
assert match("Pokemon Red", "Pokemon - Red Version (USA, Europe) (SGB Enhanced)")
assert match("[!]", "(USA)") is None  # empty titles must not match each other

with tempfile.TemporaryDirectory() as t:
    root = Path(t)
    (root / "MAME/Imgs").mkdir(parents=True)
    for f in ("MAME/a&b.zip", "MAME/readme.txt", "MAME/._a&b.zip"):
        (root / f).write_bytes(b"rom")
    (root / "MAME/Imgs/a&b.png").write_bytes(s.PNG + b"1")
    out = root / "thumbnails/MAME/Named_Boxarts"
    assert s.scrape(root, "MAME", True) == 0 and not out.exists()  # dry run writes nothing
    assert s.scrape(root, "MAME", False) == 0
    assert sorted(p.name for p in out.iterdir()) == ["a&b.png", "a_b.png"]
    (out / "a&b.png").write_bytes(b"mine")
    (out / "a_b.png").unlink()
    s.scrape(root, "MAME", False)
    assert (out / "a&b.png").read_bytes() == b"mine" and (out / "a_b.png").exists()  # never overwrites

    disc = root / "PS1/Game"
    disc.mkdir(parents=True)
    for f in ("Game.cue", "Game (Track 1).bin"):
        (disc / f).touch()
    assert s.rom_names(root / "PS1") == ["Game"]

label = "\n".join(["0" * 127 + "8"] + ["v" * 128] * 127)  # black with one red pixel, then secret orange
img = s.pico_label(f"__gfx__\n00\n__label__\n{label}\n__sfx__\n", scale=1)
assert img.startswith(s.PNG) and img.endswith(b"IEND\xaeB`\x82")
raw = s.zlib.decompress(img[img.index(b"IDAT") + 4:img.index(b"IEND") - 8])
assert len(raw) == 128 * (1 + 128 * 3) and raw[1 + 127 * 3:1 + 128 * 3] == bytes(s.PICO[8])
assert raw[(1 + 128 * 3) + 1:(1 + 128 * 3) + 4] == bytes(s.PICO[31])
assert s.pico_label("__gfx__\n00\n") is None

with tempfile.TemporaryDirectory() as t:
    pico = Path(t) / "Pico 8"
    pico.mkdir()
    for f in ("a.p8", "b.p8.png", "Thumbs.db"):
        (pico / f).write_bytes(s.PNG)
    assert s.rom_names(pico) == ["a", "b.p8"]  # ES-DE and RetroArch name .p8.png art "b.p8.png"
    assert s.pico_art(pico, "b.p8", False)() == s.PNG

print("ok")
