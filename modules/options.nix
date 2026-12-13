# Options shared by the NixOS and Home Manager modules.
# General Public License v3.0 or later (GPL-3.0-or-later)
self:
{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.programs.firefoxnix;
  system = pkgs.stdenv.hostPlatform.system;
  available =
    self.packages.${system} or (throw "FirefoxNix only supports x86_64-linux and aarch64-linux");
  unknownProfileEditions = lib.optionals (builtins.isAttrs cfg.separateProfiles) (
    lib.filter (edition: !(self.lib.editions ? ${edition})) (builtins.attrNames cfg.separateProfiles)
  );
in
{
  options.programs.firefoxnix = {
    enable = lib.mkEnableOption "Firefox from FirefoxNix";

    editions = lib.mkOption {
      type = lib.types.listOf (lib.types.enum (builtins.attrNames self.lib.editions));
      default = [ "release" ];
      example = [
        "release"
        "beta"
        "devedition"
        "nightly"
        "esr"
      ];
      description = ''
        Firefox editions to install. Each has its own command, menu entry and
        icon: `firefox`, `firefox-beta`, `firefox-devedition`,
        `firefox-nightly` and `firefox-esr`.
      '';
    };

    separateProfiles = lib.mkOption {
      type = lib.types.either lib.types.bool (lib.types.attrsOf lib.types.bool);
      default = true;
      example = {
        release = false;
        nightly = true;
      };
      description = ''
        Open each edition in its own profile (`default` for Release, the
        edition's command name for the others), created on first launch. This
        stops editions from upgrading or locking each other's profiles. Passing
        `-P`, `--profile` or `--ProfileManager` still works as usual.

        Either one value for every edition, or an attribute set keyed by
        edition name; editions left out of it get `true`.
      '';
    };

    defaultBrowser = lib.mkOption {
      type = lib.types.nullOr (lib.types.enum (builtins.attrNames self.lib.editions));
      default = null;
      example = "nightly";
      description = ''
        Edition to make the default browser, for web links and HTML files. It
        must also be listed in `editions`. Leave it `null` to leave the
        default browser alone.
      '';
    };

    defaultApplications = lib.mkOption {
      type = lib.types.attrsOf (lib.types.listOf lib.types.str);
      internal = true;
      readOnly = true;
      description = "MIME type -> desktop file entries for `defaultBrowser`.";
    };

    packages = lib.mkOption {
      type = lib.types.listOf lib.types.package;
      readOnly = true;
      description = "The packages installed for the selected editions.";
    };
  };

  config.assertions = [
    {
      assertion = !cfg.enable || unknownProfileEditions == [ ];
      message = ''
        programs.firefoxnix.separateProfiles names unknown editions: ${toString unknownProfileEditions}.
        Use any of: ${toString (builtins.attrNames self.lib.editions)}.
      '';
    }
    {
      assertion =
        !cfg.enable || cfg.defaultBrowser == null || builtins.elem cfg.defaultBrowser cfg.editions;
      message = ''
        programs.firefoxnix.defaultBrowser is "${toString cfg.defaultBrowser}", but that edition is
        not in programs.firefoxnix.editions. Add it there too.
      '';
    }
  ];

  # Each edition installs its own desktop file, named after its command.
  config.programs.firefoxnix.defaultApplications = lib.optionalAttrs (cfg.defaultBrowser != null) (
    lib.genAttrs [
      "text/html"
      "application/xhtml+xml"
      "x-scheme-handler/http"
      "x-scheme-handler/https"
    ] (_: [ "${self.lib.editions.${cfg.defaultBrowser}}.desktop" ])
  );

  config.programs.firefoxnix.packages = map (
    edition:
    let
      name = self.lib.editions.${edition};
    in
    (available.${name} or (throw "FirefoxNix: ${edition} is not available on ${system}")).override {
      separateProfile =
        if builtins.isBool cfg.separateProfiles then
          cfg.separateProfiles
        else
          cfg.separateProfiles.${edition} or true;
    }
  ) (lib.unique cfg.editions);
}
