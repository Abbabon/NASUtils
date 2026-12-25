"""Self-check of the package id logic: python test_validate.py (offline)."""
import logging
import struct

import validate


def manifest(package):
    words = ["package", "manifest", package]
    pool = b"".join(struct.pack("<H", len(w)) + w.encode("utf-16-le") + b"\0\0" for w in words)
    offsets, at = [], 0
    for w in words:
        offsets.append(at)
        at += 4 + 2 * len(w)
    head = 28 + 4 * len(words)
    strings = struct.pack("<HHIIIIII", 1, 28, head + len(pool), len(words), 0, 0, head, 0)
    strings += struct.pack(f"<{len(words)}I", *offsets) + pool
    element = struct.pack("<HHIIIIIHHHHHH", 0x102, 16, 56, 0, 0, 0, 1, 20, 20, 1, 0, 0, 0)
    element += struct.pack("<IIIHBBI", 0, 0, 2, 8, 0, 3, 2)
    return struct.pack("<HHI", 3, 8, 8 + len(strings) + len(element)) + strings + element


def outcome(pinned, files, **extra):
    validate.apk_package_id = lambda url: (url, None) if url else (None, "boom")
    findings = validate.Findings()
    app = {"id": pinned, "name": "x", **extra}
    ok = validate.check_package_id("p", app, files, findings)
    return ok, len(findings.errors), len(findings.warnings)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    assert validate.manifest_package(manifest("app.wayfinder")) == "app.wayfinder"
    assert outcome("a.b", {"x.apk": "a.b"}) == (True, 0, 0)
    assert outcome("old.id", {"x.apk": "a.b"}) == (False, 1, 0)
    assert outcome("old.id", {"x.apk": "a.b"}, allowIdChange=True) == (True, 0, 1)
    assert outcome("12345", {"x.apk": "a.b"}) == (True, 0, 0)
    assert outcome("a.b", {"x-x86_64.apk": "z", "x-arm64.apk": "a.b"}) == (True, 0, 0)
    assert outcome("a.b", {"x.apk": ""}) == (True, 0, 1)
    print("ok")
