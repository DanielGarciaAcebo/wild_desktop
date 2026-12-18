#!/usr/bin/env bash

WALL_DIR="/home/wildfly/HDD/walls"
CACHE="$HOME/.cache/hyprpaper-current"
HYPRPAPER_CONF="$HOME/.config/hypr/hyprpaper/hyprpaper.conf"

mkdir -p "$HOME/.cache"

mapfile -t WALLS < <(find "$WALL_DIR" -type f \( \
  -iname "*.jpg" -o \
  -iname "*.jpeg" -o \
  -iname "*.png" -o \
  -iname "*.webp" -o \
  -iname "*.jxl" \
\))

if [ "${#WALLS[@]}" -eq 0 ]; then
  echo "No hay wallpapers en $WALL_DIR"
  exit 1
fi

CURRENT="$(cat "$CACHE" 2>/dev/null)"
WALL="${WALLS[$RANDOM % ${#WALLS[@]}]}"

if [ "${#WALLS[@]}" -gt 1 ]; then
  for _ in {1..10}; do
    [ "$WALL" != "$CURRENT" ] && break
    WALL="${WALLS[$RANDOM % ${#WALLS[@]}]}"
  done
fi

echo "$WALL" > "$CACHE"

if ! pgrep -x hyprpaper >/dev/null; then
  hyprpaper -c "$HYPRPAPER_CONF" >/tmp/hyprpaper.log 2>&1 &
  sleep 1
fi

hyprctl hyprpaper preload "$WALL" >/dev/null 2>&1 || true
hyprctl hyprpaper wallpaper "HDMI-A-1,$WALL"
hyprctl hyprpaper wallpaper "HDMI-A-2,$WALL"
hyprctl hyprpaper unload unused >/dev/null 2>&1 || true