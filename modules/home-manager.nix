# FirefoxNix module for Home Manager
# Installs the selected Firefox editions for a single user.
# General Public License v3.0 or later (GPL-3.0-or-later)
self:
{ config, lib, ... }:
let
  cfg = config.programs.firefoxnix;
in
{
  imports = [ (import ./options.nix self) ];

  config = lib.mkIf cfg.enable (
    lib.mkMerge [
      { home.packages = cfg.packages; }
      (lib.mkIf (cfg.defaultBrowser != null) {
        # defaultApplications does nothing unless Home Manager manages
        # mimeapps.list.
        xdg.mimeApps.enable = lib.mkDefault true;
        xdg.mimeApps.defaultApplications = cfg.defaultApplications;
      })
    ]
  );
}
