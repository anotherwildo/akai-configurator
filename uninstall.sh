#!/usr/bin/env bash
rm -rf "$HOME/.local/share/ouroboros-controllers" "$HOME/.local/bin/ouroboros-controllers" \
  "$HOME/.local/bin/akai-configurator" \
  "$HOME/.local/share/applications/ouroboros-controllers.desktop" \
  "$HOME/.local/share/icons/hicolor/scalable/apps/ouroboros-controllers.svg"
echo "Removed. Your saved session stays in ~/.config/ouroboros-controllers (delete it if you like)."
