#!/usr/bin/env bash
rm -rf "$HOME/.local/share/akai-configurator" "$HOME/.local/bin/akai-configurator" \
  "$HOME/.local/share/applications/akai-configurator.desktop" \
  "$HOME/.local/share/icons/hicolor/scalable/apps/akai-configurator.svg"
echo "Removed. Your saved session stays in ~/.config/akai-configurator (delete it if you like)."
