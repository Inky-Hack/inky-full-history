#!/bin/bash
# Build mac/build/Inky.app: release binary, Info.plist, icon, ad-hoc signature.
#   ./build.sh                  # ad-hoc signed
#   INKY_SIGN_ID="Apple Development: …" ./build.sh   # a real identity keeps the Accessibility grant across rebuilds
set -euo pipefail
cd "$(dirname "$0")"
MAC="$(pwd)"
REPO="$(cd .. && pwd)"
APP="$MAC/build/Inky.app"

echo "==> swift build -c release"
if ! swift build -c release --product Inky > "$MAC/build.log.tmp" 2>&1; then
    cat "$MAC/build.log.tmp"; rm -f "$MAC/build.log.tmp"; echo "build failed"; exit 1
fi
grep -E "warning:|complete" "$MAC/build.log.tmp" || true
WARNINGS=$(grep -c "warning:" "$MAC/build.log.tmp" || true)
rm -f "$MAC/build.log.tmp"
BIN="$(swift build -c release --product Inky --show-bin-path)/Inky"

echo "==> assembling $APP"
mkdir -p "$MAC/build"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN" "$APP/Contents/MacOS/Inky"
cp "$MAC/Resources/Info.plist" "$APP/Contents/Info.plist"
plutil -replace InkyRepoPath -string "$REPO" "$APP/Contents/Info.plist"
plutil -lint "$APP/Contents/Info.plist" >/dev/null
printf 'APPL????' > "$APP/Contents/PkgInfo"

echo "==> icon"
ICONSET="$MAC/build/Inky.iconset"
rm -rf "$ICONSET"
"$BIN" --render-icon "$ICONSET"
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/Inky.icns"
rm -rf "$ICONSET"

echo "==> notch font (Source Serif 4, from ui/assets/fonts)"
FONT="$REPO/ui/assets/fonts/source-serif-4-latin.woff2"
if [ -f "$FONT" ]; then cp "$FONT" "$APP/Contents/Resources/"; else echo "  (missing: the notch falls back to the system serif)"; fi

SIGN_ID="${INKY_SIGN_ID:--}"
echo "==> codesign (${SIGN_ID/#-/ad-hoc})"
codesign --force --deep -s "$SIGN_ID" "$APP"
codesign --verify --deep --strict "$APP"

# Accessibility grants are tied to the signature. Ad-hoc: a changed binary needs a re-grant.
CDHASH=$(codesign -dvvv "$APP" 2>&1 | awk -F= '/^CDHash=/{print $2}')
PREV=$(cat "$MAC/build/.cdhash" 2>/dev/null || true)
echo "$CDHASH" > "$MAC/build/.cdhash"

echo
echo "Built $APP  (warnings: $WARNINGS, cdhash ${CDHASH:0:12})"
echo "Repo baked in: $REPO"
if [ -n "$PREV" ] && [ "$PREV" != "$CDHASH" ] && [ "$SIGN_ID" = "-" ]; then
    echo
    echo "Note: the binary changed, so macOS treats it as a new app for Accessibility."
    echo "Re-grant once:  tccutil reset Accessibility ai.formzo.inky && open \"$APP\""
    echo "then switch Inky on in System Settings > Privacy & Security > Accessibility."
fi
