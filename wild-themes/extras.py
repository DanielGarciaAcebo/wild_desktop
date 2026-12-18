"""Exportaciones optativas. Este módulo no accede a los perfiles de usuario."""


def _kde(c):
    """Esquema de KColorScheme: los valores se expresan como R,G,B decimales."""
    rgb = {k: ",".join(map(str, bytes.fromhex(v[1:]))) for k, v in c.items()}
    lines = ["[General]", "Name=Wild", "ColorScheme=Wild"]
    backgrounds = {
        "Window": "base", "Header": "borde", "Button": "placa",
        "View": "borde", "Tooltip": "placa", "Selection": "malva",
        "Complementary": "base",
    }
    for role, bg in backgrounds.items():
        selected = role == "Selection"
        lines += ["", f"[Colors:{role}]", f"BackgroundNormal={rgb[bg]}",
                  f"BackgroundAlternate={rgb['malva' if selected else 'placa']}",
                  f"DecorationFocus={rgb['malva']}", f"DecorationHover={rgb['salvia']}"]
        for state, key in {
            "Normal": "texto", "Inactive": "suave", "Active": "malva",
            "Link": "malva", "Visited": "suave", "Positive": "salvia",
            "Negative": "rosa", "Neutral": "texto",
        }.items():
            lines.append(f"Foreground{state}={rgb['borde' if selected else key]}")
    return "\n".join(lines) + "\n"


def _idea(c):
    """Esquema del editor; la interfaz del IDE conserva su tema."""
    lines = [f'<scheme name="Wild {c["base"]}" version="142" parent_scheme="Darcula">',
             '  <colors>']
    for name, key in {
        "CARET_COLOR": "malva", "CARET_ROW_COLOR": "placa",
        "GUTTER_BACKGROUND": "borde", "LINE_NUMBERS_COLOR": "suave",
        "SELECTION_BACKGROUND": "malva", "SELECTION_FOREGROUND": "borde",
        "CONSOLE_BACKGROUND_KEY": "borde", "INDENT_GUIDE": "canto",
    }.items():
        lines.append(f'    <option name="{name}" value="{c[key][1:]}" />')
    lines += ["  </colors>", "  <attributes>"]
    for name, key in {
        "TEXT": "texto", "DEFAULT_KEYWORD": "malva", "DEFAULT_STRING": "salvia",
        "DEFAULT_NUMBER": "rosa", "DEFAULT_LINE_COMMENT": "suave",
        "DEFAULT_BLOCK_COMMENT": "suave", "DEFAULT_FUNCTION_DECLARATION": "malva",
    }.items():
        lines += [f'    <option name="{name}">', '      <value>',
                  f'        <option name="FOREGROUND" value="{c[key][1:]}" />']
        if name == "TEXT":
            lines.append(f'        <option name="BACKGROUND" value="{c["base"][1:]}" />')
        lines += ["      </value>", "    </option>"]
    return "\n".join(lines + ["  </attributes>", "</scheme>", ""])


def _spicetify(c):
    keys = {
        "text": "texto", "subtext": "suave", "main": "base", "sidebar": "borde",
        "player": "borde", "card": "placa", "shadow": "borde", "selected-row": "suave",
        "button": "malva", "button-active": "salvia", "button-disabled": "canto",
        "tab-active": "placa", "notification": "placa", "notification-error": "rosa",
        "misc": "suave",
    }
    return "[Wild]\n" + "".join(f"{k} = {c[v][1:]}\n" for k, v in keys.items())


def render(colors: dict[str, str]) -> dict[str, str]:
    """Recibe la paleta validada y devuelve archivos de texto sin rutas."""
    c = colors
    return {
        "gtk.css": f"""/* Acentos simbólicos para temas GTK compatibles. */
@define-color theme_selected_bg_color {c['malva']};
@define-color theme_selected_fg_color {c['borde']};
@define-color accent_color {c['malva']};
@define-color accent_bg_color {c['malva']};
@define-color accent_fg_color {c['borde']};
""",
        "Wild.colors": _kde(c),
        "Wild.icls": _idea(c),
        "zen.css": f"""/* Zen: solo la interfaz, no las páginas. */
:root {{
    --zen-primary-color: {c['malva']} !important;
    --toolbar-bgcolor: {c['base']} !important;
    --toolbar-color: {c['texto']} !important;
    --toolbar-field-background-color: {c['borde']} !important;
    --toolbar-field-color: {c['texto']} !important;
    --tab-selected-bgcolor: {c['placa']} !important;
    --tab-selected-textcolor: {c['texto']} !important;
}}
#urlbar-input::selection {{
    background-color: {c['malva']} !important;
    color: {c['borde']} !important;
}}
""",
        "wild.theme.css": f"""/**
 * @name Wild
 * @author Wild Desktop
 * @version 1.0.0
 * @description Paleta oscura local para Vesktop.
 */
.theme-dark, .theme-darker, .theme-midnight {{
    --background-base-lowest: {c['borde']} !important;
    --background-base-lower: {c['base']} !important;
    --background-base-low: {c['placa']} !important;
    --background-primary: {c['base']} !important;
    --background-secondary: {c['borde']} !important;
    --background-tertiary: {c['placa']} !important;
    --text-default: {c['texto']} !important;
    --text-normal: {c['texto']} !important;
    --text-muted: {c['suave']} !important;
    --text-link: {c['malva']} !important;
    --header-primary: {c['texto']} !important;
    --interactive-normal: {c['suave']} !important;
    --interactive-hover: {c['malva']} !important;
}}
""",
        "color.ini": _spicetify(c),
        "user.css": """/* El resto de colores lo aporta color.ini. */
::selection {
    background-color: var(--spice-button);
    color: var(--spice-sidebar);
}
""",
    }
