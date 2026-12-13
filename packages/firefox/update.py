#!/usr/bin/env python3
"""Update sources.json to the newest Firefox builds published by Mozilla.

Run from the repository root:
    python3 packages/firefox/update.py                    # every edition
    python3 packages/firefox/update.py --edition beta     # one edition (repeatable)
or: nix run .#update -- --edition beta

Versions come from Mozilla's product-details service; URLs and SHA-256 hashes
from the official archive. Every hash is checked against Mozilla's GPG
signature before it is written: SHA256SUMS.asc for releases, and each
tarball's own .asc for Nightly, which publishes no signed checksums. Needs gpg.
"""

import argparse
import base64
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

SOURCES_FILE = Path("packages/firefox/sources.json")

# Mozilla Software Releases <release@mozilla.com>, the key that signs every
# edition's builds. Published at https://archive.mozilla.org/pub/firefox/releases/<version>/KEY
# and in Mozilla's install docs.
RELEASE_KEY_FILE = Path("packages/firefox/mozilla-release-key.asc")
RELEASE_KEY_FINGERPRINT = "14F26682D0916CDD81E37B6D61B7B526D98F0353"

PRODUCT_DETAILS = "https://product-details.mozilla.org/1.0/firefox_versions.json"
ARCHIVE = "https://archive.mozilla.org/pub"
LOCALE = "en-US"

# Nix system -> Mozilla platform.
PLATFORMS = {
    "x86_64-linux": "linux-x86_64",
    "aarch64-linux": "linux-aarch64",
}

# Edition -> (product-details key, archive product directory).
EDITIONS = {
    "release": ("LATEST_FIREFOX_VERSION", "firefox"),
    "beta": ("LATEST_FIREFOX_DEVEL_VERSION", "firefox"),
    "devedition": ("FIREFOX_DEVEDITION", "devedition"),
    "esr": ("FIREFOX_ESR", "firefox"),
    "nightly": ("FIREFOX_NIGHTLY", "firefox"),
}


class NotPublished(Exception):
    """The version is announced, but its files are not (all) on the archive yet."""


def fetch(url: str) -> bytes:
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise NotPublished(f"{url} not found") from error
        raise


class BadSignature(Exception):
    """A file's GPG signature is missing, wrong, or not from Mozilla's key."""


class BadKey(Exception):
    """A key file holds a key other than the pinned one."""


class Gpg:
    """GnuPG in a throwaway home directory."""

    def __init__(self, home: str) -> None:
        self.gpg = shutil.which("gpg")
        if self.gpg is None:
            sys.exit("gpg not found. Use `nix run .#update`, or install GnuPG.")
        self.home = home

    def run(self, *args: str, data: bytes | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            [self.gpg, "--homedir", self.home, "--batch", "--no-tty", "--no-autostart", "--status-fd", "1", *args],
            input=data,
            capture_output=True,
        )

    def colons(self, *args: str, data: bytes | None = None) -> list[list[str]]:
        result = self.run("--with-colons", "--fixed-list-mode", *args, data=data)
        return [line.split(":") for line in result.stdout.decode(errors="replace").splitlines()]

    def import_pinned(self, key: bytes, source: str) -> None:
        """Import key, but only if every primary key in it is the pinned one.

        Checked before import, so a key file swapped for another key (in this
        repository or on Mozilla's archive) is refused outright, rather than
        trusted until a signature fails.
        """
        primaries = []
        records = self.colons("--show-keys", data=key)
        for previous, record in zip(records, records[1:]):
            if previous[0] == "pub" and record[0] == "fpr":
                primaries.append(record[9])
        if primaries != [RELEASE_KEY_FINGERPRINT]:
            raise BadKey(
                f"{source} holds {', '.join(primaries) or 'no key'}, "
                f"not the pinned Mozilla release key {RELEASE_KEY_FINGERPRINT}."
            )
        self.run("--import", "--import-options", "import-minimal", data=key)

    def signing_expiry(self) -> tuple[int | None, bool]:
        """(Latest expiry among the pinned key's usable signing subkeys, any usable).

        Only subkeys count: Mozilla keeps the primary key for certifying
        subkeys and signs releases with a subkey it rotates every few years,
        even though the primary key never expires and could sign. An expiry
        of None means a usable signing subkey never expires.
        """
        expiries: list[int | None] = []
        for record in self.colons("--list-keys", RELEASE_KEY_FINGERPRINT):
            if record[0] != "sub":
                continue
            validity, expires, capabilities = record[1], record[6], record[11]
            if validity in ("e", "r", "i", "d") or "s" not in capabilities:
                continue  # expired, revoked, invalid, disabled, or can't sign
            expiries.append(int(expires) if expires else None)
        if not expiries:
            return None, False
        return (None if None in expiries else max(expiries)), True


class Verifier(Gpg):
    """Checks detached signatures against Mozilla's pinned release key.

    Signatures must come from a key whose primary fingerprint is
    RELEASE_KEY_FINGERPRINT. The KEY file Mozilla publishes with each release
    is imported too, so a newly rotated signing subkey works before the key
    file here is refreshed: gpg only accepts a subkey the primary key has
    signed, and import_pinned refuses any other primary key.
    """

    def __init__(self, home: str) -> None:
        super().__init__(home)
        self.imported: set[str] = set()
        self.import_pinned(RELEASE_KEY_FILE.read_bytes(), str(RELEASE_KEY_FILE))

    def import_key_from(self, url: str) -> None:
        if url not in self.imported:
            self.imported.add(url)
            try:
                self.import_pinned(fetch(url), url)
            except NotPublished:
                pass  # The pinned key file is still there.
            except BadKey as error:
                print(f"warning: {error} Ignoring it.", file=sys.stderr)

    def verify(self, signature: bytes, data_path: Path, what: str) -> None:
        with tempfile.NamedTemporaryFile(dir=self.home, suffix=".asc") as sig:
            sig.write(signature)
            sig.flush()
            result = self.run("--verify", sig.name, str(data_path))
        status = [line.split() for line in result.stdout.decode(errors="replace").splitlines()]
        good = any(fields[1:2] == ["GOODSIG"] for fields in status)
        # VALIDSIG's last field is the primary key's fingerprint.
        primaries = {fields[-1] for fields in status if fields[1:2] == ["VALIDSIG"]}
        if result.returncode != 0 or not good or primaries != {RELEASE_KEY_FINGERPRINT}:
            details = result.stderr.decode(errors="replace").strip()
            raise BadSignature(f"{what}: signature check failed\n{details}")


def latest_key_url(versions: dict) -> str:
    """The KEY file next to the current Release, the newest Mozilla publishes."""
    return f"{ARCHIVE}/firefox/releases/{versions['LATEST_FIREFOX_VERSION']}/KEY"


def check_key(days: int) -> None:
    """Exit non-zero if the pinned key file stops being usable within days."""
    with tempfile.TemporaryDirectory(prefix="firefoxnix-key-") as home:
        gpg = Gpg(home)
        try:
            gpg.import_pinned(RELEASE_KEY_FILE.read_bytes(), str(RELEASE_KEY_FILE))
        except BadKey as error:
            sys.exit(str(error))
        expiry, usable = gpg.signing_expiry()

    now = time.time()
    if not usable:
        sys.exit(
            f"{RELEASE_KEY_FILE} has no usable signing subkey: every one has expired or been revoked.\n"
            "Refresh it from Mozilla's archive with `nix run .#update -- --refresh-key`."
        )
    if expiry is None:
        print(f"{RELEASE_KEY_FILE}: signing subkey never expires.")
        return
    left = (expiry - now) / 86400
    date = time.strftime("%Y-%m-%d", time.gmtime(expiry))
    if left < days:
        sys.exit(
            f"{RELEASE_KEY_FILE}: the newest signing subkey expires on {date}, in {left:.0f} days.\n"
            "Refresh it from Mozilla's archive with `nix run .#update -- --refresh-key`."
        )
    print(f"{RELEASE_KEY_FILE}: signing subkey valid until {date} ({left:.0f} days).")


def refresh_key() -> None:
    """Replace the key file with the newest copy of the pinned key on the archive."""
    url = latest_key_url(json.loads(fetch(PRODUCT_DETAILS)))
    with tempfile.TemporaryDirectory(prefix="firefoxnix-key-") as home:
        gpg = Gpg(home)
        try:
            gpg.import_pinned(fetch(url), url)
        except BadKey as error:
            sys.exit(str(error))
        expiry, _ = gpg.signing_expiry()
        exported = gpg.run(
            "--armor", "--export-options", "export-minimal", "--export", RELEASE_KEY_FINGERPRINT
        ).stdout
    # Check what is about to be written, the same way it will be read.
    with tempfile.TemporaryDirectory(prefix="firefoxnix-key-") as home:
        Gpg(home).import_pinned(exported, "exported key")
    if exported == RELEASE_KEY_FILE.read_bytes():
        print(f"{RELEASE_KEY_FILE} already matches {url}.")
    else:
        RELEASE_KEY_FILE.write_bytes(exported)
        print(f"Updated {RELEASE_KEY_FILE} from {url}.")
    date = "never" if expiry is None else time.strftime("%Y-%m-%d", time.gmtime(expiry))
    print(f"Newest signing subkey expires: {date}.")


def sri(hex_digest: str) -> str:
    return "sha256-" + base64.b64encode(bytes.fromhex(hex_digest)).decode()


def version_key(version: str) -> tuple[int, ...]:
    """Sort key for 162.0, 162.0.1, 163.0b3, 164.0a1 and 153.9.0esr."""
    match = re.fullmatch(r"(\d+)\.(\d+)(?:\.(\d+))?(?:([ab])(\d+))?(?:esr)?", version)
    if not match:
        sys.exit(f"Unrecognised Firefox version: {version}")
    major, minor, patch, stage, number = match.groups()
    # Alpha (Nightly) < beta < final.
    stage_rank = {"a": 0, "b": 1, None: 2}[stage]
    return (int(major), int(minor), int(patch or 0), stage_rank, int(number or 0))


def release_entry(product: str, version: str, verifier: Verifier, work: Path) -> dict:
    """Release, Beta, Developer Edition and ESR: one versioned archive folder."""
    base = f"{ARCHIVE}/{product}/releases/{version}"
    sums_file = work / f"{product}-{version}-SHA256SUMS"
    sums_file.write_bytes(fetch(f"{base}/SHA256SUMS"))
    verifier.import_key_from(f"{base}/KEY")
    verifier.verify(fetch(f"{base}/SHA256SUMS.asc"), sums_file, f"{base}/SHA256SUMS")

    sums = {}
    for line in sums_file.read_text().splitlines():
        digest, _, path = line.partition("  ")
        sums[path] = digest

    sources = {}
    for system, platform in PLATFORMS.items():
        path = f"{platform}/{LOCALE}/firefox-{version}.tar.xz"
        if path not in sums:
            raise NotPublished(f"{path} not in {base}/SHA256SUMS")
        sources[system] = {"url": f"{base}/{path}", "hash": sri(sums[path])}

    return {"version": version, "sources": sources}


def download(url: str, path: Path) -> str:
    """Save url to path and return its SHA-256 hex digest."""
    digest = hashlib.sha256()
    try:
        with urllib.request.urlopen(url, timeout=60) as response, path.open("wb") as out:
            while chunk := response.read(1 << 20):
                digest.update(chunk)
                out.write(chunk)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise NotPublished(f"{url} not found") from error
        raise
    return digest.hexdigest()


def nightly_entry(version: str, current: dict | None, verifier: Verifier, work: Path) -> dict:
    """Nightly: pin the dated build folder that latest-mozilla-central points to.

    Nightly publishes no signed checksums, only a signature per tarball, so a
    new build's tarballs are downloaded, checked and hashed here.
    """
    latest = f"{ARCHIVE}/firefox/nightly/latest-mozilla-central"
    builds = {}
    for system, platform in PLATFORMS.items():
        name = f"firefox-{version}.{LOCALE}.{platform}"
        buildhub = json.loads(fetch(f"{latest}/{name}.buildhub.json"))
        builds[system] = (buildhub["build"]["id"], buildhub["download"]["url"])

    # All architectures share one entry, so they must come from the same build.
    # If one is ahead, wait for the others to catch up.
    build_ids = {build_id for build_id, _ in builds.values()}
    if len(build_ids) != 1:
        raise NotPublished(f"architectures are on different builds ({', '.join(sorted(build_ids))})")
    build_id = build_ids.pop()

    # Already pinned, and checked when it was: skip the download.
    if (
        current
        and current.get("buildId") == build_id
        and {s: src["url"] for s, src in current["sources"].items()}
        == {s: url for s, (_, url) in builds.items()}
    ):
        return current

    sources = {}
    for system, (_, url) in builds.items():
        tarball = work / url.rsplit("/", 1)[1]
        digest = download(url, tarball)
        try:
            verifier.verify(fetch(f"{url}.asc"), tarball, url)
        finally:
            tarball.unlink()
        sources[system] = {"url": url, "hash": sri(digest)}

    return {"version": version, "buildId": build_id, "sources": sources}


def is_older(new: dict, current: dict | None) -> bool:
    if current is None:
        return False
    new_key = (version_key(new["version"]), new.get("buildId", ""))
    current_key = (version_key(current["version"]), current.get("buildId", ""))
    return new_key < current_key


def label(entry: dict) -> str:
    return entry["version"] + (f" ({entry['buildId']})" if "buildId" in entry else "")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--edition",
        action="append",
        choices=[*EDITIONS, "all"],
        help="edition to update; repeat for several (default: all)",
    )
    parser.add_argument(
        "--check-key",
        action="store_true",
        help="only check that the pinned key file is the pinned key and won't expire soon",
    )
    parser.add_argument(
        "--days", type=int, default=60, help="warning window for --check-key (default: 60)"
    )
    parser.add_argument(
        "--refresh-key",
        action="store_true",
        help="only refresh the pinned key file from Mozilla's archive",
    )
    args = parser.parse_args()
    selected = args.edition or ["all"]
    editions = list(EDITIONS) if "all" in selected else selected

    # The working directory, not __file__: under `nix run` this script lives in
    # the read-only Nix store.
    if not SOURCES_FILE.exists():
        sys.exit(f"{SOURCES_FILE} not found. Run this from the repository root.")
    if args.check_key:
        check_key(args.days)
        return
    if args.refresh_key:
        refresh_key()
        return
    data = json.loads(SOURCES_FILE.read_text())

    versions = json.loads(fetch(PRODUCT_DETAILS))

    with tempfile.TemporaryDirectory(prefix="firefoxnix-update-") as work:
        try:
            verifier = Verifier(work)
        except BadKey as error:
            sys.exit(str(error))
        # Nightly's folders carry no KEY file; borrow Release's, in case the
        # signing subkey was rotated after the key file here was refreshed.
        verifier.import_key_from(latest_key_url(versions))
        failed = update(editions, data, versions, verifier, Path(work))

    # Keep a stable order, so diffs stay small.
    ordered = {edition: data[edition] for edition in EDITIONS if edition in data}
    SOURCES_FILE.write_text(json.dumps(ordered, indent=2) + "\n")

    if failed:
        sys.exit(f"Signature check failed for: {', '.join(failed)}. Not updated.")


def update(editions: list[str], data: dict, versions: dict, verifier: Verifier, work: Path) -> list[str]:
    """Update data in place; return the editions whose signature check failed."""
    failed = []
    for edition in editions:
        key, product = EDITIONS[edition]
        version = versions.get(key)
        if not version:
            print(f"{edition}: no version announced in product-details, skipping.")
            continue

        current = data.get(edition)
        try:
            if edition == "nightly":
                new = nightly_entry(version, current, verifier, work)
            elif current and current["version"] == version:
                # Published release files never change, so skip the download.
                print(f"{edition}: already up to date ({version}).")
                continue
            else:
                new = release_entry(product, version, verifier, work)
        except NotPublished as reason:
            print(f"{edition}: {version} not fully published yet ({reason}), skipping.")
            continue
        except BadSignature as error:
            print(f"{edition}: {error}", file=sys.stderr)
            failed.append(edition)
            continue

        if is_older(new, current):
            print(f"{edition}: archive has {label(new)}, older than {label(current)}. Not downgrading.")
        elif new == current:
            print(f"{edition}: already up to date ({label(new)}).")
        else:
            data[edition] = new
            old = label(current) if current else "nothing"
            print(f"{edition}: {old} -> {label(new)}")
    return failed


if __name__ == "__main__":
    main()
