-- Reglas de capas originales, en el mismo orden, para Hyprland 0.56.2.

-- Desenfoque detrás de la capa de Wofi.
hl.layer_rule({
    name = "wild-wofi-blur",
    match = { namespace = "wofi" },
    blur = true,
})

-- Desenfoque de Waybar: ignora píxeles con opacidad de 0.2 o menor.
hl.layer_rule({
    name = "wild-waybar-blur",
    match = { namespace = "waybar" },
    blur = true,
    ignore_alpha = 0.2,
})

hl.layer_rule({
    name = "wild-waybar-blur-popups",
    match = { namespace = "waybar" },
    blur_popups = true,
})
