#!/usr/bin/env bash
# Add HazelWolf Studio to the Linux app menu and dock with its icon (per user, under ~/.local/share).
# Run after a release build:  cargo build --release --manifest-path creative/custom/studio/src-tauri/Cargo.toml
# Remove with:  creative/custom/studio/install-desktop-entry.sh --uninstall
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
entry="$data/applications/hazelwolf-studio.desktop"
icon="$data/icons/hicolor/512x512/apps/hazelwolf-studio.png"

if [[ "${1:-}" == "--uninstall" ]]; then
  rm -f "$entry" "$icon"
  echo "removed $entry and $icon"
  exit 0
fi

bin="$here/src-tauri/target/release/hazelwolf-studio"
[[ -x "$bin" ]] || { echo "no release build at $bin; run cargo build --release first" >&2; exit 1; }

install -Dm644 "$here/src-tauri/icons/icon.png" "$icon"
mkdir -p "$(dirname "$entry")"
cat > "$entry" <<DESKTOP
[Desktop Entry]
Type=Application
Name=HazelWolf Studio
Comment=Generate images with the local ComfyUI and sort them into projects
Exec="$bin"
Icon=hazelwolf-studio
Terminal=false
Categories=Graphics;
StartupWMClass=hazelwolf-studio
DESKTOP
command -v update-desktop-database >/dev/null && update-desktop-database "$data/applications" || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t "$data/icons/hicolor" || true
echo "installed $entry (runs $bin)"
