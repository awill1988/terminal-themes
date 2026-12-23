"""Compile Base16 schemes and select a terminal palette."""

import argparse
import fcntl
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml


def compile_catalog(schemes, output):
    output.mkdir(exist_ok=True)
    catalog = {}
    for slug, spec in schemes.items():
        source = yaml.safe_load(Path(spec["file"]).read_text())
        family = spec["family"]
        mode = source["variant"]
        if not all(re.fullmatch("[a-z0-9][a-z0-9-]*", key) for key in (slug, family)):
            raise ValueError("invalid theme or family name")
        if mode not in ("dark", "light") or any(
            (row["family"], row["polarity"]) == (family, mode)
            for row in catalog.values()
        ):
            raise ValueError(f"invalid or duplicate polarity for {family}")
        colors = {f"base{i:02X}": source["palette"][f"base{i:02X}"] for i in range(16)}
        accent = spec.get("accent") or colors["base0D"]
        if not all(
            re.fullmatch("#[a-fA-F0-9]{6}", color)
            for color in [*colors.values(), accent]
        ):
            raise ValueError(f"invalid RGB value for {slug}")
        row = dict(
            slug=slug, family=family, polarity=mode, accent=accent, base16=colors
        )
        catalog[slug] = row
        (output / f"{slug}.tmTheme").write_bytes(textmate(row))
    (output / "catalog.json").write_text(json.dumps(catalog))


def textmate(row):
    c = [row["base16"][f"base{i:02X}"] for i in range(16)]
    rules = [
        dict(
            settings=dict(
                background=c[0], foreground=c[5], selection=c[2], caret=row["accent"]
            )
        )
    ]
    for scope, slot in (
        ("comment", 3),
        ("string, markup.inserted", 11),
        ("keyword, storage", 14),
        ("constant", 9),
        ("entity.name.function", 13),
        ("entity.name.type", 10),
        ("variable, markup.deleted", 8),
        ("support", 12),
    ):
        rules.append(dict(name=scope, scope=scope, settings=dict(foreground=c[slot])))
    return plistlib.dumps(dict(name="terminal-" + row["slug"], settings=rules))


def outputs(row):
    slug, mode, accent = row["slug"], row["polarity"], row["accent"]
    c = [row["base16"][f"base{i:02X}"] for i in range(16)]
    keys = "black red green yellow blue magenta cyan white".split()
    normal = dict(zip(keys, [c[i] for i in (0, 8, 11, 10, 13, 14, 12, 5)]))
    sections = dict(
        primary=dict(background=c[0], foreground=c[5]),
        cursor=dict(cursor=accent, text=c[0]),
        selection=dict(background=c[2], text=c[5]),
        normal=normal,
        bright=dict(normal, black=c[3], white=c[7]),
    )
    alacritty = "".join(
        f"[colors.{name}]\n"
        + "".join(f'{key} = "{color}"\n' for key, color in colors.items())
        for name, colors in sections.items()
    )
    tmux = f"""set -g status-style 'fg={c[5]},bg={c[1]}'
set -g window-status-current-style 'fg={c[0]},bg={accent},bold'
set -g pane-active-border-style 'fg={accent}'
set -g pane-border-style 'fg={c[3]}'
set -g message-style 'fg={c[5]},bg={c[2]}'
set -g mode-style 'fg={c[5]},bg={c[2]}'
set-environment -g ACTIVE_THEME {slug}
set-environment -g THEME_POLARITY {mode}
"""
    env = f"""export ACTIVE_THEME={slug}
export THEME_POLARITY={mode}
export NVIM_THEME_POLARITY={mode}
export BAT_THEME=terminal-{slug}
export FZF_DEFAULT_OPTS_FILE="$HOME/.local/state/theme/fzf"
"""
    fzf = f"--color=bg:{c[0]},fg:{c[5]},bg+:{c[2]},fg+:{c[5]},hl:{accent},hl+:{accent},prompt:{accent},pointer:{c[11]}\n"
    claude = dict(
        name="Terminal Current",
        base=mode + "-ansi",
        overrides=dict(
            claude=accent,
            text=c[5],
            inverseText=c[0],
            inactive=c[3],
            success=c[11],
            warning=c[10],
            error=c[8],
            userMessageBackground=c[1],
        ),
    )
    agy = dict(
        name="terminal-current",
        base="terminal",
        colors=dict(bg=c[0], fg=c[5], accent=accent, addFg=c[11], removeFg=c[8]),
        code=dict(keyword=c[14], string=c[11], comment=c[3]),
    )
    return {
        "alacritty": alacritty,
        "tmux": tmux,
        "env.zsh": env,
        "fzf": fzf,
        "claude": json.dumps(claude),
        "agy": json.dumps(agy),
        "codex": textmate(row).decode(),
    }


def host_mode():
    if sys.platform == "darwin":
        cmd = ["/usr/bin/defaults", "read", "-g", "AppleInterfaceStyle"]
        return "dark" if query(cmd) == "dark" else "light"
    if shutil.which("reg.exe"):
        value = query(
            [
                "reg.exe",
                "query",
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                "/v",
                "AppsUseLightTheme",
            ]
        )
        return {"0x0": "dark", "0x1": "light"}.get(value.split()[-1] if value else "")
    if shutil.which("gsettings"):
        value = query(
            ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"]
        )
        if value:
            return "dark" if "dark" in value else "light"


def query(cmd):
    return (
        subprocess.run(cmd, capture_output=True, timeout=4)
        .stdout.decode(errors="replace")
        .strip()
        .lower()
    )


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as temp:
        temp.write(content)
    os.replace(temp.name, path)


def publish(files):
    previous = {}
    for path in files:
        if path.is_symlink():
            raise ValueError(f"refusing to overwrite symlink {path}")
        previous[path] = path.read_text() if path.exists() else None
    done = []
    try:
        for path, content in files.items():
            if previous[path] != content:
                atomic_write(path, content)
                done.append(path)
    except BaseException:
        for path in reversed(done):
            if previous[path] is None:
                path.unlink(missing_ok=True)
            else:
                atomic_write(path, previous[path])
        raise


def activate(config, state, row, policy):
    assets = outputs(row)
    files = {state / key: assets[key] for key in ("env.zsh", "fzf", "tmux")}
    for adapter, paths in config["targets"].items():
        for target in paths:
            path = Path(target).expanduser()
            if not path.is_absolute() or path in files or state in path.parents:
                raise ValueError(f"unsafe or duplicate target {target}")
            files[path] = assets[adapter]
    for field, key in (
        ("family", "family"),
        ("polarity", "polarity"),
        ("slug", "active-theme"),
    ):
        files[state / key] = row[field]
    files[state / "theme.json"] = json.dumps(dict(row, policy=policy)) + "\n"
    publish(files)
    if (
        shutil.which("tmux")
        and subprocess.run(["tmux", "has-session"], capture_output=True).returncode == 0
    ):
        subprocess.run(["tmux", "source-file", str(state / "tmux")])


def choose(catalog, current, policy, command, arg):
    row = catalog[current]
    family, mode = row["family"], row["polarity"]
    if command == "set":
        return catalog[arg], "manual"
    if command == "toggle-mode":
        mode = "dark" if mode == "light" else "light"
        policy = "manual"
    if command == "follow-host":
        policy = "host"
    if policy == "host":
        mode = host_mode() or mode
    if command == "set-family":
        family = arg
    if command in ("next", "previous"):
        families = sorted(
            {v["family"] for v in catalog.values() if v["polarity"] == mode}
        )
        if family in families:
            step = 1 if command == "next" else -1
            family = families[(families.index(family) + step) % len(families)]
        elif families:
            family = families[0]
    variants = {v["polarity"]: v for v in catalog.values() if v["family"] == family}
    if not variants:
        raise ValueError("unknown family")
    return variants.get(mode, next(iter(variants.values()))), policy


def pick(catalog, current):
    import shlex

    preview = shlex.join([sys.executable, __file__, "preview"]) + " {}"
    names = [current] + sorted(set(catalog) - {current})
    result = subprocess.run(
        ["fzf", "--no-multi", "--prompt=Theme > ", "--preview", preview],
        input="\n".join(names),
        capture_output=True,
        text=True,
    )
    if result.returncode in (1, 130):
        return None
    result.check_returncode()
    return result.stdout.strip()


def preview(row):
    colors = row["base16"]

    def rgb(color):
        return ";".join(map(str, bytes.fromhex(color[1:])))

    for role, key in (
        ("Terminal", "05"),
        ("  # comment", "03"),
        ("  + added", "0B"),
        ("  - removed", "08"),
        ("  ! warning", "0A"),
        ("  function()", "0D"),
        ("  return", "0E"),
        ("  link", "0C"),
    ):
        print(
            f"\033[48;2;{rgb(colors['base00'])}m\033[38;2;{rgb(colors['base' + key])}m{role:<32}\033[0m"
        )


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("compile")
    build.add_argument("manifest", type=Path)
    build.add_argument("output", type=Path)
    for name in (
        "list",
        "current",
        "next",
        "previous",
        "toggle-mode",
        "follow-host",
        "init",
        "pick",
    ):
        commands.add_parser(name)
    commands.add_parser("sync-host").add_argument(
        "--quiet", "-q", action="store_const", const="quiet", dest="verbosity"
    )
    for name in ("set", "set-family", "preview"):
        commands.add_parser(name).add_argument("selection")
    args = parser.parse_args(sys.argv[1:] or ["list"])
    cmd = args.command
    if cmd == "compile":
        return compile_catalog(json.loads(args.manifest.read_text()), args.output)
    cfg = (
        Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config"))
        / "terminal-themes/config.json"
    )
    config = json.loads(cfg.read_text())
    catalog = json.loads(Path(config["catalog"]).read_text())
    if cmd == "list":
        return print(*sorted(catalog), sep="\n")
    if cmd == "preview":
        return preview(catalog[args.selection])
    state = Path.home() / ".local/state/theme"
    state.mkdir(parents=True, exist_ok=True)
    with (state / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        snapshot = state / "theme.json"
        active = state / "active-theme"
        old = json.loads(snapshot.read_text()) if snapshot.exists() else {}
        current = old.get("slug") or (
            active.read_text().strip() if active.exists() else None
        )
        if current not in catalog:
            current = config["initial"]
        if cmd == "current":
            return print(current)
        if cmd == "pick":
            fcntl.flock(lock, fcntl.LOCK_UN)
            args.selection = pick(catalog, current)
            if not args.selection:
                return
            fcntl.flock(lock, fcntl.LOCK_EX)
            cmd = "set"
        row, policy = choose(
            catalog,
            current,
            old.get("policy", "manual"),
            cmd,
            getattr(args, "selection", None),
        )
        if cmd == "sync-host" and row["slug"] == old.get("slug"):
            return
        activate(config, state, row, policy)
        if getattr(args, "verbosity", None) != "quiet":
            print(row["slug"])


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(f"theme-switch: {error}")
