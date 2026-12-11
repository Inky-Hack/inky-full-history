# Shared helpers for scripts/setup.sh and scripts/run.sh. Source it; don't run it.
# shellcheck shell=bash disable=SC2034  # variables here are used by the scripts that source this file

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/.venv/bin/python"

# Lemonade's OpenAI-compatible base URL. Same default and env var as server/config.py.
LEM_URL="${GREMLIN_LEMONADE_URL:-http://127.0.0.1:13305/api/v1}"
LEM_LOG="$HOME/Library/Logs/lemonade-inky.log"

# Models Inky needs, as `lemonade list` names them on macOS. GREMLIN_ROAST_MODEL swaps the
# language model (e.g. Qwen3.5-2B-GGUF on a busy 8 GB Mac); server/config.py reads the same var.
ROAST_MODEL="${GREMLIN_ROAST_MODEL:-Qwen3.5-4B-GGUF}"
STT_MODEL="${GREMLIN_STT_MODEL:-Whisper-Base}"
TTS_MODEL="${GREMLIN_TTS_MODEL:-kokoro-v1}"
VOICE="${GREMLIN_VOICE:-bm_fable}"

# Where the trained Gremlin-Judge GGUF goes. Lemonade lists every .gguf in it as extra.<name>.
MODELS_DIR="${GREMLIN_MODELS_DIR:-$ROOT/training/models}"

if [ -t 1 ]; then
    C_STEP=$'\033[36m'; C_OK=$'\033[32m'; C_WARN=$'\033[33m'; C_ERR=$'\033[31m'; C_OFF=$'\033[0m'
else
    C_STEP=""; C_OK=""; C_WARN=""; C_ERR=""; C_OFF=""
fi
step() { printf '\n%s== %s%s\n' "$C_STEP" "$*" "$C_OFF"; }
ok()   { printf '   %sok:%s %s\n' "$C_OK" "$C_OFF" "$*"; }
warn() { printf '   %s!!%s %s\n' "$C_WARN" "$C_OFF" "$*"; }
die()  { printf '   %sxx%s %s\n' "$C_ERR" "$C_OFF" "$*" >&2; exit 1; }

# True if Lemonade answers (127.0.0.1 first; "localhost" may be ::1 only). /health, or the
# OpenAI-style /models list for stand-ins without it. Neither loads a model.
lemonade_up() {
    local url
    for url in "$LEM_URL" "${LEM_URL/127.0.0.1/localhost}"; do
        if curl -sf -m 2 "$url/health" >/dev/null 2>&1 || curl -sf -m 2 "$url/models" >/dev/null 2>&1; then
            return 0
        fi
    done
    return 1
}

# Start lemond in the background if nothing answers. It keeps running after this script
# ends (like the menu-bar app would); stop it with the PID printed here.
start_lemonade() {
    if lemonade_up; then
        ok "Lemonade is running ($LEM_URL)"
        return 0
    fi
    if ! command -v lemond >/dev/null 2>&1; then
        warn "Lemonade isn't installed (no 'lemond'). Run scripts/setup.sh first."
        return 1
    fi
    mkdir -p "$(dirname "$LEM_LOG")"
    nohup lemond >>"$LEM_LOG" 2>&1 &
    local pid=$!
    printf '   starting lemond (PID %s, log %s) ' "$pid" "$LEM_LOG"
    local i
    for i in $(seq 1 60); do
        if lemonade_up; then
            printf '\n'
            ok "Lemonade is up after ~$((i / 2)) s. Stop it later with: kill $pid"
            return 0
        fi
        if ! kill -0 "$pid" 2>/dev/null; then
            printf '\n'
            warn "lemond exited. Last lines of $LEM_LOG:"
            tail -n 5 "$LEM_LOG" | sed 's/^/      /'
            return 1
        fi
        printf '.'
        sleep 0.5
    done
    printf '\n'
    warn "Lemonade did not answer in 30 s (see $LEM_LOG)."
    return 1
}

# Warn if Lemonade answers but lacks Inky's models. Usually setup wasn't run; after a reboot it
# can also mean the Lemonade system service (which keeps its models elsewhere) took the port.
# Asks the `lemonade` CLI, so it's skipped when GREMLIN_LEMONADE_URL points somewhere else.
check_models() {
    case "$LEM_URL" in *:13305/*) ;; *) return 0 ;; esac
    command -v lemonade >/dev/null 2>&1 || return 0
    local have m missing=""
    have="$(lemonade list --downloaded 2>/dev/null || true)"
    for m in "$ROAST_MODEL" "$STT_MODEL" "$TTS_MODEL"; do
        printf '%s\n' "$have" | grep -Fqw -- "$m" || missing="$missing $m"
    done
    if [ -z "$missing" ]; then
        ok "models ready: $ROAST_MODEL, $STT_MODEL, $TTS_MODEL"
        return 0
    fi
    warn "Lemonade is up but these models aren't downloaded:$missing"
    warn "Run scripts/setup.sh. If you pulled them before, check 'lemonade status': after a reboot the"
    warn "Lemonade system service can hold port 13305 with its own (empty) model folder."
    return 1
}

# LAN addresses the phone can use, one "interface ip" per line. en0 is Wi-Fi on a MacBook
# (172.20.10.x on iPhone Personal Hotspot); bridge100 is the Mac's own Internet Sharing.
lan_ips() {
    local ifc ip
    for ifc in $(ifconfig -l 2>/dev/null || echo en0); do
        case "$ifc" in lo*|utun*|awdl*|llw*|gif*|stf*|anpi*|ap*) continue ;; esac
        ip="$(ipconfig getifaddr "$ifc" 2>/dev/null || true)"
        case "$ip" in ''|169.254.*) continue ;; esac     # none, or link-local (no DHCP): useless to the phone
        printf '%s %s\n' "$ifc" "$ip"
    done
    return 0
}

ip_note() {
    case "$1" in
        172.20.10.*) printf '  <- iPhone Personal Hotspot' ;;
        192.168.2.*) printf '  <- Mac Internet Sharing' ;;
        *) ;;
    esac
}
