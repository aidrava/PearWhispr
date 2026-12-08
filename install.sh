#!/bin/bash
# PearWhispr installer (user-level, no root needed).
# Fork of Vocalinux (https://github.com/VocaHQ/vocalinux), AGPL-3.0-only.
#   ./install.sh            install / upgrade
#   ./install.sh --no-autostart
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}/pearwhispr"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}/pearwhispr"
VENV="$DATA/venv"
BIN="$HOME/.local/bin"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor/scalable/apps"
OLD_DATA="$HOME/.local/share/vocalinux"
OLD_CONF="$HOME/.config/vocalinux"
AUTOSTART=1; [ "${1:-}" = "--no-autostart" ] && AUTOSTART=0
PY="$(command -v python3.14 || command -v python3)"

mkdir -p "$DATA" "$CONF" "$BIN" "$APPS" "$ICONS"

# 1. venv (system site-packages for PyGObject/GTK)
if [ ! -x "$VENV/bin/python" ]; then
    "$PY" -m venv --system-site-packages "$VENV"
fi
SP="$("$VENV/bin/python" -c 'import sysconfig;print(sysconfig.get_paths()["purelib"])')"

# 2. dependencies: reuse an existing Vocalinux venv's compiled packages
#    (pywhispercpp takes a long time to build on 2-core CPUs), else pip.
OLD_SP="$(ls -d "$OLD_DATA"/venv/lib/python*/site-packages 2>/dev/null | head -1 || true)"
if ! "$VENV/bin/python" -c 'import pywhispercpp' 2>/dev/null; then
    if [ -n "$OLD_SP" ] && [ "$(basename "$(dirname "$OLD_SP")")" = "$(basename "$(dirname "$SP")")" ]; then
        echo "Reusing packages from $OLD_SP"
        for item in "$OLD_SP"/*; do
            case "$(basename "$item")" in
                vocalinux|vocalinux-*|pip|pip-*|__pycache__|_distutils_hack|distutils-precedence.pth) continue ;;
            esac
            [ -e "$SP/$(basename "$item")" ] || cp -a "$item" "$SP/"
        done
    else
        "$VENV/bin/pip" install --upgrade pip
        "$VENV/bin/pip" install "pywhispercpp>=1.5.0,<2" "pynput>=1.7.6,<2" "evdev>=1.6.0,<2" \
            requests "PySocks>=1.7.1,<2" "numpy>=1.22.0,<3" pyaudio "psutil>=5.9.0,<8"
    fi
fi

# 3. PearWhispr itself
"$VENV/bin/pip" install --no-deps --no-build-isolation --force-reinstall "$SRC"

# 4. models: move from Vocalinux (never delete), leave a symlink behind
if [ -d "$OLD_DATA/models" ] && [ ! -L "$OLD_DATA/models" ] && [ ! -e "$DATA/models" ]; then
    mv "$OLD_DATA/models" "$DATA/models"
    ln -s "$DATA/models" "$OLD_DATA/models"
    find "$DATA/models" -name '.vocalinux_*' | while read -r f; do
        cp -n "$f" "$(dirname "$f")/.pearwhispr_${f##*/.vocalinux_}"; done
fi
mkdir -p "$DATA/models"

# 5. config: migrate once
if [ ! -f "$CONF/config.json" ] && [ -f "$OLD_CONF/config.json" ]; then
    sed 's#/\.config/vocalinux/#/.config/pearwhispr/#g' "$OLD_CONF/config.json" > "$CONF/config.json"
    [ -f "$OLD_CONF/dictionary.txt" ] && cp -n "$OLD_CONF/dictionary.txt" "$CONF/"
fi

# 6. launchers, icons, desktop entry, autostart
for cmd in pearwhispr pearwhispr-gui; do
cat > "$BIN/$cmd" <<WRAP
#!/bin/bash
# PearWhispr launcher (applies the 'input' group for Wayland hotkeys when needed)
export PYTHONNOUSERSITE=1
export LD_LIBRARY_PATH="$SP\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
EXEC_CMD="$VENV/bin/$cmd \$*"
if grep -q "^input:.*\\b\$(whoami)\\b" /etc/group 2>/dev/null && ! groups | grep -q "\\binput\\b" && command -v sg &>/dev/null; then
    exec sg input -c "\$EXEC_CMD"
else
    exec \$EXEC_CMD
fi
WRAP
chmod +x "$BIN/$cmd"
done
cp "$SRC"/src/pearwhispr/resources/icons/scalable/pearwhispr*.svg "$ICONS/"
cp "$SRC/packaging/xyz.pearos.PearWhispr.svg" "$ICONS/"
sed "s#^Exec=.*#Exec=$BIN/pearwhispr#" "$SRC/packaging/xyz.pearos.PearWhispr.desktop" > "$APPS/xyz.pearos.PearWhispr.desktop"
if [ "$AUTOSTART" = 1 ]; then
    mkdir -p "$HOME/.config/autostart"
    sed "s#^Exec=.*#Exec=$BIN/pearwhispr --start-minimized#" "$SRC/packaging/xyz.pearos.PearWhispr.desktop" \
        > "$HOME/.config/autostart/xyz.pearos.PearWhispr.desktop"
    echo "X-GNOME-Autostart-enabled=true" >> "$HOME/.config/autostart/xyz.pearos.PearWhispr.desktop"
fi
gtk-update-icon-cache -q -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
update-desktop-database -q "$APPS" 2>/dev/null || true
echo "PearWhispr installed. Run: pearwhispr"
