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
      type = lib.types.bool;
      default = true;
      description = ''
        Open each edition in its own profile (`default` for Release, the
        edition's command name for the others), created on first launch. This
        stops editions from upgrading or locking each other's profiles. Passing
        `-P`, `--profile` or `--ProfileManager` still works as usual.
      '';
    };

    packages = lib.mkOption {
      type = lib.types.listOf lib.types.package;
      readOnly = true;
      description = "The packages installed for the selected editions.";
    };
  };

  config.programs.firefoxnix.packages = map (
    edition:
    let
      name = self.lib.editions.${edition};
    in
    (available.${name} or (throw "FirefoxNix: ${edition} is not available on ${system}")).override {
      separateProfile = cfg.separateProfiles;
    }
  ) (lib.unique cfg.editions);
}
