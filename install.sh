#!/usr/bin/env bash
# Installs Akai Configurator for the current user (no sudo needed except for alsa-utils).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/.local/share/akai-configurator"
BIN="$HOME/.local/bin"

command -v python3 >/dev/null || { echo "Please install python3 first."; exit 1; }
if ! command -v amidi >/dev/null; then
  echo "NOTE: 'amidi' (package alsa-utils) is needed to talk to the controllers."
  echo "      Debian/Ubuntu/Mint: sudo apt install alsa-utils"
  echo "      Fedora:             sudo dnf install alsa-utils"
  echo "      Arch/Manjaro:       sudo pacman -S alsa-utils"
fi
if ! python3 -c "import venv, ensurepip" 2>/dev/null; then
  echo "Python's venv module is missing. On Debian/Ubuntu: sudo apt install python3-venv"; exit 1
fi

echo "Creating private Python environment in $APP ..."
python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install --quiet --upgrade pip
"$APP/venv/bin/pip" install --quiet "$HERE"

mkdir -p "$BIN" "$HOME/.local/share/applications" "$HOME/.local/share/icons/hicolor/scalable/apps"
ln -sf "$APP/venv/bin/akai-configurator" "$BIN/akai-configurator"
cp "$HERE/data/akai-configurator.svg" "$HOME/.local/share/icons/hicolor/scalable/apps/"
sed "s|@EXEC@|$BIN/akai-configurator|" "$HERE/data/akai-configurator.desktop" \
  > "$HOME/.local/share/applications/akai-configurator.desktop"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo
echo "Done. Start it from your applications menu (Akai Configurator) or run: akai-configurator"
