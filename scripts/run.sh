#!/usr/bin/env bash
# Start Inky on the demo Mac, then print the phone URL.
#
#   scripts/run.sh              # normal timings
#   scripts/run.sh --demo       # demo timings (3-minute Pomodoro)
#   scripts/run.sh --no-app     # skip Inky.app: Python server + osascript watcher in this terminal
#   scripts/run.sh --port 8143 --no-browser
#
# 1. Starts AMD Lemonade if it isn't answering.
# 2. If mac/build/Inky.app exists, opens it. Inky.app starts the server itself and watches
#    windows natively (one Accessibility grant).
# 3. Otherwise runs the fallback here: uvicorn on 0.0.0.0 plus watcher/laptop.py. Ctrl+C
#    stops both. This terminal needs Accessibility permission for window titles.
set -euo pipefail

# shellcheck source=scripts/common.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"
cd "$ROOT"

PORT=8000
DEMO=0
USE_APP=1
BROWSER=1
while [ $# -gt 0 ]; do
    case "$1" in
        --demo) DEMO=1 ;;
        --no-app) USE_APP=0 ;;
        --no-browser) BROWSER=0 ;;
        --port) shift; PORT="${1:?--port needs a number}" ;;
        -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
        *) die "unknown option: $1 (try --help)" ;;
    esac
    shift
done
case "$PORT" in ''|*[!0-9]*) die "--port must be a number" ;; esac

[ "$(uname -s)" = "Darwin" ] || die "This script is for macOS. On Windows use scripts/run.ps1 (legacy)."
[ -x "$PY" ] || die "No .venv. Run scripts/setup.sh first."

BASE="http://127.0.0.1:$PORT"
ping_ok() { curl -sf -m 1 "$BASE/ping" >/dev/null 2>&1; }

wait_for_ping() {
    local i
    for i in $(seq 1 "$1"); do
        if ping_ok; then return 0; fi
        sleep 0.5
    done
    return 1
}

print_phone_urls() {
    printf '\n%sPhone URLs (put the right one in the Shortcuts):%s\n' "$C_STEP" "$C_OFF"
    local found=0 ifc ip
    while read -r ifc ip; do
        [ -n "$ip" ] || continue
        found=1
        printf '   %-10s http://%s:%s/ping%s\n' "$ifc" "$ip" "$PORT" "$(ip_note "$ip")"
    done < <(lan_ips)
    if [ "$found" = 0 ]; then
        warn "No LAN address. Join the iPhone's Personal Hotspot, or turn on Internet Sharing."
    fi
    local fw=/usr/libexec/ApplicationFirewall/socketfilterfw
    if [ -x "$fw" ] && "$fw" --getglobalstate 2>/dev/null | grep -qi "enabled"; then
        echo "   macOS firewall is on: allow incoming connections for Inky.app / Python when macOS asks,"
        echo "   or in System Settings > Network > Firewall > Options."
    fi
    echo
    echo "   Rehearse without a phone: $PY watcher/replay.py phone TikTok --server $BASE"
}

set_demo() {
    if [ "$DEMO" = 1 ]; then
        if curl -sf -m 3 -X POST "$BASE/demo?on=1" >/dev/null; then ok "demo timings on"; else warn "could not switch demo timings on"; fi
    fi
}

# --- 1. Lemonade --------------------------------------------------------------------------
step "AMD Lemonade"
if start_lemonade; then
    check_models || true
else
    warn "Inky will start, but every model call will fail until Lemonade answers."
fi

# --- 2. Already running? ------------------------------------------------------------------
port_owner() { lsof -nP -t -iTCP:"$PORT" -sTCP:LISTEN 2>/dev/null | head -n 1; }
if ping_ok || { [ -n "$(port_owner)" ] && wait_for_ping 6; }; then
    step "Inky is already answering on port $PORT (PID $(port_owner)). Reusing it."
    set_demo
    print_phone_urls
    exit 0
fi
if [ -n "$(port_owner)" ]; then
    die "Port $PORT is taken by PID $(port_owner), which isn't Inky. Pick another: scripts/run.sh --port $((PORT + 1))"
fi

# --- 3. Inky.app --------------------------------------------------------------------------
APP="$ROOT/mac/build/Inky.app"
if [ "$USE_APP" = 1 ] && [ -d "$APP" ]; then
    step "Opening Inky.app (it starts the server and the window watcher)"
    open_args=(--env "INKY_SERVER_PORT=$PORT")
    if [ "$DEMO" = 1 ]; then open_args+=(--env GREMLIN_DEMO=1); fi
    open "$APP" "${open_args[@]}"
    if wait_for_ping 60; then
        ok "server up on port $PORT"
        set_demo
        print_phone_urls
        echo "   Inky.app owns the server: quit it from its menu-bar icon."
        exit 0
    fi
    warn "Inky.app didn't bring the server up on port $PORT in 30 s. Falling back to Python here."
fi

# --- 4. Fallback: Python server + osascript watcher ---------------------------------------
step "Starting the Inky server and the window watcher (Ctrl+C stops both)"
PIDS=()
cleanup() {
    trap - INT TERM EXIT
    local pid
    for pid in "${PIDS[@]:-}"; do
        [ -n "$pid" ] && kill "$pid" 2>/dev/null || true
    done
    wait 2>/dev/null || true
    echo
    echo "Inky stopped."
}
trap cleanup INT TERM EXIT

LOG_DIR="$HOME/Library/Logs/Inky"
mkdir -p "$LOG_DIR"
if [ "$DEMO" = 1 ]; then export GREMLIN_DEMO=1; fi
"$PY" -m uvicorn server.main:app --host 0.0.0.0 --port "$PORT" >"$LOG_DIR/server.log" 2>&1 &
SERVER_PID=$!
PIDS+=("$SERVER_PID")
for _ in $(seq 1 60); do
    if ping_ok || ! kill -0 "$SERVER_PID" 2>/dev/null; then break; fi
    sleep 0.5
done
if ! kill -0 "$SERVER_PID" 2>/dev/null || ! ping_ok; then
    warn "Server did not answer /ping in 30 s. Last lines of $LOG_DIR/server.log:"
    tail -n 15 "$LOG_DIR/server.log" | sed 's/^/      /'
    exit 1
fi
ok "server up on port $PORT (log: $LOG_DIR/server.log)"
set_demo

"$PY" watcher/laptop.py --server "$BASE" &
PIDS+=("$!")
ok "watcher started (osascript; prints each window it sends)"

if [ "$BROWSER" = 1 ]; then open "$BASE/"; fi
print_phone_urls
wait
