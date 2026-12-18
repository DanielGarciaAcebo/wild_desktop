#!/usr/bin/env python3
import json
import subprocess

PLAYER = "spotify"

def run(*cmd):
    return subprocess.check_output(cmd, text=True).strip()

def available():
    try:
        run("playerctl", "-p", PLAYER, "status")
        return True
    except Exception:
        return False

if not available():
    print(json.dumps({"text": "", "tooltip": "Spotify (cerrado)", "class": "off"}))
    raise SystemExit

status = run("playerctl", "-p", PLAYER, "status")
artist = ""
title = ""
try:
    artist = run("playerctl", "-p", PLAYER, "metadata", "artist")
    title  = run("playerctl", "-p", PLAYER, "metadata", "title")
except Exception:
    pass

cls = "playing" if status == "Playing" else "paused" if status == "Paused" else "stopped"
tooltip = f"{status}: {artist} - {title}".strip(" -")

print(json.dumps({"text": "", "tooltip": tooltip, "class": cls}))
