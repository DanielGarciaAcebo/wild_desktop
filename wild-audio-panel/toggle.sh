#!/usr/bin/env bash

APP="$HOME/.config/wild-audio-panel/main.py"


if pgrep -f "python3 $APP" >/dev/null; then
    pkill -f "python3 $APP"
else
    nohup python3 "$APP" >/tmp/wild-audio-panel- .log 2>&1 &
fi