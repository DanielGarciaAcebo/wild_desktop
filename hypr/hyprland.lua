-- Configuración de wildfly, migrada de Hyprlang a Lua para Hyprland 0.56.2.
-- Se conservan los valores del ZIP My_PC-config-20261023-173906.zip.
-- Los archivos .conf originales pueden quedarse como copia de seguridad.

-------------------
-- MIS PROGRAMAS --
-------------------
local programs = {
    terminal = "alacritty",
    fileManager = 'python3 "$HOME/.config/wild-files-manager/main.py"',
    menu = "wofi --show drun --allow-images --column 3",
    workJetbrains = "/home/wildfly/Programas/JetBrains/jetbrains-toolbox",
    browser = "/home/wildfly/.local/bin/zen",
}
-- Alternativas que ya estaban desactivadas: firefox, helium-browser.

----------------------
-- ARCHIVOS INCLUIDOS --nemo
----------------------
-- Mismo orden que los source originales.
-- Rutas explícitas: el punto de "config.d" forma parte del nombre de carpeta.
require("./config.d/windowrule.lua")
require("./config.d/autostart.lua")
require("./config.d/binds.lua")(programs)
require("./config.d/layers.lua")
-- El tema y las reglas de wild-audio-panel estaban desactivados y siguen así.

---------------
-- MONITORES --
---------------
hl.monitor({ output = "HDMI-A-2", mode = "1920x1080", position = "0x0", scale = 1 })
hl.monitor({ output = "HDMI-A-1", mode = "1920x1080", position = "1920x0", scale = 1 })

---------------------------
-- VARIABLES DE ENTORNO --
---------------------------
hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_SIZE", "24")
-- El original decía: env = QT_QPA_PLATFORM=xcb
-- Sin la coma, esa línea no establecía QT_QPA_PLATFORM en Hyprland 0.56.2.
-- Conservamos ese comportamiento: no forzamos Qt a XWayland ni cambiamos
-- el valor que pueda llegar del entorno de la sesión.
hl.env("XDG_CURRENT_DESKTOP", "Hyprland")
hl.env("XDG_SESSION_TYPE", "wayland")
hl.env("XDG_SESSION_DESKTOP", "Hyprland")

------------------------
-- APARIENCIA Y ENTRADA --
------------------------
hl.config({
    general = {
        gaps_in = 5,
        gaps_out = 20,
        col = {
            active_border = {
                colors = { "rgba(33ccffee)", "rgba(00ff99ee)" },
                angle = 45,
            },
            inactive_border = "rgba(595959aa)",
        },
        resize_on_border = true,
        extend_border_grab_area = 20,
        hover_icon_on_border = true,
        border_size = 3,
        allow_tearing = false,
        layout = "dwindle",
    },
    decoration = {
        rounding = 10,
        rounding_power = 2,
        active_opacity = 1.0,
        inactive_opacity = 1.0,
        shadow = {
            enabled = true,
            range = 4,
            render_power = 3,
            color = "rgba(1a1a1aee)",
        },
        blur = {
            enabled = true,
            size = 3,
            passes = 1,
            vibrancy = 0.1696,
        },
    },
    animations = {
        enabled = true, -- Equivale al antiguo "yes, please :)".
    },
    master = {
        new_status = "slave",
    },
    misc = {
        force_default_wallpaper = -1,
        disable_hyprland_logo = false,
    },
    input = {
        kb_layout = "es",
        kb_variant = "",
        kb_model = "",
        kb_options = "",
        kb_rules = "",
        follow_mouse = 1,
        sensitivity = 0,
        touchpad = {
            natural_scroll = false,
        },
    },
})

-----------------
-- ANIMACIONES --
-----------------
-- Las mismas cinco curvas y dieciséis animaciones del archivo original.
hl.curve("easeOutQuint", { type = "bezier", points = { { 0.23, 1 }, { 0.32, 1 } } })
hl.curve("easeInOutCubic", { type = "bezier", points = { { 0.65, 0.05 }, { 0.36, 1 } } })
hl.curve("linear", { type = "bezier", points = { { 0, 0 }, { 1, 1 } } })
hl.curve("almostLinear", { type = "bezier", points = { { 0.5, 0.5 }, { 0.75, 1.0 } } })
hl.curve("quick", { type = "bezier", points = { { 0.15, 0 }, { 0.1, 1 } } })

hl.animation({ leaf = "global", enabled = true, speed = 10, bezier = "default" })
hl.animation({ leaf = "border", enabled = true, speed = 5.39, bezier = "easeOutQuint" })
hl.animation({ leaf = "windows", enabled = true, speed = 4.79, bezier = "easeOutQuint" })
hl.animation({ leaf = "windowsIn", enabled = true, speed = 4.1, bezier = "easeOutQuint", style = "popin 87%" })
hl.animation({ leaf = "windowsOut", enabled = true, speed = 1.49, bezier = "linear", style = "popin 87%" })
hl.animation({ leaf = "fadeIn", enabled = true, speed = 1.73, bezier = "almostLinear" })
hl.animation({ leaf = "fadeOut", enabled = true, speed = 1.46, bezier = "almostLinear" })
hl.animation({ leaf = "fade", enabled = true, speed = 3.03, bezier = "quick" })
hl.animation({ leaf = "layers", enabled = true, speed = 3.81, bezier = "easeOutQuint" })
hl.animation({ leaf = "layersIn", enabled = true, speed = 4, bezier = "easeOutQuint", style = "fade" })
hl.animation({ leaf = "layersOut", enabled = true, speed = 1.5, bezier = "linear", style = "fade" })
hl.animation({ leaf = "fadeLayersIn", enabled = true, speed = 1.79, bezier = "almostLinear" })
hl.animation({ leaf = "fadeLayersOut", enabled = true, speed = 1.39, bezier = "almostLinear" })
hl.animation({ leaf = "workspaces", enabled = true, speed = 1.94, bezier = "almostLinear", style = "fade" })
hl.animation({ leaf = "workspacesIn", enabled = true, speed = 1.21, bezier = "almostLinear", style = "fade" })
hl.animation({ leaf = "workspacesOut", enabled = true, speed = 1.94, bezier = "almostLinear", style = "fade" })

------------------
-- DISPOSITIVOS --
------------------
hl.device({ name = "epic-mouse-v1", sensitivity = -0.5 })

-- No se activan los ejemplos comentados de smart gaps, permisos o dwindle.
