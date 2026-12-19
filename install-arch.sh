#!/usr/bin/env bash
# Install Library on Arch / CachyOS: the app in the menu, and `library` on the command line.
#   ./install-arch.sh            install (or update after a git pull)
#   ./install-arch.sh --remove   uninstall (your index and covers in ~/.local/share and ~/.cache are kept)
set -euo pipefail
cd "$(dirname "$0")"
DESKTOP="$HOME/.local/share/applications/library.desktop"
BIN="$HOME/.local/bin/library"

if [ "${1:-}" = "--remove" ]; then
  rm -f "$DESKTOP" "$BIN"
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

mkdir -p "$(dirname "$BIN")" "$(dirname "$DESKTOP")"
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
Icon=$PWD/library/icon.png
Categories=Office;Viewer;
Keywords=documents;pdf;books;notes;search;
DESK
echo "Installed. Open Library from the app menu, or run: library"
