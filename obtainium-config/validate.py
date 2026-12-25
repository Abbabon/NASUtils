#!/usr/bin/env python3
"""Validate built Obtainium packs before they ever touch a handheld.

Structural checks run offline on every app. Live checks resolve GitHub (and Forgejo, e.g.
Codeberg or a self-hosted instance) releases and confirm the release actually carries an APK
the app's filter will match, then read the package id inside that APK (a few ranged requests,
not a full download) and compare it with the pinned id. HTML-sourced apps are not live-checked.

Because the GitHub REST API allows only 60 unauthenticated requests/hour and a pack holds
~60 apps, live checks default to the locally-authored apps only. Use --scope all with a
token to sweep the whole pack:

    python validate.py                          # structure everywhere + live check the overlay
    python validate.py --scope all              # live check every app (needs a token)
    GITHUB_TOKEN=ghp_... python validate.py --scope all
    python validate.py --profile thor --scope none
"""

import argparse
import functools
import io
import json
import logging
import os
import re
import struct
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"

REQUIRED_KEYS = ("id", "url", "author", "name")
REGEX_SETTINGS = (
    "apkFilterRegEx", "versionExtractionRegEx", "filterReleaseTitlesByRegEx",
    "filterReleaseNotesByRegEx", "customLinkFilterRegex", "intermediateLinkRegex",
)
USER_AGENT = "NASUtils-obtainium-config/1.0"

# Obtainium's autoApkFilterByArch (default on) picks the right ABI at install time, so an
# arch-split release is not ambiguous even though it carries several APKs. Only warn about
# multiple APKs when they differ by something Obtainium cannot resolve for us - build flavours
# like root/nonRoot, mainline/fork, or vendor variants.
ARCH_TOKENS = (
    "arm64-v8a", "armeabi-v7a", "x86_64", "x86", "arm64", "arm32", "armv7", "aarch64", "universal",
)

log = logging.getLogger("validate")


class Findings:
    def __init__(self):
        self.errors = []
        self.warnings = []

    def error(self, profile, app, message):
        self.errors.append((profile, app, message))
        log.error("[%s] %s: %s", profile, app, message)

    def warn(self, profile, app, message):
        self.warnings.append((profile, app, message))
        log.warning("[%s] %s: %s", profile, app, message)


def api_get(url, token=None):
    headers = {"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read()), resp.headers


class HttpRangeFile(io.RawIOBase):
    """Seekable read-only file over HTTP range requests, enough for zipfile to open an APK."""

    BLOCK = 1 << 17

    def __init__(self, url):
        self.url, self.pos, self.blocks = url, 0, {}
        with self._get(0) as resp:
            if resp.status != 206:
                raise OSError("server does not support range requests")
            self.size = int(resp.headers["Content-Range"].split("/")[1])
            self.url = resp.geturl()
            self.blocks[0] = resp.read()

    def _get(self, index):
        start = index * self.BLOCK
        return urllib.request.urlopen(urllib.request.Request(self.url, headers={
            "User-Agent": USER_AGENT, "Range": f"bytes={start}-{start + self.BLOCK - 1}",
        }), timeout=30)

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = offset + (0, self.pos, self.size)[whence]
        return self.pos

    def read(self, n=-1):
        end = self.size if n < 0 else min(self.pos + n, self.size)
        out = b""
        while self.pos < end:
            index = self.pos // self.BLOCK
            if index not in self.blocks:
                with self._get(index) as resp:
                    self.blocks[index] = resp.read()
            start = index * self.BLOCK
            chunk = self.blocks[index][self.pos - start:end - start]
            if not chunk:
                raise OSError("short read")
            out += chunk
            self.pos += len(chunk)
        return out


def manifest_package(data):
    """Return the package attribute from a binary AndroidManifest.xml, or None."""
    strings, pos = [], 8
    while pos < len(data):
        kind, header, size = struct.unpack_from("<HHI", data, pos)
        if size < 8:
            return None
        if kind == 0x0001:  # string pool
            count, _, flags, base = struct.unpack_from("<IIII", data, pos + 8)
            for i in range(count):
                at = pos + base + struct.unpack_from("<I", data, pos + header + 4 * i)[0]
                if flags & 0x100:  # UTF-8: char length, then byte length, each 1 or 2 bytes
                    at += 2 if data[at] & 0x80 else 1
                    length = data[at]
                    at += 1
                    if length & 0x80:
                        length = (length & 0x7F) << 8 | data[at]
                        at += 1
                    strings.append(data[at:at + length].decode("utf-8", "replace"))
                else:
                    length = struct.unpack_from("<H", data, at)[0]
                    strings.append(data[at + 2:at + 2 + 2 * length].decode("utf-16-le", "replace"))
        elif kind == 0x0102:  # start element; <manifest> is always the first
            first, step, count = struct.unpack_from("<HHH", data, pos + 24)
            for i in range(count):
                _, name, raw = struct.unpack_from("<III", data, pos + 16 + first + i * step)
                if strings[name] == "package":
                    return strings[raw]
            return None
        pos += size
    return None


@functools.lru_cache(maxsize=None)  # the three packs share almost every app
def apk_package_id(url):
    """Return (package id, None) or (None, reason it could not be read)."""
    try:
        with zipfile.ZipFile(HttpRangeFile(url)) as apk:
            package = manifest_package(apk.read("AndroidManifest.xml"))
        return package, None if package else "no package attribute in the manifest"
    except (OSError, KeyError, IndexError, ValueError, TypeError,
            struct.error, zipfile.BadZipFile) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def check_package_id(profile, app, candidates, findings):
    """Compare the pinned id with the APK Obtainium would preselect on an arm64 device."""
    names = [n for n in candidates if not re.search(r"x86|armeabi|armv7|arm32", n.lower())]
    names = names or list(candidates)
    index = app.get("preferredApkIndex", 0)
    chosen = names[index] if 0 <= index < len(names) else names[0]
    package, problem = apk_package_id(candidates[chosen])
    if problem:
        findings.warn(profile, app["name"], f"could not read the package id of {chosen}: {problem}")
    elif package != app["id"] and not app["id"].isdigit():  # all digits = Obtainium placeholder id
        message = f"{chosen} is package {package!r} but the entry pins {app['id']!r}"
        if app.get("allowIdChange"):
            findings.warn(profile, app["name"], f"{message} (allowIdChange is on)")
        else:
            findings.error(profile, app["name"], f"{message} - Obtainium will refuse to install it")
            return False
    return True


def arch_split(apks):
    """True if these APKs look like one build published per ABI."""
    tagged = {
        token for name in apks for token in ARCH_TOKENS if token in name.lower()
    }
    return len(tagged) >= 2


def release_source(app):
    """Return (label, releases API URL, is_github) for a live-checkable app, else None.

    Obtainium's 'Codeberg' source is its generic Forgejo source: with overrideSource set it
    talks to whatever host the URL names, through the Gitea-compatible /api/v1 whose release
    objects carry the same fields GitHub's do.
    """
    parts = urllib.parse.urlparse(app["url"])
    host = parts.netloc.lower()
    segments = [s for s in parts.path.split("/") if s]
    if len(segments) < 2:
        return None
    owner, project = segments[0], segments[1].removesuffix(".git")
    if host in ("github.com", "www.github.com"):
        return (f"{owner}/{project}",
                f"https://api.github.com/repos/{owner}/{project}/releases?per_page=100", True)
    if app.get("overrideSource") == "Codeberg" or host in ("codeberg.org", "www.codeberg.org"):
        # Gitea/Forgejo cap a page at 50 by default.
        return (f"{host}/{owner}/{project}",
                f"https://{host}/api/v1/repos/{owner}/{project}/releases?limit=50", False)
    return None


def check_structure(profile, apps, findings):
    seen = {}
    for app in apps:
        name = app.get("name", "<unnamed>")

        for key in REQUIRED_KEYS:
            if not app.get(key):
                findings.error(profile, name, f"missing required key {key!r}")

        app_id = app.get("id")
        if app_id in seen:
            findings.warn(
                profile, name,
                f"duplicate id {app_id!r} (also {seen[app_id]!r}); the later entry wins on import",
            )
        else:
            seen[app_id] = name

        raw = app.get("additionalSettings")
        if not isinstance(raw, str):
            findings.error(
                profile, name,
                f"additionalSettings must be a JSON-encoded string, got {type(raw).__name__}",
            )
            continue
        try:
            settings = json.loads(raw)
        except json.JSONDecodeError as exc:
            findings.error(profile, name, f"additionalSettings is not valid JSON: {exc}")
            continue
        if not isinstance(settings, dict):
            findings.error(profile, name, "additionalSettings must decode to an object")
            continue

        for key in REGEX_SETTINGS:
            pattern = settings.get(key)
            if isinstance(pattern, str) and pattern:
                try:
                    re.compile(pattern)
                except re.error as exc:
                    findings.error(profile, name, f"{key} is not a valid regex: {exc}")

        # build.py strips these entirely; a populated one surviving means a secret leaked.
        leaked = [k for k, v in settings.items() if k.endswith("-creds") and v]
        if leaked:
            findings.error(
                profile, name,
                f"additionalSettings carries a populated credential key {leaked} - do not commit",
            )


def check_release(profile, app, findings, token=None):
    """Resolve a GitHub/Forgejo app's latest release and confirm a matching APK exists."""
    name = app.get("name", "<unnamed>")
    source = release_source(app)
    if source is None:
        return "skipped"

    repo, api_url, is_github = source
    try:
        # The GitHub token is never sent to any other host.
        releases, headers = api_get(api_url, token if is_github else None)
    except urllib.error.HTTPError as exc:
        if exc.code == 403 and "rate limit" in str(exc.headers.get("x-ratelimit-remaining", "")):
            findings.warn(profile, name, "GitHub rate limit hit - set GITHUB_TOKEN")
            return "ratelimited"
        if exc.code == 404:
            findings.error(profile, name, f"repo not found: {repo}")
            return "failed"
        findings.warn(profile, name, f"release API {exc.code} for {repo}")
        return "failed"
    except (urllib.error.URLError, TimeoutError) as exc:
        # A read timeout is raised bare, not wrapped in URLError, and has no .reason.
        findings.warn(profile, name, f"network error: {getattr(exc, 'reason', exc)}")
        return "failed"

    remaining = headers.get("x-ratelimit-remaining")
    if remaining is not None and int(remaining) < 5:
        log.warning("GitHub rate limit nearly exhausted (%s left)", remaining)

    settings = json.loads(app.get("additionalSettings") or "{}")
    if settings.get("trackOnly"):
        return "trackonly"

    # One page of 100, like Obtainium itself: repos that cut a nightly prerelease every day
    # (ARMSX1) push their last stable release off a smaller window and look permanently broken.
    # Mirror Obtainium's release selection (lib/app_sources/github.dart): drop prereleases and
    # drafts, then apply the title filter (inclusion, matched against the release name and
    # falling back to the tag) and the release-notes filter, and take the first survivor.
    include_pre = bool(settings.get("includePrereleases"))
    title_filter = settings.get("filterReleaseTitlesByRegEx") or None
    notes_filter = settings.get("filterReleaseNotesByRegEx") or None

    candidates = []
    for release in releases:
        if release.get("draft"):
            continue
        if release.get("prerelease") and not include_pre:
            continue
        title = (release.get("name") or release.get("tag_name") or "").strip()
        if title_filter and not re.search(title_filter, title):
            continue
        if notes_filter and not re.search(notes_filter, (release.get("body") or "").strip()):
            continue
        candidates.append(release)

    if not candidates:
        if not releases:
            findings.error(profile, name, f"{repo} has no releases")
        elif title_filter or notes_filter:
            findings.error(
                profile, name,
                "no release in the latest 100 passes the configured title/notes filter",
            )
        else:
            findings.error(
                profile, name,
                "only prereleases exist but includePrereleases is off - no update will ever resolve",
            )
        return "failed"

    release = candidates[0]
    assets = [a["name"] for a in release.get("assets", [])]
    apks = [a for a in assets if a.lower().endswith(".apk")]
    if not apks:
        findings.error(
            profile, name,
            f"release {release['tag_name']} has no .apk asset (assets: {assets or 'none'})",
        )
        return "failed"

    matched = apks
    auto_arch = settings.get("autoApkFilterByArch", True)
    pattern = settings.get("apkFilterRegEx")
    if pattern:
        try:
            matcher = re.compile(pattern)
        except re.error:
            return "failed"  # already reported by check_structure
        matched = [a for a in apks if matcher.search(a)]
        inverted = bool(settings.get("invertAPKFilter"))
        if inverted:
            matched = [a for a in apks if not matcher.search(a)]
        if not matched:
            findings.error(
                profile, name,
                f"apkFilterRegEx {pattern!r} matches none of {apks} in {release['tag_name']}",
            )
            return "failed"
        if len(matched) > 1 and not auto_arch and app.get("preferredApkIndex", 0) == 0:
            findings.warn(
                profile, name,
                f"apkFilterRegEx matches {len(matched)} assets {matched}; index 0 wins",
            )
        elif len(matched) > 1 and auto_arch and not arch_split(matched):
            findings.warn(
                profile, name,
                f"apkFilterRegEx matches {len(matched)} non-arch variants {matched}; index 0 wins",
            )
    elif len(apks) > 1 and not (auto_arch and arch_split(apks)) \
            and app.get("preferredApkIndex", 0) == 0:
        findings.warn(
            profile, name,
            f"{len(apks)} APK variants and no apkFilterRegEx {apks}; index 0 wins",
        )

    urls = {a["name"]: a["browser_download_url"] for a in release["assets"]}
    if not check_package_id(profile, app, {n: urls[n] for n in matched}, findings):
        return "failed"

    log.debug("[%s] %s -> %s ok", profile, name, release["tag_name"])
    return "ok"


def overlay_ids(overlay):
    ids = {entry["app"]["id"] for entry in overlay.get("apps", [])}
    for rule in overlay.get("overrides", []):
        match_id = rule.get("match", {}).get("id")
        if match_id:
            ids.add(match_id)
    return ids


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--profile", help="validate only this profile")
    parser.add_argument("--scope", choices=("none", "overlay", "all"), default="overlay",
                        help="how much to live-check against GitHub (default: overlay)")
    parser.add_argument("--token", default=os.environ.get("GITHUB_TOKEN"),
                        help="GitHub token; defaults to $GITHUB_TOKEN")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(message)s",
    )

    if not DIST.exists():
        raise SystemExit("dist/ not found - run build.py first")

    overlay = json.loads((ROOT / "overlay.json").read_text(encoding="utf-8"))
    local_ids = overlay_ids(overlay)

    packs = sorted(DIST.glob("*.json"))
    if args.profile:
        packs = [p for p in packs if p.stem == args.profile]
        if not packs:
            raise SystemExit(f"No built pack for profile {args.profile!r}")

    if args.scope == "all" and not args.token:
        log.warning(
            "--scope all without a token will exhaust GitHub's 60/hour limit; "
            "set GITHUB_TOKEN for a clean run"
        )

    findings = Findings()
    for pack_path in packs:
        profile = pack_path.stem
        apps = json.loads(pack_path.read_text(encoding="utf-8"))["apps"]
        check_structure(profile, apps, findings)

        if args.scope == "none":
            continue
        targets = apps if args.scope == "all" else [a for a in apps if a["id"] in local_ids]
        checked = sum(1 for a in targets if check_release(profile, a, findings, args.token) == "ok")
        log.info("%-6s %d apps, live-checked %d/%d ok", profile, len(apps), checked, len(targets))

    print()
    if findings.errors:
        print(f"FAIL  {len(findings.errors)} error(s), {len(findings.warnings)} warning(s)")
        return 1
    print(f"OK    0 errors, {len(findings.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
