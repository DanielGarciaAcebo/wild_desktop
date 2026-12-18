-- Reglas de capas originales, en el mismo orden, para Hyprland 0.56.2.

-- La propia cortina dibuja el movimiento, sin fundido extra de Hyprland.
hl.layer_rule({
    name = "wild-wall-transition",
    match = { namespace = "^wild-wall-transition$" },
    no_anim = true,
    blur = false,
})

-- Wofi y Waybar usan marcos opacos sin desenfoque.
hl.layer_rule({
    name = "wild-wofi-blur",
    match = { namespace = "wofi" },
    blur = false,
})

hl.layer_rule({
    name = "wild-waybar-blur",
    match = { namespace = "waybar" },
    blur = false,
})

hl.layer_rule({
    name = "wild-waybar-blur-popups",
    match = { namespace = "waybar" },
    blur_popups = false,
})
