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

  config = lib.mkIf cfg.enable {
    home.packages = cfg.packages;
  };
}
