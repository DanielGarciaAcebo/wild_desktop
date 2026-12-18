#!/usr/bin/env bash
# Punto de entrada común para SUPER + F1, el inicio y la vuelta de suspensión.
exec python3 -B "$(dirname -- "${BASH_SOURCE[0]}")/wild_wall.py" "$@"
