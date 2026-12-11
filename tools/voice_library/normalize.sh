#!/usr/bin/env bash
# Even out Inky's clip loudness: calm lines to -16 LUFS, level-3 roasts to -14 LUFS (they should hit
# harder). Gain only (no compression), true peak capped at -1 dBTP. Reads from SRC, writes to DST.
#   tools/voice_library/normalize.sh <src dir of original mp3s> <dst dir>
# 64 kbps mono keeps speech clean and the 649 clips small enough for the repo.
set -euo pipefail
src="$1"; dst="$2"; mkdir -p "$dst"
one() {
  f="$1"; dst="$2"; id="$(basename "$f" .mp3)"
  target=-16; case "$id" in *_l3_*) target=-14;; esac
  I=$(ffmpeg -hide_banner -nostats -i "$f" -af ebur128 -f null - 2>&1 | awk '/^ +I:/ {v=$2} END {print v}')
  gain=$(awk -v t="$target" -v i="$I" 'BEGIN {printf "%.2f", t - i}')
  ffmpeg -hide_banner -loglevel error -y -i "$f" -af "volume=${gain}dB,alimiter=limit=0.89:level=disabled" \
    -ar 44100 -ac 1 -b:a ${BITRATE:-64k} "$dst/$id.mp3"
  echo "$id $I -> $target (${gain} dB)"
}
export -f one
ls "$src"/*.mp3 | xargs -P 4 -I{} bash -c 'one "$@"' _ {} "$dst"
