#!/usr/bin/env bash
# Linux + Steam Proton (or SteamTinkerLaunch) installer for the third-party
# "CustomCar" BakkesMod plugin by smallest-cock:
#   https://github.com/smallest-cock/CustomCar
# (the Windows install.bat ships inside their release zip).
# Copies CustomCar.dll into the BakkesMod plugins folder of the Rocket League
# Proton prefix and registers it in plugins.cfg. If CustomCar.dll is not
# present in this directory, it is downloaded from the pinned upstream release.
set -euo pipefail

cd "$(dirname "$0")"

# --- Configuration -----------------------------------------------------------
# Rocket League Steam AppID (used to locate the Proton prefix).
APPID="${APPID:-252950}"

# Override this if your BakkesMod folder lives somewhere else, e.g.:
#   BM=/path/to/bakkesmod/bakkesmod ./install-linux.sh
BM="${BM:-$HOME/.steam/steam/steamapps/compatdata/$APPID/pfx/drive_c/users/steamuser/AppData/Roaming/bakkesmod/bakkesmod}"

# Upstream plugin release to use when CustomCar.dll is not present locally.
# Override with e.g.: CC_VERSION=v1.0.11 ./install-linux.sh
CC_VERSION="${CC_VERSION:-v1.0.10}"
CC_URL="${CC_URL:-https://github.com/smallest-cock/CustomCar/releases/download/${CC_VERSION}/CustomCar.zip}"

DLL_SRC="$(pwd)/CustomCar.dll"
PLUGINS_DIR="$BM/plugins"
CFG="$BM/cfg/plugins.cfg"
# Plugin name = DLL filename in lowercase, without extension (same as upstream's install.bat).
PLUGIN_NAME="customcar"
# plugins.cfg uses CRLF line endings.
NEW_LINE="plugin load ${PLUGIN_NAME}"$'\r'
# -----------------------------------------------------------------------------

echo "BakkesMod folder: $BM"

if [[ ! -d "$PLUGINS_DIR" ]]; then
    echo "Error: plugins folder does not exist: $PLUGINS_DIR" >&2
    echo "(Is BakkesMod installed in the Rocket League Proton prefix?)" >&2
    exit 1
fi

if [[ ! -f "$DLL_SRC" ]]; then
    echo "CustomCar.dll not found locally; downloading CustomCar ${CC_VERSION} from upstream..."
    echo "  $CC_URL"
    TMP="$(mktemp -d)"
    trap 'rm -rf "$TMP"' EXIT
    curl -fsSL -o "$TMP/CustomCar.zip" "$CC_URL" || {
        echo "Error: download failed. Get CustomCar.zip manually from" >&2
        echo "  https://github.com/smallest-cock/CustomCar/releases" >&2
        echo "and extract CustomCar.dll into $(pwd)/" >&2
        exit 1
    }
    unzip -o -q "$TMP/CustomCar.zip" CustomCar.dll -d "$TMP"
    DLL_SRC="$TMP/CustomCar.dll"
fi

echo "Copying CustomCar.dll to plugins folder..."
cp "$DLL_SRC" "$PLUGINS_DIR/"
echo "Copied to $PLUGINS_DIR/CustomCar.dll"

echo "Registering '$NEW_LINE' in plugins.cfg..."
if grep -qi "plugin load ${PLUGIN_NAME}" "$CFG" 2>/dev/null; then
    echo "Line already present in plugins.cfg"
else
    printf '%s\n' "$NEW_LINE" >> "$CFG"
    echo "Line added to plugins.cfg"
fi

echo
echo "Setup successfully completed."
echo "Restart Rocket League (or run 'plugin load ${PLUGIN_NAME}' in the BakkesMod"
echo "console, F6) and open the BakkesMod menu (F2) to check the plugin loaded."
