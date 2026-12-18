-- hyprland.start se emite al iniciar la sesión, no al recargar la configuración.
hl.on("hyprland.start", function()
    -- Antes de iniciar la barra y las notificaciones, prepara su paleta compartida.
    hl.exec_cmd([[
        python3 -B "$HOME/.config/wild-themes/main.py" --ensure
        mako &
        sleep 1
        exec waybar
    ]])
    hl.exec_cmd("/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1")
    hl.exec_cmd("gnome-keyring-daemon --start --components=secrets")

    -- Fondo de pantalla y escucha de los eventos originales.
    hl.exec_cmd("hyprpaper -c ~/.config/hypr/hyprpaper/hyprpaper.conf")
    hl.exec_cmd("sleep 1 && ~/.config/hypr/hyprpaper/scripts/random_wall.sh")
    hl.exec_cmd("~/.config/hypr/hyprpaper/scripts/wallpaper_events.sh")

    -- Portales utilizados para compartir pantalla.
    hl.exec_cmd("dbus-update-activation-environment --systemd --all")
    hl.exec_cmd("sleep 1 && killall -e xdg-desktop-portal-hyprland")
    hl.exec_cmd("killall xdg-desktop-portal")
    hl.exec_cmd("/usr/lib/xdg-desktop-portal-hyprland &")
    hl.exec_cmd("sleep 2 && /usr/lib/xdg-desktop-portal &")

    -- Estas llamadas adicionales también estaban presentes en el original.
    hl.exec_cmd("dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP")
    hl.exec_cmd("/usr/bin/gnome-keyring-daemon --start --components=secrets")
end)
