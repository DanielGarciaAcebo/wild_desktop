"""Paletas de Wild. Ningún cambio de tono modifica los archivos versionados."""

import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import extras
import terminal

ROOT = Path(__file__).resolve().parent
CURRENT = ROOT / "current"
ORDER = ("mora", "lavanda", "malva", "berenjena")
# Wofi usa posiciones numéricas. No depender del orden de las claves en JSON.
KEYS = ("borde", "base", "placa", "canto", "malva", "texto", "suave", "salvia", "rosa")


def load_themes():
    files = {path.stem: path for path in (ROOT / "themes").glob("*.json")}
    themes = {}
    for key in [*ORDER, *sorted(files.keys() - set(ORDER))]:
        path = ROOT / "themes" / f"{key}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not re.fullmatch(r"[a-z0-9_-]+", key):
            raise ValueError(f"{path.name}: se espera un objeto JSON y un nombre de archivo sencillo")
        name, colors = data.get("name"), data.get("colors")
        if not isinstance(name, str) or not re.fullmatch(r"[\w -]{1,28}", name) or not name.strip():
            raise ValueError(f"{path.name}: nombre no válido")
        if not isinstance(colors, dict) or set(colors) != set(KEYS):
            raise ValueError(f"{path.name}: se necesitan estos colores: {', '.join(KEYS)}")
        for role, value in colors.items():
            if not isinstance(value, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}", value):
                raise ValueError(f"{path.name}: {role} debe ser #RRGGBB")
        if any(name.casefold() == t["name"].casefold() for t in themes.values()):
            raise ValueError(f"{path.name}: nombre de paleta repetido")
        themes[key] = data
    return themes


def read_id(themes):
    try:
        selected = json.loads((CURRENT / "theme.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return ORDER[0]
    if not isinstance(selected, dict) or not isinstance(selected.get("id"), str):
        raise ValueError("Estado no válido. Selecciona un tono por su nombre para regenerarlo.")
    return selected["id"] if selected["id"] in themes else ORDER[0]


def render(key, themes):
    c = themes[key]["colors"]
    css = "".join(f"@define-color {role:<8} {c[role]};\n" for role in KEYS)
    return {
        "wofi.colors": "".join(c[role] + "\n" for role in KEYS),
        **terminal.render(c),
        **extras.render(c),
        "palettes.js": (f"window.WILD_PALETTES = {json.dumps(themes)};\n"
                        f"window.WILD_ACTIVE = {json.dumps(key)};\n"),
        "palette.css": css,
        "theme.json": json.dumps({"id": key}) + "\n",
    }


def write_files(files):
    """Preparar en el mismo disco; publicar el identificador al final."""
    if CURRENT.is_symlink():
        raise ValueError(f"{CURRENT} no debe ser un enlace simbólico")
    CURRENT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CURRENT) as tmp:
        pending = []
        for name, content in files.items():
            if Path(name).name != name or name in ("", ".", ".."):
                raise ValueError(f"Ruta de salida no válida: {name}")
            target = CURRENT / name
            if target.is_symlink() or (target.exists() and not target.is_file()):
                raise ValueError(f"No se sustituirá {target}")
            raw = content.encode("utf-8")
            if target.exists() and target.read_bytes() == raw:
                continue
            staged = Path(tmp) / name
            staged.write_bytes(raw)
            pending.append((staged, target))
        for staged, target in pending:
            staged.replace(target)


def apply(themes, requested=None, *, cycle=False):
    # Serializa los cambios si se pulsa varias veces el atajo de alternar.
    directory = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        key = requested if requested is not None else read_id(themes)
        if cycle:
            choices = list(themes)
            key = choices[(choices.index(key) + 1) % len(choices)]
        write_files(render(key, themes))
        return key
    finally:
        os.close(directory)


def reload_desktop():
    """Un servicio apagado no impide que los demás lean el tema."""
    if ROOT.parent != (Path.home() / ".config").resolve():
        print("Copia de trabajo: temas generados sin tocar la sesión.", file=sys.stderr)
        return
    commands = [
        ["pkill", "-USR2", "-u", str(os.getuid()), "-x", "waybar"],
        ["makoctl", "reload"],
    ]
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        commands.append(["hyprctl", "reload"])
    for cmd in commands:
        if not shutil.which(cmd[0]):
            continue
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=4)
            if result.returncode and not (cmd[0] == "pkill" and result.returncode == 1):
                print(f"{cmd[0]}: {result.stderr.strip() or 'no se pudo recargar'}", file=sys.stderr)
        except (OSError, subprocess.TimeoutExpired) as exc:
            print(f"{cmd[0]}: {exc}", file=sys.stderr)
