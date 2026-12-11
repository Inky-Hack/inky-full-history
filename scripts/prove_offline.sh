#!/usr/bin/env bash
# Prove Inky's AI stays on this Mac, without trusting Inky's own code.
# Lists every established TCP connection of the Inky server (whatever listens on $PORT) and of the
# model servers (lemond, llama-server, whisper, kokoro, FastFlowLM) with the system's own lsof,
# sorts each by where the other end is (loopback, LAN, internet), and exits 1 if anything talks
# to the internet.
#
#   scripts/prove_offline.sh            # once
#   scripts/prove_offline.sh --watch    # refresh every 2 s
#   PORT=8105 scripts/prove_offline.sh  # Inky on another port
PORT="${PORT:-8000}"

where() {   # IP -> loopback | lan | internet
  case "$1" in
    127.*|::1|::ffff:127.*) echo loopback ;;
    10.*|192.168.*|169.254.*|172.1[6-9].*|172.2[0-9].*|172.3[01].*|fe80:*|fc*|fd*) echo lan ;;
    *) echo internet ;;
  esac
}

check() {
  local pids
  pids=$( { lsof -nP -t -iTCP:"$PORT" -sTCP:LISTEN 2>/dev/null
            pgrep -i '^(lemond|lemonade|llama-server|whisper|kokoro|koko|flm)' 2>/dev/null; } | sort -u | paste -sd, -)
  if [ -z "$pids" ]; then
    echo "Nothing found: is Inky running on port $PORT, and Lemonade started?"
    return 2
  fi
  echo "Watching: $(ps -o comm= -p "$pids" | xargs -n1 basename | sort -u | paste -sd' ' -)"
  local loop=0 lan=0 net=0 cmd name remote ip w
  while read -r cmd name; do
    remote="${name##*->}"            # 127.0.0.1:52344->127.0.0.1:13305  ->  127.0.0.1:13305
    ip="${remote%:*}"; ip="${ip#[}"; ip="${ip%]}"
    w=$(where "$ip")
    printf '  %-16s %-40s %s\n' "$cmd" "$remote" "$w"
    case "$w" in loopback) loop=$((loop+1));; lan) lan=$((lan+1));; *) net=$((net+1));; esac
  done < <(lsof -nP -a -iTCP -sTCP:ESTABLISHED -p "$pids" 2>/dev/null | awk 'NR>1 {print $1, $9}')
  if [ "$net" -eq 0 ]; then
    printf '\033[32mPASS: 0 connections to the internet (%d loopback, %d on the local network).\033[0m\n' "$loop" "$lan"
    return 0
  fi
  printf '\033[31mFAIL: %d connection(s) to the internet.\033[0m\n' "$net"
  return 1
}

if [ "${1:-}" = "--watch" ]; then
  while true; do clear; date +%H:%M:%S; check; sleep 2; done
fi
check
