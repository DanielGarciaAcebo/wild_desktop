-- Atajos originales, traducidos a la API Lua de Hyprland 0.56.2.
-- Los programas se reciben del archivo principal para compartir sus valores.
return function(programs)
    local mainMod = "SUPER"

    hl.bind(mainMod .. " + T", hl.dsp.exec_cmd(programs.terminal))
    hl.bind(mainMod .. " + Q", hl.dsp.window.close())
    hl.bind(mainMod .. " + M", hl.dsp.exit())
    hl.bind(mainMod .. " + E", hl.dsp.exec_cmd(programs.fileManager))
    hl.bind(mainMod .. " + F", hl.dsp.exec_cmd(programs.browser))
    hl.bind(mainMod .. " + A", hl.dsp.exec_cmd("spotify-launcher"))
    hl.bind(mainMod .. " + D", hl.dsp.exec_cmd([[bash -c "vesktop"]]))
    hl.bind(mainMod .. " + W", hl.dsp.exec_cmd(programs.workJetbrains))
    hl.bind(mainMod .. " + R", hl.dsp.exec_cmd(programs.menu))
    hl.bind(mainMod .. " + SHIFT + R", hl.dsp.exec_cmd(programs.themes))
    hl.bind(mainMod .. " + CTRL + R", hl.dsp.exec_cmd(programs.themes .. " --siguiente"))
    hl.bind(mainMod .. " + P", hl.dsp.window.pseudo())

    -- Captura, cambio de fondo y selección de colección.
    hl.bind(mainMod .. " + L", hl.dsp.exec_cmd([[bash -c "hyprshot -m region"]]))
    local wallpaper = [["$HOME/.config/hypr/hyprpaper/scripts/random_wall.sh"]]
    hl.bind(mainMod .. " + F1", hl.dsp.exec_cmd(wallpaper))
    hl.bind(mainMod .. " + SHIFT + F1", hl.dsp.exec_cmd(wallpaper .. " --menu"))

    -- Alternar ventana flotante y mover/redimensionar con el ratón.
    hl.bind(mainMod .. " + V", hl.dsp.window.float())
    hl.bind(mainMod .. " + mouse:272", hl.dsp.window.drag(), { mouse = true })
    hl.bind(mainMod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })

    -- Se conservan literalmente los dos comandos originales.
    -- AVISO PREEXISTENTE: confine_cursor no es un dispatcher de Hyprland 0.56.2.
    -- Estos atajos ya carecían de efecto con la configuración anterior.
    -- No se introduce una función distinta de confinamiento en esta migración.
    hl.bind(mainMod .. " + G", hl.dsp.exec_cmd("hyprctl dispatch confine_cursor enabled"))
    hl.bind(mainMod .. " + SHIFT + G", hl.dsp.exec_cmd("hyprctl dispatch confine_cursor disabled"))

    -- Cambiar el foco con las flechas.
    hl.bind(mainMod .. " + left", hl.dsp.focus({ direction = "l" }))
    hl.bind(mainMod .. " + right", hl.dsp.focus({ direction = "r" }))
    hl.bind(mainMod .. " + up", hl.dsp.focus({ direction = "u" }))
    hl.bind(mainMod .. " + down", hl.dsp.focus({ direction = "d" }))

    -- Espacios de trabajo: las teclas 1-9 y 0 corresponden a los espacios 1-10.
    hl.bind(mainMod .. " + 1", hl.dsp.focus({ workspace = "1" }))
    hl.bind(mainMod .. " + 2", hl.dsp.focus({ workspace = "2" }))
    hl.bind(mainMod .. " + 3", hl.dsp.focus({ workspace = "3" }))
    hl.bind(mainMod .. " + 4", hl.dsp.focus({ workspace = "4" }))
    hl.bind(mainMod .. " + 5", hl.dsp.focus({ workspace = "5" }))
    hl.bind(mainMod .. " + 6", hl.dsp.focus({ workspace = "6" }))
    hl.bind(mainMod .. " + 7", hl.dsp.focus({ workspace = "7" }))
    hl.bind(mainMod .. " + 8", hl.dsp.focus({ workspace = "8" }))
    hl.bind(mainMod .. " + 9", hl.dsp.focus({ workspace = "9" }))
    hl.bind(mainMod .. " + 0", hl.dsp.focus({ workspace = "10" }))

    -- Mover la ventana y seguirla al destino, igual que movetoworkspace.
    hl.bind(mainMod .. " + SHIFT + 1", hl.dsp.window.move({ workspace = "1", follow = true }))
    hl.bind(mainMod .. " + SHIFT + 2", hl.dsp.window.move({ workspace = "2", follow = true }))
    hl.bind(mainMod .. " + SHIFT + 3", hl.dsp.window.move({ workspace = "3", follow = true }))
    hl.bind(mainMod .. " + SHIFT + 4", hl.dsp.window.move({ workspace = "4", follow = true }))
    hl.bind(mainMod .. " + SHIFT + 5", hl.dsp.window.move({ workspace = "5", follow = true }))
    hl.bind(mainMod .. " + SHIFT + 6", hl.dsp.window.move({ workspace = "6", follow = true }))
    hl.bind(mainMod .. " + SHIFT + 7", hl.dsp.window.move({ workspace = "7", follow = true }))
    hl.bind(mainMod .. " + SHIFT + 8", hl.dsp.window.move({ workspace = "8", follow = true }))
    hl.bind(mainMod .. " + SHIFT + 9", hl.dsp.window.move({ workspace = "9", follow = true }))
    hl.bind(mainMod .. " + SHIFT + 0", hl.dsp.window.move({ workspace = "10", follow = true }))

    -- Espacio especial magic y navegación con la rueda del ratón.
    hl.bind(mainMod .. " + S", hl.dsp.workspace.toggle_special("magic"))
    hl.bind(mainMod .. " + SHIFT + S", hl.dsp.window.move({ workspace = "special:magic", follow = true }))
    hl.bind(mainMod .. " + mouse_down", hl.dsp.focus({ workspace = "e+1" }))
    hl.bind(mainMod .. " + mouse_up", hl.dsp.focus({ workspace = "e-1" }))

    -- bindel equivale a repeating + locked, también en los dos mute originales.
    hl.bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd("wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+"), { repeating = true, locked = true })
    hl.bind("XF86AudioLowerVolume", hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"), { repeating = true, locked = true })
    hl.bind("XF86AudioMute", hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"), { repeating = true, locked = true })
    hl.bind("XF86AudioMicMute", hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle"), { repeating = true, locked = true })
    hl.bind("XF86MonBrightnessUp", hl.dsp.exec_cmd("bri"), { repeating = true, locked = true })

    -- bindl: disponibles con bloqueo, sin repetición añadida.
    hl.bind("XF86AudioPlay", hl.dsp.exec_cmd("playerctl play-pause"), { locked = true })
    hl.bind("XF86AudioPrev", hl.dsp.exec_cmd("playerctl previous"), { locked = true })
end
