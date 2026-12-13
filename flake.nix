{
  description = "Every Firefox edition for NixOS, from Mozilla's official binaries (unofficial)";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      inherit (nixpkgs) lib;

      sources = lib.importJSON ./packages/firefox/sources.json;
      editions = import ./packages/firefox/editions.nix;

      # Every architecture Mozilla publishes a tarball for, in any edition.
      systems = lib.unique (
        lib.concatMap (entry: builtins.attrNames entry.sources) (lib.attrValues sources)
      );

      # Package attribute name for an edition: firefox, firefox-beta, ...
      attrName = edition: editions.${edition}.launcher;

      forAllSystems =
        f:
        lib.genAttrs systems (
          system:
          f rec {
            inherit system;

            # Mozilla's binaries are unfree in nixpkgs (Firefox Terms of Use).
            # Allow just these packages, so users don't have to set allowUnfree.
            pkgs = import nixpkgs {
              inherit system;
              config.allowUnfreePredicate =
                pkg:
                builtins.elem (lib.getName pkg) (
                  [ "firefox-bin-unwrapped" ]
                  ++ map (edition: "${editions.${edition}.launcher}-bin") (builtins.attrNames editions)
                );
            };

            # Editions with a tarball for this system.
            firefoxPackages = lib.mapAttrs' (
              edition: _:
              lib.nameValuePair (attrName edition) (
                pkgs.callPackage ./packages/firefox/package.nix { inherit edition; }
              )
            ) (lib.filterAttrs (_: entry: entry.sources ? ${system}) sources);
          }
        );
    in
    {
      packages = forAllSystems (
        { firefoxPackages, ... }:
        firefoxPackages
        // lib.optionalAttrs (firefoxPackages ? firefox) { default = firefoxPackages.firefox; }
      );

      # Edition name (as used in `programs.firefoxnix.editions`) -> package
      # attribute name, for the modules.
      lib.editions = lib.mapAttrs (edition: _: attrName edition) editions;

      nixosModules.default = import ./modules/firefoxnix.nix self;

      homeModules.default = import ./modules/home-manager.nix self;

      apps = forAllSystems (
        { pkgs, ... }:
        {
          update = {
            type = "app";
            program = lib.getExe (
              pkgs.writeShellScriptBin "firefoxnix-update" ''
                exec ${pkgs.python3}/bin/python3 ${./packages/firefox/update.py} "$@"
              ''
            );
            meta.description = "Update sources.json to the latest Firefox builds";
          };
        }
      );

      formatter = forAllSystems ({ pkgs, ... }: pkgs.nixfmt-tree);

      checks = forAllSystems (
        {
          system,
          pkgs,
          firefoxPackages,
        }:
        let
          all = builtins.attrNames editions;
          expected = map (edition: self.packages.${system}.${attrName edition}) all;
        in
        {
          # Evaluate a minimal NixOS system with every edition enabled, so option
          # or config mistakes in the module fail `nix flake check`.
          module =
            let
              nixos = lib.nixosSystem {
                inherit system;
                modules = [
                  self.nixosModules.default
                  {
                    programs.firefoxnix = {
                      enable = true;
                      editions = all;
                    };
                    boot.loader.grub.enable = false;
                    fileSystems."/" = {
                      device = "nodev";
                      fsType = "tmpfs";
                    };
                    system.stateVersion = "25.11";
                  }
                ];
              };
              inherit (nixos) config;
              installed = map lib.getName config.environment.systemPackages;
            in
            assert lib.all (pkg: builtins.elem (lib.getName pkg) installed) expected;
            pkgs.runCommand "firefoxnix-module-check" { } ''
              # Force the whole system to evaluate, without building it.
              echo ${builtins.unsafeDiscardStringContext config.system.build.toplevel.drvPath} > $out
            '';

          # Evaluate the Home Manager module against a stub of the one option it
          # sets, so mistakes fail `nix flake check` without depending on Home
          # Manager itself.
          home-manager-module =
            let
              hm = lib.evalModules {
                specialArgs = { inherit pkgs; };
                modules = [
                  self.homeModules.default
                  {
                    options.home.packages = lib.mkOption {
                      type = lib.types.listOf lib.types.package;
                      default = [ ];
                    };
                    config.programs.firefoxnix = {
                      enable = true;
                      editions = [
                        "beta"
                        "nightly"
                      ];
                      separateProfiles = false;
                    };
                  }
                ];
              };
              installed = map lib.getName hm.config.home.packages;
            in
            assert
              installed == [
                "firefox-beta-bin"
                "firefox-nightly-bin"
              ];
            pkgs.runCommand "firefoxnix-home-manager-module-check" { } ''
              echo ok > $out
            '';
        }
      );
    };
}
