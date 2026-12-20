#!/usr/bin/env bash
set -euo pipefail

# Build a lightweight, R8-shrunk, signed Desikart Android Release APK
# Uses the persistent keystore in mobile/android-keystore/ so every
# future release installs smoothly over previous versions via In-App Update.

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MOBILE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
VERSION="$(node -e "console.log(require('$MOBILE_DIR/app.json').expo.version)")"
KEYSTORE="$MOBILE_DIR/android-keystore/desikart-release.keystore"

export JAVA_HOME="${JAVA_HOME:-/Applications/Android Studio.app/Contents/jbr/Contents/Home}"
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"

if [ ! -f "$KEYSTORE" ]; then
  echo "Missing signing keystore at $KEYSTORE"
  exit 1
fi

cd "$MOBILE_DIR/android"
./gradlew assembleRelease --no-daemon

mkdir -p "$MOBILE_DIR/releases"
OUT_APK="$MOBILE_DIR/releases/Desikart-v${VERSION}.apk"
cp app/build/outputs/apk/release/app-release.apk "$OUT_APK"

echo ""
echo "Built signed release APK: $OUT_APK"
ls -lh "$OUT_APK"
