#!/usr/bin/env bash

RANDOM_WALL="$HOME/.config/hypr/hyprpaper/scripts/random_wall.sh"

dbus-monitor --system "type='signal',sender='org.freedesktop.login1',interface='org.freedesktop.login1.Manager'" |
while read -r line; do
  case "$line" in
    *PrepareForSleep*)
      read -r state

      # boolean false = acaba de volver de suspensión
      if echo "$state" | grep -q "boolean false"; then
        sleep 1
        "$RANDOM_WALL"
      fi
      ;;
  esac
done