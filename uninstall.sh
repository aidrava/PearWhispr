#!/bin/bash
# Remove PearWhispr launchers and venv. Models and config are kept unless --purge.
set -u
DATA="${XDG_DATA_HOME:-$HOME/.local/share}/pearwhispr"
pid=$(pgrep -u "$USER" -x pearwhispr || true)
[ -z "$pid" ] && pid=$(pgrep -u "$USER" -f '^[^ ]*python[^ ]* [^ ]*/bin/pearwhispr' || true)
[ -n "$pid" ] && kill $pid
rm -f "$HOME/.local/bin/pearwhispr" "$HOME/.local/bin/pearwhispr-gui" \
      "$HOME/.local/share/applications/xyz.pearos.PearWhispr.desktop" \
      "$HOME/.config/autostart/xyz.pearos.PearWhispr.desktop" \
      "$HOME"/.local/share/icons/hicolor/scalable/apps/pearwhispr*.svg \
      "$HOME/.local/share/icons/hicolor/scalable/apps/xyz.pearos.PearWhispr.svg"
rm -rf "$DATA/venv"
if [ "${1:-}" = "--purge" ]; then rm -rf "$DATA" "$HOME/.config/pearwhispr"; fi
echo "PearWhispr removed${1:+ ($1)}. Models kept in $DATA/models unless --purge."
