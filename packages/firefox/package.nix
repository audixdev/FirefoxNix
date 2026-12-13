# FirefoxNix package for one Firefox edition.
# Built from Mozilla's official Linux tarball (pinned in sources.json) with
# nixpkgs' firefox-bin-unwrapped and wrapFirefox, so policies, native messaging
# hosts and the desktop entry work as they do for nixpkgs' own Firefox.
# General Public License v3.0 or later (GPL-3.0-or-later)
{
  lib,
  firefox-bin-unwrapped,
  wrapFirefox,
  symlinkJoin,
  writeShellScript,
  gnugrep,

  # One of the names in editions.nix.
  edition,

  # Give this edition its own profile (see editions.nix), so editions never
  # open, upgrade or lock each other's profiles.
  separateProfile ? true,
}:

let
  info = (import ./editions.nix).${edition} or (throw "firefoxnix: unknown edition '${edition}'");

  # Refreshed by packages/firefox/update.py.
  entry = (lib.importJSON ./sources.json).${edition};

  # Nightly keeps one version number for weeks, so add the build ID to tell
  # builds apart.
  version = entry.version + lib.optionalString (entry ? buildId) "-${entry.buildId}";

  unwrapped = firefox-bin-unwrapped.override {
    applicationName = info.displayName;
    generated = {
      inherit version;
      sources = lib.mapAttrsToList (system: source: {
        inherit (source) url;
        sha256 = source.hash;
        locale = "en-US";
        arch =
          {
            x86_64-linux = "linux-x86_64";
            aarch64-linux = "linux-aarch64";
          }
          .${system};
      }) entry.sources;
    };
  };

  wrapped =
    (wrapFirefox unwrapped {
      pname = "${info.launcher}-bin";
      nameSuffix = lib.removePrefix "firefox" info.launcher;
      wmClass = info.launcher;
      icon = info.launcher;
      # Mozilla's binaries lack nixpkgs' MOZ_SYSTEM_DIR patch.
      hasMozSystemDirPatch = false;
    }).overrideAttrs
      (old: {
        meta = old.meta // {
          description = "${info.displayName}, from Mozilla's official binaries";
          platforms = builtins.attrNames entry.sources;
        };
      });

  # Open the edition's own profile, creating it on first launch. Steps aside
  # whenever the caller picks a profile or wants the profile manager.
  launcher = writeShellScript info.launcher ''
    real=${wrapped}/bin/${info.launcher}
    for arg in "$@"; do
      case "$arg" in
        -P | --P | -profile | --profile | -ProfileManager | --ProfileManager | \
          -CreateProfile | --CreateProfile | -migration | --migration)
          exec "$real" "$@"
          ;;
      esac
    done

    profile=${lib.escapeShellArg info.profile}
    found=
    # Firefox keeps profiles.ini in ~/.mozilla or, on newer installs, in the
    # XDG config directory.
    for ini in "''${MOZ_HOME:-$HOME/.mozilla}/firefox/profiles.ini" \
      "''${XDG_CONFIG_HOME:-$HOME/.config}/mozilla/firefox/profiles.ini"; do
      if ${gnugrep}/bin/grep -qxF "Name=$profile" "$ini" 2>/dev/null; then
        found=1
      fi
    done
    if [ -z "$found" ]; then
      "$real" --headless --CreateProfile "$profile" > /dev/null 2>&1 || true
    fi

    exec "$real" -P "$profile" "$@"
  '';
in
if !separateProfile then
  wrapped
else
  symlinkJoin {
    inherit (wrapped) pname version meta;
    paths = [ wrapped ];
    passthru = wrapped.passthru // {
      inherit wrapped;
    };
    postBuild = ''
      rm "$out/bin/${info.launcher}"
      ln -s ${launcher} "$out/bin/${info.launcher}"
    '';
  }
