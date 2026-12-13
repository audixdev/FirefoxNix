# FirefoxNix module for NixOS
# Installs the selected Firefox editions system-wide.
# General Public License v3.0 or later (GPL-3.0-or-later)
self:
{ config, lib, ... }:
let
  cfg = config.programs.firefoxnix;
in
{
  imports = [ (import ./options.nix self) ];

  config = lib.mkIf cfg.enable {
    environment.systemPackages = cfg.packages;
    xdg.mime.defaultApplications = cfg.defaultApplications;
  };
}
