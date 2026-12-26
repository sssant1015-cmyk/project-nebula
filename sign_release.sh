#!/usr/bin/env bash
# Align and sign the Nebula release APK.
# Usage: ./sign_release.sh [unsigned.apk] [signed.apk]
# Override defaults with env vars: KEYSTORE, KEY_ALIAS, STORE_PASS, KEY_PASS, ANDROID_HOME, JAVA_HOME
set -euo pipefail

APK="${1:-dist/Nebula-1.3.0.apk}"
OUT="${2:-dist/Nebula-1.3.0-release.apk}"
KEYSTORE="${KEYSTORE:-nebula-release.keystore}"
ALIAS="${KEY_ALIAS:-nebula-release}"
STORE_PASS="${STORE_PASS:-nebula123}"
KEY_PASS="${KEY_PASS:-nebula123}"

CACHE="$HOME/AppData/Local/BeeWare/briefcase/Cache/tools"
SDK="${ANDROID_HOME:-$CACHE/android_sdk}"
BT="$(ls -d "$SDK"/build-tools/*/ 2>/dev/null | sort -V | tail -1 || true)"
if [ -z "$BT" ]; then
  SDK="$CACHE/android_sdk"
  BT="$(ls -d "$SDK"/build-tools/*/ | sort -V | tail -1)"
fi
BT="${BT%/}"
if [ ! -d "${JAVA_HOME:-}" ]; then
  export JAVA_HOME="$CACHE/java17"
fi

ALIGNED="${OUT%.apk}-aligned.apk"
"$BT/zipalign.exe" -f -p 4 "$APK" "$ALIGNED"
"$BT/apksigner.bat" sign --ks "$KEYSTORE" --ks-key-alias "$ALIAS" \
  --ks-pass "pass:$STORE_PASS" --key-pass "pass:$KEY_PASS" \
  --out "$OUT" "$ALIGNED"
rm -f "$ALIGNED"
"$BT/apksigner.bat" verify --verbose "$OUT"
echo "Signed APK: $OUT"
