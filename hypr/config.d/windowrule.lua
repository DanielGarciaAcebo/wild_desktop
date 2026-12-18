-- Reglas originales, en el mismo orden, para Hyprland 0.56.2.
-- Cada match conserva la expresión regular del archivo .conf.

hl.window_rule({
    name = "wild-videobridge-opacity",
    match = { class = "^(xwaylandvideobridge)$" },
    opacity = "0.0 override",
})

hl.window_rule({
    name = "wild-videobridge-no-anim",
    match = { class = "^(xwaylandvideobridge)$" },
    no_anim = true,
})

hl.window_rule({
    name = "wild-videobridge-no-initial-focus",
    match = { class = "^(xwaylandvideobridge)$" },
    no_initial_focus = true,
})

hl.window_rule({
    name = "wild-videobridge-max-size",
    match = { class = "^(xwaylandvideobridge)$" },
    max_size = { 1, 1 },
})

-- Se mantienen las tres reglas no_blur que ya tenía el original.
hl.window_rule({
    name = "wild-videobridge-no-blur-1",
    match = { class = "^(xwaylandvideobridge)$" },
    no_blur = true,
})

hl.window_rule({
    name = "wild-videobridge-no-blur-2",
    match = { class = "^(xwaylandvideobridge)$" },
    no_blur = true,
})

hl.window_rule({
    name = "wild-videobridge-no-blur-3",
    match = { class = "^(xwaylandvideobridge)$" },
    no_blur = true,
})

-- Conserva la regla para ventanas vacías flotantes de XWayland.
hl.window_rule({
    name = "wild-xwayland-drag-focus",
    match = {
        class = "^$",
        title = "^$",
        xwayland = true,
        float = true,
        fullscreen = false,
        pin = false,
    },
    no_focus = true,
})

-- Reglas de ventana para Wofi: flotante, centrada y fijada.
hl.window_rule({
    name = "wild-wofi-float",
    match = { class = "^(wofi)$" },
    float = true,
})

hl.window_rule({
    name = "wild-wofi-center",
    match = { class = "^(wofi)$" },
    center = true,
})

hl.window_rule({
    name = "wild-wofi-pin",
    match = { class = "^(wofi)$" },
    pin = true,
})

hl.window_rule({
    name = "wild-audio-panel",
    match = {
        title = "^Wild Audio Panel$",
    },
    float = true,
    size = { 1100, 1000 },
})

hl.window_rule({
    name = "wild-bluetooth-panel",
    match = {
        title = "^Wild Bluetooth Panel$",
    },
    float = true,
    center = true,
    size = { 1100, 1000 },
})

hl.window_rule({
    name = "wild-files-manager",
    match = {
        title = "^Wild Files$",
    },
    float = true,
    center = true,
    size = { 1100, 1000 },
})