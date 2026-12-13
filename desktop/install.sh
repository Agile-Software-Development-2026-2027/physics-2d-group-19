#!/usr/bin/env bash
# Exit immediately on errors, unset variables, or failed pipes
set -euo pipefail

# Locate repository template and standard Linux desktop entry destinations
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEMPLATE="$REPO_DIR/desktop/moving-chlamydomonas.desktop.in"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
APP_ENTRY="$APP_DIR/moving-chlamydomonas.desktop"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
DESKTOP_ENTRY="$DESKTOP_DIR/moving-chlamydomonas.desktop"

# Handle "--uninstall": remove installed desktop entries
if [[ "${1:-}" == "--uninstall" ]]; then
  rm -f "$APP_ENTRY" "$DESKTOP_ENTRY"
  echo "Removed Moving Chlamydomonas desktop entries."
  exit 0
fi

# Ensure launch.sh is executable and generate the .desktop file with absolute paths
chmod +x "$REPO_DIR/desktop/launch.sh"
mkdir -p "$APP_DIR"
sed "s|@REPO_DIR@|$REPO_DIR|g" "$TEMPLATE" > "$APP_ENTRY"
chmod +x "$APP_ENTRY"

# Also place a one-click shortcut on ~/Desktop when that folder exists
if [[ -d "$DESKTOP_DIR" ]]; then
  cp "$APP_ENTRY" "$DESKTOP_ENTRY"
  chmod +x "$DESKTOP_ENTRY"
fi

# Refresh the desktop application menu cache if available
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APP_DIR" 2>/dev/null || true
fi

echo "Installed Moving Chlamydomonas launcher:"
echo "  - $APP_ENTRY"
[[ -f "$DESKTOP_ENTRY" ]] && echo "  - $DESKTOP_ENTRY"
