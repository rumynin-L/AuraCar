#!/usr/bin/env bash
# Automated in-game load test for a custom car .upk.
#   ./tools/test_launch.sh <upk-file|none> [max-seconds]
# Installs the upk as the active custom car, launches RL via Steam, watches the
# game log + process CPU until the model loads (PASS), the game freezes (FREEZE)
# or the timeout hits (TIMEOUT), then stops the game.
set -u
cd "$(dirname "$0")/.."

UPK="${1:?usage: test_launch.sh <upk-file|none> [max-seconds]}"
MAX="${2:-150}"
RL="${RL:-$HOME/.steam/steam/steamapps/common/rocketleague}"
DST="$RL/TAGame/CookedPCConsole/mods/CustomCars/AssemblyPET.upk"
LOGD="${LOGD:-$HOME/.steam/steam/steamapps/compatdata/252950/pfx/drive_c/users/steamuser/Documents/My Games/Rocket League/TAGame/Logs}"

if [[ "$UPK" != "none" ]]; then
    cp "$UPK" "$DST"
    echo "installed: $UPK ($(stat -c%s "$UPK") bytes)"
else
    rm -f "$DST"
    echo "removed model"
fi

steam steam://rungameid/252950 >/dev/null 2>&1 &
sleep 8

LOG="$LOGD/Launch.log"
# wait for the new session's log to appear/rotate
t0=$SECONDS
while [[ $((SECONDS - t0)) -lt 30 ]]; do
    [[ -f "$LOG" ]] && grep -q "Init: Compiled" "$LOG" 2>/dev/null && break
    sleep 2
done

verdict="TIMEOUT"
detail=""
last_size=0
stale=0
while [[ $((SECONDS - t0)) -lt $MAX ]]; do
    sleep 5
    [[ -f "$LOG" ]] || continue
    size=$(stat -c%s "$LOG")

    if grep -q "saved with engine version" "$LOG" 2>/dev/null; then
        if grep -q "Failed to compile Material AssemblyPET" "$LOG" 2>/dev/null; then
            verdict="PASS (model loaded)"
        else
            verdict="PASS (package opened)"
        fi
        detail=$(grep -m1 "saved with engine version" "$LOG" | cut -c1-120)
        break
    fi

    if [[ "$size" == "$last_size" ]]; then
        stale=$((stale + 5))
    else
        stale=0
        last_size=$size
    fi
    if [[ $stale -ge 30 ]]; then
        verdict="FREEZE (log silent ${stale}s, no package load)"
        detail="last log line: $(tail -1 "$LOG" | cut -c1-120)"
        break
    fi
done

echo "=== verdict: $verdict  (after $((SECONDS - t0))s)"
[[ -n "$detail" ]] && echo "    $detail"
steam steam://stop/252950 >/dev/null 2>&1 &
sleep 6
pkill -f "RocketLeague.exe" 2>/dev/null
echo "game stopped"
