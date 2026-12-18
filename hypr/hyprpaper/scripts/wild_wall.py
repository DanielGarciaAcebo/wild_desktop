"""Rotación de fondos locales. Hyprpaper sigue siendo el único gestor de fondo."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time

from pixel_transition import EFFECTS, run

WALLS = Path(os.environ.get("WILD_WALL_DIR") or Path.home() / "HDD/walls/Wild-Pixel").expanduser()
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
CURRENT = CACHE / "hyprpaper-current"
LAST = CACHE / "wild-wall-effect"
FILTER = CACHE / "wild-wall-collection"
CONF = Path(__file__).resolve().parents[1] / "hyprpaper.conf"
EXTENSIONS = {".png", ".webp", ".jpeg", ".jpg", ".jxl"}


def read(path):
    try:
        return path.read_text(encoding="utf-8").rstrip("\n")
    except FileNotFoundError:
        return ""


def images(folder):
    for path in folder.rglob("*"):
        if (path.suffix.lower() in EXTENSIONS and path.is_file()
                and not any(c in str(path) for c in ",\r\n")):
            yield path


def collections():
    choices = {"Wild Pixel · Todas las colecciones": WALLS}
    if WALLS.is_dir():
        for path in sorted(WALLS.iterdir()):
            if path.is_dir() and path.name[:2].isdigit():
                label = path.name.replace("-", " ").title()
                choices[label] = path
    return choices


def menu(choices):
    # No usa la rejilla de tres columnas del lanzador de aplicaciones.
    config = Path.home() / ".config"
    css = config / "wofi/style.css"
    colors = config / "wild-themes/current/wofi.colors"
    cmd = ["wofi", "--conf=/dev/null", "--dmenu", "--insensitive",
           "--prompt=Elegir colección", "--columns=1", "--width=460",
           "--lines=" + str(min(10, len(choices))), "--no-custom-entry",
           "--cache-file=/dev/null"]
    if css.is_file() and colors.is_file():
        cmd.extend(["--style", str(css), "--color", str(colors)])
    result = subprocess.run(cmd, text=True, input="\n".join(choices) + "\n",
                            stdout=subprocess.PIPE)
    return choices.get(result.stdout.strip()) if not result.returncode else None


def select_file(folder, previous):
    paths = sorted(images(folder))
    if not paths:
        raise ValueError(f"No hay imágenes compatibles en {folder}.")
    if len(paths) > 1 and previous in paths:
        paths.remove(previous)
    return random.choice(paths)


def next_effect(previous):
    if previous not in EFFECTS:
        return EFFECTS[0]
    return EFFECTS[(EFFECTS.index(previous) + 1) % len(EFFECTS)]


def ctl(*args):
    result = subprocess.run(["hyprctl", *args], text=True, capture_output=True, timeout=3)
    response = result.stdout.strip()
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or response or "hyprctl no respondió.")
    return response


def prepare():
    monitors = [m["name"] for m in json.loads(ctl("-j", "monitors"))
                if not m.get("disabled") and m.get("name")]
    if not monitors:
        raise RuntimeError("Hyprland no informó de ningún monitor activo.")
    if subprocess.run(["pgrep", "-x", "-u", str(os.getuid()), "hyprpaper"],
                      stdout=subprocess.DEVNULL).returncode:
        subprocess.Popen(["hyprpaper", "-c", str(CONF)], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.35)
    return monitors


def set_wallpaper(path, monitors):
    # Dirigir la orden a cada salida, ya que el fondo genérico no pisa los explícitos.
    failures = []
    for name in monitors:
        try:
            reply = ctl("hyprpaper", "wallpaper", f"{name},{path},cover")
            if reply and reply.lower() not in ("ok", "success"):
                raise RuntimeError(reply)
        except (RuntimeError, subprocess.TimeoutExpired) as error:
            failures.append(f"{name}: {error}")
    if failures:
        raise RuntimeError("; ".join(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--menu", action="store_true", help="Elegir una colección con Wofi")
    source.add_argument("--fondo", type=Path, help="Mostrar esta imagen una vez")
    source.add_argument("--todos", action="store_true", help="Mezclar todas las colecciones de Wild Pixel")
    parser.add_argument("--efecto", choices=(*EFFECTS, "ninguno"), help="Forzar un efecto esta vez")
    parser.add_argument("--prueba", action="store_true", help="Mostrar la selección sin cambiar nada")
    args = parser.parse_args()
    choices = collections()
    selected = None
    if args.menu:
        selected = menu(choices)
        if selected is None:
            return
    elif args.todos:
        selected = WALLS

    CACHE.mkdir(parents=True, exist_ok=True)
    with (CACHE / "wild-wall.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return  # Una pulsación mantenida no crea una cola de animaciones.
        folder = selected or Path(read(FILTER) or WALLS)
        if folder not in choices.values():
            folder = WALLS
        if args.fondo:
            path = args.fondo.expanduser().absolute()
            if not path.resolve().is_relative_to(WALLS.resolve()):
                raise ValueError(f"Elige una imagen de {WALLS}.")
            if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
                raise ValueError(f"Archivo no disponible o extensión no admitida: {path}")
            if any(c in str(path) for c in ",\r\n"):
                raise ValueError("Hyprpaper necesita una ruta sin comas ni saltos de línea.")
        else:
            path = select_file(folder, Path(read(CURRENT)))
        effect = args.efecto or next_effect(read(LAST))
        print(f"{effect}: {path}", flush=True)
        if args.prueba:
            return
        monitors = prepare()
        run(effect, lambda: set_wallpaper(path, monitors))
        CURRENT.write_text(str(path) + "\n", encoding="utf-8")
        if effect in EFFECTS:
            LAST.write_text(effect + "\n", encoding="utf-8")
        if selected:
            FILTER.write_text(str(selected) + "\n", encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        sys.exit(f"Wild: {error}")
