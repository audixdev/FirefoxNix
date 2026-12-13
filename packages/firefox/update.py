#!/usr/bin/env python3
"""Update sources.json to the newest Firefox builds published by Mozilla.

Run from the repository root:
    python3 packages/firefox/update.py                    # every edition
    python3 packages/firefox/update.py --edition beta     # one edition (repeatable)
or: nix run .#update -- --edition beta

Versions come from Mozilla's product-details service; URLs and SHA-256 hashes
from the official archive (SHA256SUMS for releases, buildhub and .checksums
files for Nightly).
"""

import argparse
import base64
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

SOURCES_FILE = Path("packages/firefox/sources.json")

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


def release_entry(product: str, version: str) -> dict:
    """Release, Beta, Developer Edition and ESR: one versioned archive folder."""
    base = f"{ARCHIVE}/{product}/releases/{version}"
    sums = {}
    for line in fetch(f"{base}/SHA256SUMS").decode().splitlines():
        digest, _, path = line.partition("  ")
        sums[path] = digest

    sources = {}
    for system, platform in PLATFORMS.items():
        path = f"{platform}/{LOCALE}/firefox-{version}.tar.xz"
        if path not in sums:
            raise NotPublished(f"{path} not in {base}/SHA256SUMS")
        sources[system] = {"url": f"{base}/{path}", "hash": sri(sums[path])}

    return {"version": version, "sources": sources}


def nightly_entry(version: str) -> dict:
    """Nightly: pin the dated build folder that latest-mozilla-central points to."""
    latest = f"{ARCHIVE}/firefox/nightly/latest-mozilla-central"
    builds = {}
    for system, platform in PLATFORMS.items():
        name = f"firefox-{version}.{LOCALE}.{platform}"
        buildhub = json.loads(fetch(f"{latest}/{name}.buildhub.json"))
        url = buildhub["download"]["url"]
        folder = url.rsplit("/", 1)[0]

        digest = None
        for line in fetch(f"{folder}/{name}.checksums").decode().splitlines():
            parts = line.split()
            if len(parts) == 4 and parts[1] == "sha256" and parts[3] == f"{name}.tar.xz":
                digest = parts[0]
        if digest is None:
            raise NotPublished(f"no sha256 for {name}.tar.xz in {folder}")

        builds[system] = (buildhub["build"]["id"], {"url": url, "hash": sri(digest)})

    # All architectures share one entry, so they must come from the same build.
    # If one is ahead, wait for the others to catch up.
    build_ids = {build_id for build_id, _ in builds.values()}
    if len(build_ids) != 1:
        raise NotPublished(f"architectures are on different builds ({', '.join(sorted(build_ids))})")

    return {
        "version": version,
        "buildId": build_ids.pop(),
        "sources": {system: source for system, (_, source) in builds.items()},
    }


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
    args = parser.parse_args()
    selected = args.edition or ["all"]
    editions = list(EDITIONS) if "all" in selected else selected

    # The working directory, not __file__: under `nix run` this script lives in
    # the read-only Nix store.
    if not SOURCES_FILE.exists():
        sys.exit(f"{SOURCES_FILE} not found. Run this from the repository root.")
    data = json.loads(SOURCES_FILE.read_text())

    versions = json.loads(fetch(PRODUCT_DETAILS))

    for edition in editions:
        key, product = EDITIONS[edition]
        version = versions.get(key)
        if not version:
            print(f"{edition}: no version announced in product-details, skipping.")
            continue

        current = data.get(edition)
        try:
            if edition == "nightly":
                new = nightly_entry(version)
            elif current and current["version"] == version:
                # Published release files never change, so skip the download.
                print(f"{edition}: already up to date ({version}).")
                continue
            else:
                new = release_entry(product, version)
        except NotPublished as reason:
            print(f"{edition}: {version} not fully published yet ({reason}), skipping.")
            continue

        if is_older(new, current):
            print(f"{edition}: archive has {label(new)}, older than {label(current)}. Not downgrading.")
        elif new == current:
            print(f"{edition}: already up to date ({label(new)}).")
        else:
            data[edition] = new
            old = label(current) if current else "nothing"
            print(f"{edition}: {old} -> {label(new)}")

    # Keep a stable order, so diffs stay small.
    ordered = {edition: data[edition] for edition in EDITIONS if edition in data}
    SOURCES_FILE.write_text(json.dumps(ordered, indent=2) + "\n")


if __name__ == "__main__":
    main()
