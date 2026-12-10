#!/bin/sh
set -eu

CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
export BA2_GUI_CONFIG_FILE="$CONFIG_HOME/Starfield BA2 Manager/ba2_gui.cfg"
exec python3 /app/bin/ba2_gui.py "$@"
