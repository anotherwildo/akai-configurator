#!/usr/bin/env bash
# Installs Ouroboros Controllers for the current user (no sudo needed except for alsa-utils).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/.local/share/ouroboros-controllers"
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

# Before 2.0 this app was "Akai Configurator": remove that install if it's here.
OLD="$HOME/.local/share/akai-configurator"
if [ -d "$OLD" ]; then
  rm -rf "$OLD" "$HOME/.local/share/applications/akai-configurator.desktop" \
    "$HOME/.local/share/icons/hicolor/scalable/apps/akai-configurator.svg"
  rm -f "$BIN/akai-configurator"
fi

echo "Creating private Python environment in $APP ..."
python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install --quiet --upgrade pip
"$APP/venv/bin/pip" install --quiet "$HERE"

mkdir -p "$BIN" "$HOME/.local/share/applications" "$HOME/.local/share/icons/hicolor/scalable/apps"
ln -sf "$APP/venv/bin/ouroboros-controllers" "$BIN/ouroboros-controllers"
ln -sf "$APP/venv/bin/ouroboros-controllers" "$BIN/akai-configurator"
cp "$HERE/data/ouroboros-controllers.svg" "$HOME/.local/share/icons/hicolor/scalable/apps/"
sed "s|@EXEC@|$BIN/ouroboros-controllers|" "$HERE/data/ouroboros-controllers.desktop" \
  > "$HOME/.local/share/applications/ouroboros-controllers.desktop"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo
echo "Done. Start it from your applications menu (Ouroboros Controllers) or run: ouroboros-controllers"
