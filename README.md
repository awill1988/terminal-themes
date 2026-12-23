# terminal-themes

Switch Base16 palettes without rebuilding Home Manager. The consumer supplies
YAML schemes and selects writable destinations for native theme files.

## Home Manager

Add `github:awill1988/terminal-themes` as a flake input named `terminal-themes`.
Set its `inputs.nixpkgs.follows` to `"nixpkgs"`. Include this module in your
Home Manager configuration.

```nix
{
  imports = [ inputs.terminal-themes.homeManagerModules.default ];
  programs.terminal-themes = {
    initial = "studio-dark";
    schemes = {
      studio-dark = { family = "studio"; file = ./dark.yaml; };
      studio-light = { family = "studio"; file = ./light.yaml; };
    };
    targets = {
      alacritty = [ "~/.config/alacritty/current-theme.toml" ];
      claude = [ "~/.claude/themes/terminal-current.json" ];
      codex = [ "~/.codex/themes/terminal-current.tmTheme" ];
      agy = [ "~/.gemini/antigravity-cli/themes/terminal-current.json" ];
    };
  };
}
```

Each file needs a `variant` of `dark` or `light` and a `palette` mapping
`base00` through `base0F` to quoted `#rrggbb` values. Optionally set
`accent` alongside `family` to override `base0D`. Use lowercase slugs.
Activation preserves installed selections still present in the catalog.

## Usage

- `theme-switch list` and `theme-switch current` inspect selections.
- `theme-switch pick` previews in fzf. Enter applies and Escape cancels.
- `theme-switch next` and `theme-switch previous` cycle families with the current polarity.
- `theme-switch set studio-light` and `theme-switch toggle-mode` select manual mode.
- `theme-switch follow-host` opts into host polarity. Call `theme-switch sync-host --quiet`
  at startup or on OS appearance changes. `theme-switch set-family studio`
  retains the policy.

Use dedicated target files. Activation and switching replace their contents.
The selector serializes writers and attempts rollback on write errors.
After interruption, run `theme-switch init` to reapply the last snapshot.
Runtime files remain after uninstall.

## Consumers

Import the [Alacritty](https://alacritty.org/config-alacritty.html) TOML.
Select `custom:terminal-current` in [Claude Code](https://code.claude.com/docs/en/terminal-config)
and `terminal-current` in [Antigravity](https://antigravity.google/docs/themes/?tab=cli)
and [Codex](https://learn.chatgpt.com/docs/cli-customization).
Codex uses the theme for syntax highlighting. Restart clients that cache themes.

Source `~/.local/state/theme/env.zsh` on shell startup and after changes for
bat and fzf. Enable Home Manager's bat module to install the generated themes.
Source `~/.local/state/theme/tmux` from tmux configuration. The selector also
refreshes the reachable tmux server. Other consumers can watch the parent of
`~/.local/state/theme/theme.json` for atomic replacements and read the
`slug`, `family`, `polarity`, `accent`, `base16` and `policy` fields.

## Development

`nix build` builds the CLI. `nix flake check` runs lint and the selector tests.
Run `./result/bin/theme-switch --help` to inspect commands.
