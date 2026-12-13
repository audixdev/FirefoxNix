# The Firefox editions FirefoxNix packages, keyed by the name used in
# sources.json and in `programs.firefoxnix.editions`.
#
#   launcher:    command, desktop file, icon and window class. Distinct per
#                edition, so they install side by side.
#   displayName: name shown in the application menu.
#   profile:     profile the launcher opens when separate profiles are on.
#                Release keeps "default", the profile nixpkgs' Firefox uses.
{
  release = {
    launcher = "firefox";
    displayName = "Firefox";
    profile = "default";
  };
  beta = {
    launcher = "firefox-beta";
    displayName = "Firefox Beta";
    profile = "firefox-beta";
  };
  devedition = {
    launcher = "firefox-devedition";
    displayName = "Firefox Developer Edition";
    profile = "firefox-devedition";
  };
  nightly = {
    launcher = "firefox-nightly";
    displayName = "Firefox Nightly";
    profile = "firefox-nightly";
  };
  esr = {
    launcher = "firefox-esr";
    displayName = "Firefox ESR";
    profile = "firefox-esr";
  };
}
