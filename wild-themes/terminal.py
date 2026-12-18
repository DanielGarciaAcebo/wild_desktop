"""Colores de Alacritty, Fastfetch (ANSI) y Mako para el tema activo."""


def _mix(a: str, b: str, weight: float) -> str:
    """Mezcla dos tonos RGB; weight indica la proporción del segundo."""
    first, second = bytes.fromhex(a[1:]), bytes.fromhex(b[1:])
    return "#" + bytes(round(x + (y - x) * weight) for x, y in zip(first, second)).hex()


def render(colors: dict[str, str]) -> dict[str, str]:
    c = colors
    # Fastfetch utiliza magenta y verde. Los demás tonos mantienen su
    # significado ANSI para que los mensajes de la terminal se distingan.
    normal = {
        "black": c["base"],
        "red": c["rosa"],
        "green": c["salvia"],
        "yellow": _mix(c["texto"], "#ffbd55", 0.65),
        "blue": _mix(c["malva"], "#79bfff", 0.65),
        "magenta": c["malva"],
        "cyan": _mix(c["salvia"], "#62dbe8", 0.65),
        "white": c["suave"],
    }
    bright = {key: _mix(value, c["texto"], 0.40) for key, value in normal.items()}
    bright["black"] = _mix(c["canto"], c["suave"], 0.55)
    bright["white"] = c["texto"]
    sections = {
        "primary": {"background": c["borde"], "foreground": c["texto"]},
        "cursor": {"text": c["borde"], "cursor": c["salvia"]},
        "selection": {"text": c["borde"], "background": c["malva"]},
        "normal": normal,
        "bright": bright,
    }
    alacritty = "".join(
        f"[colors.{name}]\n"
        + "".join(f'{key} = "{value}"\n' for key, value in entries.items())
        + "\n"
        for name, entries in sections.items()
    )
    mako = f"""background-color={c['base']}fa
text-color={c['texto']}ff
border-color={c['malva']}ff
progress-color=over {c['salvia']}38

[urgency=low]
border-color={c['canto']}ff

[urgency=critical]
border-color={c['rosa']}ff
background-color={c['placa']}ff
"""
    return {"alacritty.toml": alacritty, "mako.conf": mako}
