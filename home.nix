{
  config,
  lib,
  pkgs,
  ...
}:
let
  inherit (lib) mkOption types;
  cfg = config.programs.terminal-themes;
  cli = "${cfg.package}/bin/theme-switch";
  manifest = pkgs.writeText "themes.json" (builtins.toJSON cfg.schemes);
  compiled = pkgs.runCommand "terminal-themes-catalog" { } ''
    ${cli} compile ${manifest} "$out"
  '';
in
{
  options.programs.terminal-themes = {
    package = mkOption {
      type = types.package;
      default = pkgs.callPackage ./package.nix { };
    };
    initial = mkOption {
      type = types.nullOr types.str;
      default = null;
      description = "Initial slug. Set to install the selector.";
    };
    schemes = mkOption {
      type = types.attrsOf (
        types.submodule {
          options = {
            file = mkOption {
              type = types.path;
              description = "Base16 YAML with variant and palette.";
            };
            family = mkOption { type = types.str; };
            accent = mkOption {
              type = types.nullOr types.str;
              default = null;
            };
          };
        }
      );
      default = { };
    };
    targets = mkOption {
      type = types.attrsOf (types.listOf types.str);
      default = { };
      description = "Dedicated writable files per adapter (alacritty, claude, agy, codex).";
    };
  };
  config = lib.mkIf (cfg.initial != null) {
    assertions = [
      {
        assertion = builtins.hasAttr cfg.initial cfg.schemes;
        message = "Unknown initial terminal theme";
      }
      {
        assertion = lib.all (
          key:
          builtins.elem key [
            "alacritty"
            "claude"
            "agy"
            "codex"
          ]
        ) (builtins.attrNames cfg.targets);
        message = "Unknown terminal theme target";
      }
    ];
    home.packages = [ cfg.package ];
    xdg.configFile."terminal-themes/config.json".text = builtins.toJSON {
      inherit (cfg) initial targets;
      catalog = "${compiled}/catalog.json";
    };
    programs.bat.themes = lib.mapAttrs' (
      name: _:
      lib.nameValuePair "terminal-${name}" {
        src = compiled;
        file = "${name}.tmTheme";
      }
    ) cfg.schemes;
    home.activation.terminalThemes = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
      run env XDG_CONFIG_HOME=${lib.escapeShellArg config.xdg.configHome} ${cli} init
    '';
  };
}
