<h1 align="center">FirefoxNix</h1>

<p align="center">
  <a href="https://github.com/audixdev/FirefoxNix/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/audixdev/FirefoxNix/ci.yml?branch=main&label=CI&logo=github" alt="CI"></a>
  <a href="https://github.com/audixdev/FirefoxNix/releases/latest"><img src="https://img.shields.io/github/v/release/audixdev/FirefoxNix?label=release" alt="Latest release"></a>
  <a href="https://wiki.nixos.org/wiki/Flakes"><img src="https://img.shields.io/badge/nix-flake-5277C3?logo=nixos&logoColor=white" alt="Nix flake"></a>
  <img src="https://img.shields.io/badge/platforms-x86__64%20%7C%20aarch64-informational" alt="Platforms: x86_64, aarch64">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/audixdev/FirefoxNix" alt="License: GPL-3.0"></a>
</p>

<p align="center">
  Every Firefox edition for NixOS, from Mozilla's official Linux builds:
  Release, Beta, Developer Edition, Nightly and ESR, side by side.
</p>

> [!NOTE]
> This is an unofficial project and is not affiliated with Mozilla. This
> repository contains no Mozilla code or binaries, only the instructions to
> download and run them. Firefox is a trademark of the Mozilla Foundation.

## Features

- **Pick any editions:** install one, several or all five; each has its own
  command, menu entry and icon.
- **Up to date:** new builds are checked for several times a day.
- **Separate profiles:** editions never upgrade or lock each other's profile.
- **Signature-checked:** every build's hash is checked against Mozilla's GPG
  signature, from a pinned release key, before it is pinned.
- **Two architectures:** `x86_64-linux` and `aarch64-linux`.
- **NixOS and Home Manager modules:** one line to enable.
- **No `allowUnfree` needed:** the flake allows just these packages.

## Editions

| Edition | `editions` value | Command | Package | Version |
|---|---|---|---|---|
| Firefox | `release` | `firefox` | `firefox` (default) | ![](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Faudixdev%2FFirefoxNix%2Fmain%2Fpackages%2Ffirefox%2Fsources.json&query=%24.release.version&label=&color=ff7139) |
| Firefox Beta | `beta` | `firefox-beta` | `firefox-beta` | ![](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Faudixdev%2FFirefoxNix%2Fmain%2Fpackages%2Ffirefox%2Fsources.json&query=%24.beta.version&label=&color=ff7139) |
| Firefox Developer Edition | `devedition` | `firefox-devedition` | `firefox-devedition` | ![](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Faudixdev%2FFirefoxNix%2Fmain%2Fpackages%2Ffirefox%2Fsources.json&query=%24.devedition.version&label=&color=0060df) |
| Firefox Nightly | `nightly` | `firefox-nightly` | `firefox-nightly` | ![](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Faudixdev%2FFirefoxNix%2Fmain%2Fpackages%2Ffirefox%2Fsources.json&query=%24.nightly.version&label=&color=7542e5) |
| Firefox ESR | `esr` | `firefox-esr` | `firefox-esr` | ![](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Faudixdev%2FFirefoxNix%2Fmain%2Fpackages%2Ffirefox%2Fsources.json&query=%24.esr.version&label=&color=ff7139) |

## Quick start

Try an edition without installing (needs flakes enabled):

```bash
nix run github:audixdev/FirefoxNix#firefox-nightly
```

## Install

### NixOS

Add the input to your `flake.nix`, and pass `inputs` on to your modules:

```nix
{
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    firefoxnix.url = "github:audixdev/FirefoxNix";
  };

  outputs = { nixpkgs, ... }@inputs: {
    nixosConfigurations.myhost = nixpkgs.lib.nixosSystem {
      specialArgs = { inherit inputs; };
      modules = [ ./configuration.nix ];
    };
  };
}
```

Then in `configuration.nix` (or any other module):

```nix
{ inputs, ... }:
{
  imports = [ inputs.firefoxnix.nixosModules.default ];

  programs.firefoxnix = {
    enable = true;
    editions = [ "release" "beta" "devedition" "nightly" "esr" ];
  };
}
```

Rebuild, and each edition shows up in your application menu.

### Home Manager

To install for your user only, import the Home Manager module instead. Pass
`inputs` on with `extraSpecialArgs` (standalone Home Manager) or
`home-manager.extraSpecialArgs` (Home Manager as a NixOS module), then:

```nix
{ inputs, ... }:
{
  imports = [ inputs.firefoxnix.homeModules.default ];

  programs.firefoxnix = {
    enable = true;
    editions = [ "release" "nightly" ];
  };
}
```

It takes the same options as the NixOS module.

## Options

| Option | Default | Description |
|---|---|---|
| `programs.firefoxnix.enable` | `false` | Install the selected editions. |
| `programs.firefoxnix.editions` | `[ "release" ]` | Any of `release`, `beta`, `devedition`, `nightly`, `esr`. |
| `programs.firefoxnix.separateProfiles` | `true` | Open each edition in its own profile (see below). `true`/`false` for all, or per edition: `{ release = false; }`. |
| `programs.firefoxnix.defaultBrowser` | `null` | Edition to make the default browser, e.g. `"nightly"` (see below). |
| `programs.firefoxnix.packages` | (read-only) | The packages installed for the selected editions. |

### Default browser

Set `defaultBrowser` to one of your `editions` to open web links and HTML files
in it:

```nix
programs.firefoxnix = {
  enable = true;
  editions = [ "release" "nightly" ];
  defaultBrowser = "nightly";
};
```

This sets the default application for `http`, `https`, `text/html` and
`application/xhtml+xml` to that edition's desktop file (`firefox-nightly.desktop`
here): through `xdg.mime.defaultApplications` on NixOS, and
`xdg.mimeApps.defaultApplications` in Home Manager, which also turns on
`xdg.mimeApps.enable` so Home Manager writes `~/.config/mimeapps.list`. A
default you picked in your desktop's settings lives in that same file and wins
over the NixOS one.

### Profiles

Firefox on NixOS uses one shared profile by default, so opening it in Beta or
Nightly can upgrade it until Release or ESR refuses to open it. With
`separateProfiles` on, each command opens its own profile, which it creates on
first launch:

| Command | Profile |
|---|---|
| `firefox` | `default` (the profile nixpkgs' Firefox already uses, so your data carries over) |
| `firefox-beta` | `firefox-beta` |
| `firefox-devedition` | `firefox-devedition` |
| `firefox-nightly` | `firefox-nightly` |
| `firefox-esr` | `firefox-esr` |

Passing `-P <name>`, `--profile <path>` or `--ProfileManager` yourself overrides
this, so the "Profile Manager" menu action and extra profiles still work.

To choose per edition, pass an attribute set instead of a boolean. Editions you
leave out keep their own profile:

```nix
programs.firefoxnix.separateProfiles = {
  release = false; # plain `firefox`, as nixpkgs' Firefox behaves
  esr = false;
};
```

### Policies, extensions and flags

The packages are built with nixpkgs' `wrapFirefox`, so they read system-wide
policies from `/etc/firefox/policies/policies.json` like any Firefox. To change
how a package is wrapped, override it:

```nix
inputs.firefoxnix.packages.${pkgs.stdenv.hostPlatform.system}.firefox-beta.override {
  separateProfile = false;
}
```

## Updating

Releases are packaged automatically. To get the latest:

```bash
nix flake update firefoxnix
```

Then rebuild. Firefox's own updater is turned off; updates come through Nix.

### How updates work

[`packages/firefox/sources.json`](packages/firefox/sources.json) pins a URL
and hash for every edition and architecture. The
[update workflow](.github/workflows/update.yml) runs four times a day and:

1. reads the latest versions from Mozilla's
   [product-details](https://product-details.mozilla.org/1.0/firefox_versions.json),
   and URLs and SHA-256 hashes from
   [archive.mozilla.org](https://archive.mozilla.org/pub/firefox/);
2. checks each hash against Mozilla's GPG signature (`SHA256SUMS.asc`, or for
   Nightly, which signs only the tarballs, the tarball's own `.asc`). The
   signature must come from Mozilla's release key,
   `14F2 6682 D091 6CDD 81E3  7B6D 61B7 B526 D98F 0353`, kept in
   [`mozilla-release-key.asc`](packages/firefox/mozilla-release-key.asc). That
   fingerprint is also hardcoded in
   [`update.py`](packages/firefox/update.py), which refuses a key file holding
   any other key. An edition that fails isn't updated;
3. builds each changed edition, and commits it only if the build succeeds;
4. publishes one GitHub release (tagged by date, e.g. `v2026.12.13`) whenever
   Release, Beta, Developer Edition or ESR changed. Its title names what is
   new, and its notes list every edition's version with the new ones marked.
   Nightly updates alone don't make a release.

If the workflow fails three runs in a row, it opens an issue labelled
`updater-failure`, and closes it after the next successful run.

To check a single edition by hand, open the workflow on the Actions tab, choose
**Run workflow** and pick the edition (or `all`).

To update locally, from the repository root:

```bash
nix run .#update
```

```bash
nix run .#update -- --edition beta
```

### Signing key

Mozilla signs with a subkey that it replaces every few years. Once the copy in
`mozilla-release-key.asc` has expired, every update would fail its signature
check. To prevent that, a [weekly workflow](.github/workflows/signing-key.yml)
opens an issue labelled `signing-key` when the newest signing subkey is less
than 60 days from expiring. To check the key yourself, or to refresh it from
Mozilla's archive once a new subkey is out:

```bash
nix run .#update -- --check-key
```

```bash
nix run .#update -- --refresh-key
```

A refreshed key file must still be the pinned key, so commit it after
checking the diff.

## License

The Nix code in this repository is licensed under the
[GNU General Public License v3.0 or later](LICENSE). Firefox itself is
distributed by Mozilla under the [Mozilla Public License 2.0](https://www.mozilla.org/MPL/2.0/)
and the [Firefox Terms of Use](https://www.mozilla.org/about/legal/terms/firefox/).
