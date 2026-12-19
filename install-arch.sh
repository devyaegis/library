#!/usr/bin/env bash
# Install Library on Arch / CachyOS: the app in the menu, and `library` on the command line.
#   ./install-arch.sh            install (or update after a git pull)
#   ./install-arch.sh --remove   uninstall (your index and covers in ~/.local/share and ~/.cache are kept)
set -euo pipefail
cd "$(dirname "$0")"
DESKTOP="$HOME/.local/share/applications/library.desktop"
BIN="$HOME/.local/bin/library"
ICON="$HOME/.local/share/icons/hicolor/256x256/apps/library.png"

refresh() {   # so the app menu (KDE, GNOME) sees the change straight away
  update-desktop-database "$(dirname "$DESKTOP")" 2>/dev/null || true
  gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
  command -v kbuildsycoca6 >/dev/null && kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
}

if [ "${1:-}" = "--remove" ]; then
  rm -f "$DESKTOP" "$BIN" "$ICON"
  refresh
  echo "Removed. To forget the index too: rm -rf ~/.local/share/library ~/.cache/library ~/.config/library"
  exit 0
fi

need=()
python3 -c "import PySide6" 2>/dev/null || need+=(pyside6)
python3 -c "import pymupdf" 2>/dev/null || need+=(python-pymupdf)
if [ ${#need[@]} -gt 0 ]; then
  echo "Installing ${need[*]}…"
  sudo pacman -S --needed --noconfirm "${need[@]}"
fi

mkdir -p "$(dirname "$BIN")" "$(dirname "$DESKTOP")" "$(dirname "$ICON")"
cp library/icon.png "$ICON"
cat > "$BIN" <<SH
#!/usr/bin/env bash
cd "$PWD" && exec python3 -m library "\$@"
SH
chmod +x "$BIN"
cat > "$DESKTOP" <<DESK
[Desktop Entry]
Type=Application
Name=Library
GenericName=Document library
Comment=Every document you have, on one set of shelves
Exec=$BIN
Icon=library
Terminal=false
StartupNotify=true
StartupWMClass=library
Categories=Office;Viewer;Qt;
Keywords=documents;pdf;books;notes;search;
DESK
refresh
echo "Installed. Open Library from the app menu, or run: library"
