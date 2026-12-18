#!/usr/bin/env python3
"""Selector global de Wild: sin argumentos abre el menú de Wofi."""

import argparse
from html import escape
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import theme_manager as manager


def choose(themes):
    active = manager.read_id(themes)
    rows = {}
    for key, theme in themes.items():
        colors = theme["colors"]
        samples = "".join(
            f'<span foreground="{colors[role]}">■</span>'
            for role in ("canto", "malva", "salvia")
        )
        suffix = "  [actual]" if key == active else ""
        row = f'{samples}   {escape(theme["name"])}{suffix}'
        rows[row] = key

    # El estilo se comparte, pero no las tres columnas ni las dimensiones de drun.
    # No hace falta escribir el estado si el usuario cancela la primera selección.
    with tempfile.TemporaryDirectory(prefix="wild-menu-") as tmp:
        colors_file = Path(tmp) / "wofi.colors"
        colors_file.write_text("".join(
            themes[active]["colors"][role] + "\n" for role in manager.KEYS
        ), encoding="utf-8")
        cmd = [
            "wofi", "--conf=/dev/null", "--dmenu", "--allow-markup",
            "--style", str(manager.ROOT.parent / "wofi/style.css"),
            "--color", str(colors_file), "--columns=1", f"--lines={min(len(rows), 8)}",
            "--width=370", "--hide-scroll", "--no-custom-entry", "--insensitive",
            "--cache-file=/dev/null", "--prompt=Elegir tono",
        ]
        result = subprocess.run(cmd, text=True, input="\n".join(rows) + "\n",
                                stdout=subprocess.PIPE)
    if result.returncode:
        return None
    answer = result.stdout.strip()
    for row, key in rows.items():
        if answer == row or answer == re.sub(r"<[^>]+>", "", row):
            return key
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("tono", nargs="?", help="Nombre de una paleta")
    action.add_argument("--lista", action="store_true", help="Mostrar los tonos disponibles")
    action.add_argument("--actual", action="store_true", help="Mostrar el tono seleccionado")
    action.add_argument("--siguiente", action="store_true", help="Pasar al siguiente tono")
    action.add_argument("--ensure", action="store_true", help="Preparar archivos al iniciar la sesión")
    action.add_argument("--recargar", action="store_true", help="Reaplicar el tono guardado")
    parser.add_argument("--sin-recargar", action="store_true", help="Generar los archivos sin avisar a las aplicaciones")
    args = parser.parse_args()
    themes = manager.load_themes()
    if args.lista:
        for theme in themes.values():
            print(theme["name"])
        return
    if args.actual:
        print(themes[manager.read_id(themes)]["name"])
        return
    key = None
    if args.tono is not None:
        query = args.tono.strip().casefold()
        key = next((k for k, t in themes.items() if query in (k, t["name"].casefold())), None)
        if key is None:
            parser.error("Tono desconocido. Consulta --lista.")
    elif not (args.siguiente or args.ensure or args.recargar):
        key = choose(themes)
        if key is None:
            return

    selected = manager.apply(themes, key, cycle=args.siguiente)
    if not args.ensure:
        print("Tema:", themes[selected]["name"])
        if not args.sin_recargar:
            manager.reload_desktop()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(f"Wild: {error}")
