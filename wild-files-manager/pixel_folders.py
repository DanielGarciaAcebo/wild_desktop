"""Carpetas de Wild Files: cada casilla se pinta como un bloque de 2 × 2 px."""

from functools import lru_cache

import gi

gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gtk", "3.0")
from gi.repository import GdkPixbuf, Gtk


# Contorno, sombra, cara y brillo. El punto deja ver el fondo de la fila.
ROLES = {"#": "borde", "s": "canto", "m": "malva", "L": "texto"}
FOLDER = (
    ".####.......",
    "#LLmm######.",
    "#mmmmmmmmm#.",
    "#sLLLLLLLs#.",
    "#sLLL######.",
    "#####LLLLLm#",
    "#Lmmmmmmmms#",
    "#Lmmmmmmmms#",
    "#Lmmmmmmmms#",
    "#ssssssssss#",
    ".##########.",
)
MARKS = {
    "folder-new-symbolic":       ("mm#mm", "m###m", "mm#mm"),
    "folder-download-symbolic":  ("mm#mm", "#####", "m###m", "ss#ss"),
    "folder-documents-symbolic": ("#####", "mmmmm", "####m"),
}


@lru_cache(maxsize=24)
def draw_folder(colors, kind):
    rows = list(FOLDER)
    if kind in MARKS:
        for y, line in enumerate(MARKS[kind], start=6):
            rows[y] = rows[y][:4] + line + rows[y][9:]
    width, height = len(rows[0]), len(rows)
    data = [f"{width} {height} {len(colors) + 1} 1", ". c None"]
    data.extend(f"{symbol} c {color}" for symbol, color in zip(ROLES, colors))
    icon = GdkPixbuf.Pixbuf.new_from_xpm_data(data + rows)
    return icon.scale_simple(width * 2, height * 2, GdkPixbuf.InterpType.NEAREST)


def folder_icon(widget, kind="folder-symbolic"):
    context = widget.get_style_context()
    colors = []
    for role in ROLES.values():
        found, color = context.lookup_color(role)
        if not found:
            return None
        rgb = (color.red, color.green, color.blue)
        colors.append("#" + "".join(f"{round(c * 255):02x}" for c in rgb))
    return draw_folder(tuple(colors), kind)


def place_image(kind):
    if not kind.startswith("folder-"):
        return Gtk.Image.new_from_icon_name(kind, Gtk.IconSize.BUTTON)

    def update(image):
        icon = folder_icon(image, kind)
        if icon is None:
            image.set_from_icon_name(kind, Gtk.IconSize.BUTTON)
        elif image.get_storage_type() != Gtk.ImageType.PIXBUF or image.get_pixbuf() != icon:
            image.set_from_pixbuf(icon)

    image = Gtk.Image()
    image.connect("style-updated", update)
    update(image)
    return image
