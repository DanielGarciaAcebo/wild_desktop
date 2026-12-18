"""Cortinas de píxeles para Wild. La capa solo existe durante el cambio."""

from functools import lru_cache
from pathlib import Path
import random
import re
import sys
import time

EFFECTS = ("cascada", "rombo", "mosaico")
SECONDS = 0.48  # Duración de cada pasada: primero cubre, luego descubre.
ROWS = 36
BAND = 0.145
DEFAULTS = {"base": "39284c", "placa": "4a365f", "canto": "80668f",
            "malva": "cfaddf", "salvia": "becfb9"}


def palette(path=None):
    """Colores opacos ARGB de la paleta actual; Mora al primer inicio."""
    colors = DEFAULTS.copy()
    if path is None:
        path = Path.home() / ".config/wild-themes/current/palette.css"
    try:
        css = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        css = ""
    for role, value in re.findall(r"@define-color\s+(\w+)\s+#([0-9a-fA-F]{6});", css):
        if role in colors:
            colors[role] = value
    return tuple(int("ff" + code, 16) for code in colors.values())


@lru_cache(maxsize=8)
def ranks(effect, cols, rows):
    """Momento en que se pinta cada bloque. Misma geometría en las dos pantallas."""
    rng = random.Random(731)
    delays = [rng.random() * 0.34 for _ in range(cols)]
    order = []
    for y in range(rows):
        for x in range(cols):
            if effect == "cascada":
                rank = y / rows + delays[x]
            elif effect == "rombo":
                rank = abs(x + 0.5 - cols / 2) + abs(y + 0.5 - rows / 2)
            else:  # Mosaico: primero las casillas pares, luego las impares.
                rank = 0.42 * ((x + y) % 2) + 0.32 * rng.random()
                rank += 0.26 * (x + y) / (cols + rows)
            order.append(rank)
    lo, hi = min(order), max(order)
    return tuple((v - lo) / (hi - lo) for v in order)


def paint(cr, width, height, effect, colors, progress, opening):
    """Construye la máscara a baja resolución y amplía sin interpolar."""
    import cairo

    if width <= 0 or height <= 0:
        return
    cols = min(160, max(8, round(ROWS * width / height)))
    order = ranks(effect, cols, ROWS)
    tile = cairo.ImageSurface(cairo.FORMAT_ARGB32, cols, ROWS)
    pixels = tile.get_data().cast("I")
    base, plate, edge, light, spark = colors
    phase = max(0.0, min(progress, 1.0)) * (1 + BAND)
    for i, t in enumerate(order):
        d = (BAND + t - phase) if opening else (phase - t)
        if d <= 0:
            color = 0
        elif d < 0.024:
            color = spark
        elif d < 0.059:
            color = light
        elif d < 0.095:
            color = edge
        elif d < BAND:
            color = plate
        else:
            color = base
        pixels[i] = color
    tile.mark_dirty()
    cr.save()
    cr.set_operator(cairo.OPERATOR_SOURCE)
    cr.scale(width / cols, height / ROWS)
    cr.set_source_surface(tile, 0, 0)
    cr.get_source().set_filter(cairo.FILTER_NEAREST)
    cr.get_source().set_extend(cairo.EXTEND_PAD)
    cr.paint()
    cr.restore()


def run(effect, change):
    """Ejecuta change una sola vez, incluso si GTK no puede abrir una capa."""
    if effect == "ninguno":
        return change()

    try:
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        gi.require_version("GtkLayerShell", "0.1")
        gi.require_foreign("cairo")
        import cairo
        from gi.repository import Gdk, GLib, Gtk, GtkLayerShell as Layer
        display = Gdk.Display.get_default()
        if not display or not display.get_n_monitors() or not Layer.is_supported():
            raise RuntimeError("no hay una sesión Wayland con soporte de capas")
    except (ImportError, ValueError, RuntimeError) as error:
        print(f"Wild: sin animación ({error}).", file=sys.stderr)
        return change()

    colors = palette()
    windows = []
    covered = set()
    started = time.monotonic()
    opening = changed = False
    progress = 0.0
    failure = None

    def draw(win, cr):
        try:
            paint(cr, win.get_allocated_width(), win.get_allocated_height(),
                  effect, colors, progress, opening)
            if progress == 1 and not opening:
                covered.add(win)
        except Exception as error:
            print(f"Wild: no se pudo dibujar la transición: {error}", file=sys.stderr)
            Gtk.main_quit()
        return True

    def tick():
        nonlocal opening, changed, progress, started, failure
        now = time.monotonic()
        if not opening and len(covered) == len(windows):
            # Se ha enviado un fotograma completamente opaco a cada monitor.
            # Mientras responde hyprpaper, la capa no recoge ratón ni teclado.
            changed = True
            try:
                change()
            except Exception as error:
                failure = error
            opening = True
            started = time.monotonic() + 0.065
            progress = 0.0
        elif now - started > SECONDS + 0.7:
            # Una salida se apagó o no recibió el fotograma.
            Gtk.main_quit()
            return False
        else:
            progress = min(1.0, max(0.0, (now - started) / SECONDS))
            if opening and progress == 1:
                Gtk.main_quit()
                return False
        for win in windows:
            win.queue_draw()
        return True

    try:
        for index in range(display.get_n_monitors()):
            win = Gtk.Window()
            windows.append(win)
            win.set_app_paintable(True)
            win.set_decorated(False)
            win.set_accept_focus(False)
            visual = win.get_screen().get_rgba_visual()
            if not visual:
                raise RuntimeError("la pantalla no admite transparencia")
            win.set_visual(visual)
            Layer.init_for_window(win)
            Layer.set_namespace(win, "wild-wall-transition")
            Layer.set_monitor(win, display.get_monitor(index))
            Layer.set_layer(win, Layer.Layer.BOTTOM)
            Layer.set_keyboard_mode(win, Layer.KeyboardMode.NONE)
            Layer.set_exclusive_zone(win, -1)
            for edge in (Layer.Edge.TOP, Layer.Edge.BOTTOM, Layer.Edge.LEFT, Layer.Edge.RIGHT):
                Layer.set_anchor(win, edge, True)
            win.connect("realize", lambda w: w.input_shape_combine_region(cairo.Region()))
            win.connect("draw", draw)
            win.show()
        started = time.monotonic()
        GLib.timeout_add(20, tick)
        Gtk.main()
    except Exception as error:
        print(f"Wild: sin animación ({error}).", file=sys.stderr)
    finally:
        for win in windows:
            win.destroy()
    if failure:
        raise failure
    if not changed:
        change()
