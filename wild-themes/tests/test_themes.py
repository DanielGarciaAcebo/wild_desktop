"""Pruebas sin compositor ni procesos de escritorio: solo configuración temporal."""

import configparser
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
import main
import theme_manager as manager


class ThemeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "wild-themes"
        shutil.copytree(SOURCE / "themes", self.root / "themes")
        self.current = self.root / "current"
        self.enterContext(patch.object(manager, "ROOT", self.root))
        self.enterContext(patch.object(manager, "CURRENT", self.current))
        self.themes = manager.load_themes()

    def test_cycle_and_reopen(self):
        self.assertEqual(manager.apply(self.themes), "mora")
        for tone in ("lavanda", "malva", "berenjena", "mora"):
            self.assertEqual(manager.apply(self.themes, cycle=True), tone)
            self.assertEqual(manager.apply(manager.load_themes()), tone)
            c = self.themes[tone]["colors"]
            self.assertEqual((self.current / "wofi.colors").read_text().splitlines(),
                             [c[name] for name in manager.KEYS])
            term = tomllib.loads((self.current / "alacritty.toml").read_text())
            self.assertEqual(term["colors"]["primary"]["background"], c["borde"])
            self.assertIn(c["base"], (self.current / "mako.conf").read_text())
            self.assertIn(c["malva"], (self.current / "palette.css").read_text())
            scheme = configparser.ConfigParser()
            scheme.read(self.current / "Wild.colors")
            self.assertTrue(scheme.has_section("Colors:Selection"))
            self.assertEqual(ElementTree.parse(self.current / "Wild.icls").getroot().tag, "scheme")

    def test_cancel_does_not_change_selection_or_reload(self):
        manager.apply(self.themes, "berenjena")
        with patch("main.subprocess.run", return_value=subprocess.CompletedProcess([], 1, "")), \
             patch("main.manager.reload_desktop") as reload, patch.object(sys, "argv", ["main.py"]):
            main.main()
        reload.assert_not_called()
        self.assertEqual(manager.read_id(self.themes), "berenjena")

    def test_picker_takes_only_its_own_rows(self):
        def choose_second(cmd, **kwargs):
            return subprocess.CompletedProcess(cmd, 0, kwargs["input"].splitlines()[1])
        with patch("main.subprocess.run", side_effect=choose_second):
            self.assertEqual(main.choose(self.themes), "lavanda")
        with patch("main.subprocess.run", return_value=subprocess.CompletedProcess([], 0, "otro")):
            self.assertIsNone(main.choose(self.themes))

    def test_invalid_theme_keeps_previous_outputs(self):
        manager.apply(self.themes, "lavanda")
        path = self.root / "themes/mora.json"
        theme = json.loads(path.read_text())
        theme["colors"]["base"] = "#000000; color: red"
        path.write_text(json.dumps(theme))
        with self.assertRaises(ValueError):
            manager.apply(manager.load_themes())
        self.assertEqual(manager.read_id(self.themes), "lavanda")

    def test_refuse_output_link_before_publishing(self):
        manager.apply(self.themes, "malva")
        before = (self.current / "wofi.colors").read_bytes()
        outside = self.root / "another-file"
        outside.write_text("original")
        css = self.current / "palette.css"
        css.unlink()
        css.symlink_to(outside)
        with self.assertRaises(ValueError):
            manager.apply(self.themes, "lavanda")
        self.assertEqual(outside.read_text(), "original")
        self.assertEqual((self.current / "wofi.colors").read_bytes(), before)
        self.assertEqual(manager.read_id(self.themes), "malva")


if __name__ == "__main__":
    unittest.main()
