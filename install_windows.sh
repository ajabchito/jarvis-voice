#!/bin/bash
# Creates desktop icons (and optionally autostart) to run Jarvis without a terminal.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
PS=/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe

win_folder() {
    wslpath "$(cd /mnt/c && "$PS" -NoProfile -c "[Environment]::GetFolderPath('$1')" | tr -d '\r')"
}

write_start() {
    cat > "$1" <<VBS
CreateObject("WScript.Shell").Run "wsl.exe -d $WSL_DISTRO_NAME bash -lc ""JARVIS_LANG=${JARVIS_LANG:-en} JARVIS_DEBUG=0 PYTHONUNBUFFERED=1 flock -n /tmp/jarvis.lock '$DIR/run_listener.sh' > ~/jarvis.log 2>&1""", 0, False
VBS
}

DESKTOP="$(win_folder Desktop)"
write_start "$DESKTOP/Start Jarvis.vbs"
echo "CreateObject(\"WScript.Shell\").Run \"wsl.exe -d $WSL_DISTRO_NAME pkill -f listen.py\", 0, False" > "$DESKTOP/Stop Jarvis.vbs"

if [ "$1" = "--autostart" ]; then
    write_start "$(win_folder Startup)/jarvis.vbs"
fi
echo "Done."
