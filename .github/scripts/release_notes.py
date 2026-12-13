#!/usr/bin/env python3
"""Write the title and notes for a combined FirefoxNix release.

Usage: release_notes.py SOURCES_JSON PREVIOUS_VERSIONS_JSON NOTES_OUT TITLE_OUT

PREVIOUS_VERSIONS_JSON is the versions map hidden in the latest release's
notes ("" when there is no release yet). Exits 0 and writes both files when
a release is due: when any edition except Nightly differs from that release.
Exits 1 when nothing changed, so the caller skips the release.
"""

import json
import sys
from pathlib import Path

# Edition -> (display name, command).
EDITIONS = {
    "release": ("Firefox", "firefox"),
    "beta": ("Firefox Beta", "firefox-beta"),
    "devedition": ("Firefox Developer Edition", "firefox-devedition"),
    "esr": ("Firefox ESR", "firefox-esr"),
    "nightly": ("Firefox Nightly", "firefox-nightly"),
}

# Nightly changes every day, so it never triggers a release on its own.
RELEASED = [edition for edition in EDITIONS if edition != "nightly"]

MARKER = "firefoxnix-versions"


def main() -> None:
    sources_file, previous_json, notes_out, title_out = sys.argv[1:5]
    sources = json.loads(Path(sources_file).read_text())
    previous = json.loads(previous_json) if previous_json.strip() else {}

    current = {
        edition: sources[edition]["version"] for edition in RELEASED if edition in sources
    }
    updated = [edition for edition in RELEASED if current.get(edition) != previous.get(edition)]
    if not updated:
        print("No edition changed since the latest release.")
        sys.exit(1)

    # The title names what this release ships new.
    title = ", ".join(f"{EDITIONS[e][0]} {current[e]}" for e in updated if e in current)

    rows = []
    for edition, (name, command) in EDITIONS.items():
        entry = sources.get(edition)
        if entry is None:
            continue
        version = entry["version"]
        if edition == "nightly":
            version += f" ({entry['buildId']})"
            status = "updated daily"
        elif edition in updated:
            old = previous.get(edition)
            status = f"**new** (was {old})" if old else "**new**"
        else:
            status = "unchanged"
        rows.append(f"| {name} | `{command}` | {version} | {status} |")

    notes = "\n".join(
        [
            "## Editions in this release",
            "",
            "| Edition | Command | Version | |",
            "|---|---|---|---|",
            *rows,
            "",
            "Update with `nix flake update firefoxnix`, then rebuild your system.",
            "",
            # Read back by the next run to see what changed.
            f"<!-- {MARKER}: {json.dumps(current, separators=(',', ':'))} -->",
        ]
    )

    Path(notes_out).write_text(notes + "\n")
    Path(title_out).write_text(title + "\n")
    print(f"Release due: {title}")


if __name__ == "__main__":
    main()
