import json
import os
import plistlib
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

import themes


class Themes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        manifest = {}
        for name in ["one-dark", "two-dark", "one-light"]:
            family, mode = name.split("-")
            source = self.root / name
            source.write_text(
                json.dumps(
                    dict(
                        variant=mode,
                        palette={f"base{i:02X}": f"#{i:06x}" for i in range(16)},
                    )
                )
            )
            manifest[name] = dict(file=str(source), family=family)
        themes.compile_catalog(manifest, self.root)
        self.catalog = json.loads((self.root / "catalog.json").read_text())
        self.row = self.catalog["one-dark"]

    def test_adapters(self):
        out = themes.outputs(self.row)
        self.assertEqual(
            tomllib.loads(out["alacritty"])["colors"]["normal"]["blue"], "#00000d"
        )
        self.assertEqual(
            plistlib.loads(out["codex"].encode())["name"], "terminal-one-dark"
        )
        self.assertEqual(json.loads(out["claude"])["base"], "dark-ansi")
        self.assertEqual(json.loads(out["agy"])["colors"]["fg"], "#000005")
        self.assertIn("BAT_THEME=terminal-one-dark", out["env.zsh"])

    def test_navigation(self):
        for command in ("previous", "next"):
            row, policy = themes.choose(
                self.catalog, "one-dark", "manual", command, None
            )
            self.assertEqual(row["family"], "two")
        with patch.object(themes, "host_mode", return_value="light"):
            row, policy = themes.choose(
                self.catalog, "one-dark", "manual", "sync-host", None
            )
            self.assertEqual(row, self.row)
            row, policy = themes.choose(
                self.catalog, "one-dark", "manual", "follow-host", None
            )
            self.assertEqual((row["polarity"], policy), ("light", "host"))
            row, policy = themes.choose(
                self.catalog, "one-light", "host", "toggle-mode", None
            )
            self.assertEqual((row, policy), (self.row, "manual"))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            themes.compile_catalog(
                {
                    "invalid": dict(
                        file=str(self.root / "one-dark"), family="x", accent="red;"
                    )
                },
                self.root,
            )
        with self.assertRaises(ValueError):
            themes.choose(self.catalog, "one-dark", "manual", "set-family", "missing")

    def test_rollback(self):
        first = self.root / "first"
        second = self.root / "second"
        first.write_text("prior")
        write = themes.atomic_write

        def failing(path, content):
            if path == second:
                raise OSError("full")
            write(path, content)

        with (
            patch.object(themes, "atomic_write", side_effect=failing),
            self.assertRaises(OSError),
        ):
            themes.publish({first: "edited", second: "new"})
        self.assertEqual(first.read_text(), "prior")
        second.symlink_to(first)
        with self.assertRaises(ValueError):
            themes.publish({second: "edited"})

    def test_cancel(self):
        config = self.root / ".config/terminal-themes/config.json"
        config.parent.mkdir(parents=True)
        config.write_text(
            json.dumps(
                dict(
                    catalog=str(self.root / "catalog.json"),
                    initial="one-dark",
                    targets={},
                )
            )
        )
        with (
            patch.dict(
                os.environ,
                {"HOME": str(self.root), "XDG_CONFIG_HOME": str(self.root / ".config")},
            ),
            patch.object(themes, "pick", return_value=None),
            patch("sys.argv", ["theme-switch", "pick"]),
        ):
            themes.main()
            self.assertFalse((self.root / ".local/state/theme/theme.json").exists())
