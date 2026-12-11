#!/usr/bin/env bash
# Inky one-time setup on the demo Mac (Apple Silicon, macOS). Safe to run twice:
# every step checks before it changes anything.
#
#   scripts/setup.sh                  # Lemonade, .venv, config, model downloads
#   scripts/setup.sh --smoke          # ...then load each model once and test it (opt-in:
#                                     #    loads ~4 GB into memory, plays a line on the speaker)
#   scripts/setup.sh --python-only    # just the .venv
#   scripts/setup.sh --skip-models    # no model downloads (and no smoke test)
#   scripts/setup.sh --smoke --no-sound   # smoke test without playing the voice
#
# Env: GREMLIN_ROAST_MODEL=Qwen3.5-2B-GGUF for the lighter language model on a busy 8 GB Mac.
set -euo pipefail

# shellcheck source=scripts/common.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"
cd "$ROOT"

PYTHON_ONLY=0
SKIP_MODELS=0
SOUND=1
SMOKE=0
for arg in "$@"; do
    case "$arg" in
        --python-only) PYTHON_ONLY=1 ;;
        --skip-models) SKIP_MODELS=1 ;;
        --smoke) SMOKE=1 ;;
        --no-sound) SOUND=0 ;;
        -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
        *) die "unknown option: $arg (try --help)" ;;
    esac
done

[ "$(uname -s)" = "Darwin" ] || die "This script is for macOS. On Windows use scripts/setup.ps1 (legacy)."

# --- 1. Homebrew + Lemonade -------------------------------------------------------------
if [ "$PYTHON_ONLY" = 0 ]; then
    step "AMD Lemonade"
    if command -v lemonade >/dev/null 2>&1 && command -v lemond >/dev/null 2>&1; then
        ok "installed: $(lemonade --version 2>/dev/null | head -n 1)"
    else
        command -v brew >/dev/null 2>&1 || die "Homebrew is missing. Install it from https://brew.sh, then rerun this script."
        echo "   Installing Lemonade with Homebrew. It's a macOS .pkg, so macOS asks for your password."
        brew install --cask lemonade-server
        hash -r
        command -v lemonade >/dev/null 2>&1 || die "'lemonade' still isn't on PATH. Open a new terminal and rerun."
        ok "installed: $(lemonade --version 2>/dev/null | head -n 1)"
    fi
fi

# --- 2. Python venv + packages ----------------------------------------------------------
step "Python environment (.venv)"
if [ ! -x "$PY" ]; then
    if command -v uv >/dev/null 2>&1; then
        uv venv --python 3.12 .venv
    else
        command -v python3 >/dev/null 2>&1 || die "No python3. Install Python 3.11+ (python.org or 'brew install python@3.12')."
        python3 -m venv .venv
    fi
fi
if command -v uv >/dev/null 2>&1; then
    uv pip install --quiet --python "$PY" -r requirements.txt
else
    "$PY" -m pip install --quiet --upgrade pip
    "$PY" -m pip install --quiet -r requirements.txt
fi
"$PY" -c "import fastapi, uvicorn, httpx, multipart; print('   imports ok')"
ok ".venv ready ($("$PY" --version))"

if [ "$PYTHON_ONLY" = 1 ]; then
    step "Done (Python only). Start everything with: scripts/run.sh --demo"
    exit 0
fi

# --- 3. Lemonade running + configured ---------------------------------------------------
step "Lemonade server"
start_lemonade || die "Lemonade isn't answering, so models can't be pulled or tested."

cfg="$(lemonade config 2>/dev/null || true)"
# 2 per model type: Gremlin-Judge and the roast writer are both "llm" and must not evict each other.
if printf '%s\n' "$cfg" | grep -Eq '^[[:space:]]*max_loaded_models[[:space:]]+2[[:space:]]*$'; then
    ok "max_loaded_models=2"
else
    if lemonade config set max_loaded_models=2 >/dev/null; then
        ok "max_loaded_models=2 (set)"
    else
        warn "could not set max_loaded_models=2. Run: lemonade config set max_loaded_models=2"
    fi
fi
mkdir -p "$MODELS_DIR"
current_dir="$(printf '%s\n' "$cfg" | awk '$1 == "extra_models_dir" { $1 = ""; sub(/^ +/, ""); print; exit }')"
if [ "$current_dir" = "$MODELS_DIR" ]; then
    ok "extra_models_dir=$MODELS_DIR (drop the Gremlin-Judge .gguf here)"
elif [ -z "$current_dir" ] || [ "$current_dir" = "(empty)" ]; then
    if lemonade config set "extra_models_dir=$MODELS_DIR" >/dev/null; then
        ok "extra_models_dir=$MODELS_DIR (set; drop the Gremlin-Judge .gguf here)"
    else
        warn "could not set extra_models_dir. Run: lemonade config set extra_models_dir=\"$MODELS_DIR\""
    fi
else
    warn "extra_models_dir is already $current_dir. Left as is: put the Gremlin-Judge .gguf there."
fi

# --- 4. Models --------------------------------------------------------------------------
if [ "$SKIP_MODELS" = 1 ]; then
    step "Done (models skipped). Start everything with: scripts/run.sh --demo"
    exit 0
fi

step "Models"
have="$(lemonade list --downloaded 2>/dev/null || true)"
for m in "$ROAST_MODEL" "$STT_MODEL" "$TTS_MODEL"; do
    if printf '%s\n' "$have" | grep -Fqw -- "$m"; then
        ok "$m already downloaded"
    else
        echo "   pulling $m ..."
        if lemonade pull "$m"; then ok "$m"; else warn "pull $m failed. Retry: lemonade pull $m"; fi
    fi
done

# --- 5. Smoke tests (opt-in: each one loads a model) -------------------------------------
if [ "$SMOKE" = 0 ]; then
    step "Smoke tests skipped (they load every model). Run them once with: scripts/setup.sh --smoke"
else
    step "Smoke test: chat ($ROAST_MODEL, first call loads it, up to a minute)"
    tmp="$(mktemp -d "${TMPDIR:-/tmp}/inky-setup.XXXXXX")"
    trap 'rm -rf "$tmp"' EXIT
    chat_body="{\"model\":\"$ROAST_MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"Say hi in five words\"}],\"enable_thinking\":false,\"chat_template_kwargs\":{\"enable_thinking\":false},\"max_tokens\":20}"
    if curl -sf -m 180 "$LEM_URL/chat/completions" -H "Content-Type: application/json" -d "$chat_body" -o "$tmp/chat.json"; then
        reply="$("$PY" -c "import json,sys; print(json.load(open(sys.argv[1]))['choices'][0]['message']['content'].strip())" "$tmp/chat.json" 2>/dev/null || true)"
        if [ -n "$reply" ]; then ok "chat: $reply"; else warn "chat answered without text: $(head -c 300 "$tmp/chat.json")"; fi
    else
        warn "chat failed. Is $ROAST_MODEL pulled? Try: lemonade run $ROAST_MODEL"
    fi

    step "Smoke test: Inky's voice ($TTS_MODEL, voice $VOICE)"
    line="Statistics, is it? Lovely. Let's see how long that lasts."
    tts_body="{\"model\":\"$TTS_MODEL\",\"input\":\"$line\",\"voice\":\"$VOICE\",\"speed\":1.1,\"response_format\":\"wav\"}"
    if curl -sf -m 120 "$LEM_URL/audio/speech" -H "Content-Type: application/json" -d "$tts_body" -o "$tmp/voice.wav" &&
        [ "$(head -c 4 "$tmp/voice.wav")" = "RIFF" ]; then
        ok "speech: $(wc -c <"$tmp/voice.wav" | tr -d ' ') bytes of WAV"
        if [ "$SOUND" = 1 ]; then
            echo "   playing it on the speaker (afplay) ..."
            afplay "$tmp/voice.wav" || warn "afplay could not play it"
        fi

        step "Smoke test: speech to text ($STT_MODEL), on Inky's own line"
        # Whisper wants 16 kHz mono WAV, like the browser's push-to-talk sends.
        if afconvert -f WAVE -d LEI16@16000 -c 1 "$tmp/voice.wav" "$tmp/voice16k.wav" 2>/dev/null &&
            heard="$(curl -sf -m 120 "$LEM_URL/audio/transcriptions" -F "file=@$tmp/voice16k.wav" \
                -F "model=$STT_MODEL" -F "response_format=text")"; then
            ok "heard: $(printf '%s' "$heard" | tr -s '[:space:]' ' ')"
        else
            warn "transcription failed. Is $STT_MODEL pulled? Try: lemonade pull $STT_MODEL"
        fi
    else
        warn "speech failed. Is $TTS_MODEL pulled? Try: lemonade pull $TTS_MODEL"
    fi
fi

# --- 6. RAM note ------------------------------------------------------------------------
step "Memory"
ram_gb=$(( $(sysctl -n hw.memsize) / 1073741824 ))
echo "   This Mac has ${ram_gb} GB of unified memory (CPU and GPU share it)."
echo "   Inky loaded: $ROAST_MODEL (Qwen3.5-4B is 3.6 GB on disk, more with its context cache),"
echo "   Gremlin-Judge (~0.5-1 GB), Whisper-Base (0.15 GB), Kokoro (0.35 GB), Python and a browser."
if [ "$ram_gb" -le 8 ]; then
    echo "   On 8 GB that's tight. Close other apps for the demo. If loads fail or the Mac swaps:"
    echo "     lemonade pull Qwen3.5-2B-GGUF && export GREMLIN_ROAST_MODEL=Qwen3.5-2B-GGUF"
fi
if command -v memory_pressure >/dev/null 2>&1; then
    memory_pressure -Q 2>/dev/null | sed 's/^/   /' || true
fi

step "Done. Start everything with: scripts/run.sh --demo"
