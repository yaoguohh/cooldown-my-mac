#!/usr/bin/env bash
# Build CooldownBar and package a distributable .dmg with an /Applications drop link,
# so a user who only ran `pipx install cooldown-my-mac` (no Swift toolchain) can just
# download, open the dmg, and drag the app across.
#
# Ad-hoc signed → recipients must clear quarantine on first launch:
#   xattr -dr com.apple.quarantine "/Applications/Cooldown.app"   # or right-click → Open
# For frictionless distribution, sign with a Developer ID + notarize before packaging.
set -euo pipefail

cd "$(dirname "$0")"

NAME="${APP_NAME:-Cooldown}"
VERSION="${APP_VERSION:-0.1.0}"
BUNDLE_ID="${BUNDLE_ID:-com.coldxiangyu.cooldownbar}"

APP_NAME="$NAME" APP_VERSION="$VERSION" BUNDLE_ID="$BUNDLE_ID" ./build-app.sh

SRC="dist/${NAME}.app"
[ -d "$SRC" ] || { echo "build did not produce $SRC" >&2; exit 1; }

DMG="dist/${NAME}-${VERSION}.dmg"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

cp -R "$SRC" "$STAGE/"
ln -s /Applications "$STAGE/Applications"   # drag-to-install target inside the dmg

rm -f "$DMG"
echo "==> hdiutil create $DMG"
hdiutil create -volname "$NAME" -srcfolder "$STAGE" -ov -format UDZO "$DMG" >/dev/null

echo "==> packaged $DMG"
echo "    ad-hoc 签名：接收方首次打开需去隔离 →  xattr -dr com.apple.quarantine \"/Applications/${NAME}.app\"（或右键→打开）。"
