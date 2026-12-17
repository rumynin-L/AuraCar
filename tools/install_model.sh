#!/usr/bin/env bash
# Installs the custom car model (JSON + UPK) for the CustomCar BakkesMod plugin.
#   ./tools/install_model.sh            install whatever is ready in build/
#   BM=... RL=... ./tools/install_model.sh   override locations
set -euo pipefail

cd "$(dirname "$0")/.."

# --- Configuration -----------------------------------------------------------
APPID="${APPID:-252950}"
STEAM_COMMON="${STEAM_COMMON:-$HOME/.steam/steam/steamapps/common}"
BM="${BM:-$HOME/.steam/steam/steamapps/compatdata/$APPID/pfx/drive_c/users/steamuser/AppData/Roaming/bakkesmod/bakkesmod}"
RL="${RL:-$STEAM_COMMON/rocketleague}"
BUILD=build
NAME=AssemblyPET
# -----------------------------------------------------------------------------

JSON_SRC="$BUILD/$NAME.json"
UPK_SRC="$BUILD/$NAME.upk"
JSON_DST="$BM/data/CustomCar/CustomCars"
UPK_DST="$RL/TAGame/CookedPCConsole/mods/CustomCars"

echo "CustomCar data folder: $JSON_DST"
echo "RL CookedPCConsole:    $UPK_DST"

[[ -f "$JSON_SRC" ]] || { echo "Error: $JSON_SRC not found" >&2; exit 1; }
mkdir -p "$JSON_DST" "$UPK_DST"

cp "$JSON_SRC" "$JSON_DST/"
echo "Installed $NAME.json"

if [[ -f "$UPK_SRC" ]]; then
    cp "$UPK_SRC" "$UPK_DST/"
    echo "Installed $NAME.upk"
else
    echo
    echo "PENDING: $UPK_SRC does not exist yet."
    echo "Create it first with UDK (see tools/UDK_GUIDE.md), drop it in build/,"
    echo "then re-run this script."
fi

echo
echo "Done. In-game: F2 -> CustomCar -> select \"$NAME\" for the body -> Refresh."
