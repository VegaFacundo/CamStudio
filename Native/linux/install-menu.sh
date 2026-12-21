#!/bin/sh
set -eu
cd "$(dirname "$0")"
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$apps"
cat > "$apps/local.camstudio.Receiver.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Cam Studio
Comment=Cámara del celular por Wi-Fi
Exec=/usr/bin/python3 -B "$PWD/gui.py"
Icon=$PWD/camstudio.png
Terminal=false
Categories=AudioVideo;Video;
EOF
