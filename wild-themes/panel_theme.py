"""Colores compartidos por los tres paneles Wild (GTK 3)."""

import json
import re
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk


ROOT = Path(__file__).resolve().parent
PALETTE = ROOT / "current" / "palette.css"
DEFAULT = ROOT / "themes" / "mora.json"
NAMES = ("borde", "base", "placa", "canto", "malva", "texto", "suave", "salvia", "rosa")


def palette_css():
    """Usa Mora también antes de la primera selección de tema."""
    try:
        css = PALETTE.read_text(encoding="utf-8")
        colors = dict(re.findall(r"@define-color\s+(\w+)\s+(#[0-9a-fA-F]{6})\s*;", css))
    except OSError:
        colors = {}
    if not all(name in colors for name in NAMES):
        colors = json.loads(DEFAULT.read_text(encoding="utf-8"))["colors"]
    return "".join(f"@define-color {key} {colors[key]};\n" for key in NAMES)


class PanelTheme:
    def __init__(self, style_path):
        self.style = style_path.read_text(encoding="utf-8")
        self.provider = Gtk.CssProvider()
        self.last = None
        self.refresh()
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), self.provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        # Un stat por segundo; también detecta si se sustituye el directorio current.
        GLib.timeout_add_seconds(1, self.refresh)

    def refresh(self):
        try:
            info = PALETTE.stat()
            stamp = (info.st_ino, info.st_mtime_ns)
        except OSError:
            stamp = ()
        if stamp != self.last:
            self.last = stamp
            try:
                self.provider.load_from_data((palette_css() + self.style).encode("utf-8"))
            except (OSError, ValueError, KeyError, TypeError, GLib.Error) as error:
                print(f"No se pudo cargar el tema de Wild: {error}", file=sys.stderr)
        return GLib.SOURCE_CONTINUE
