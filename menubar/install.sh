#!/usr/bin/env bash
# Build CooldownBar and INSTALL it to /Applications (or ~/Applications), then launch.
# This — not `open dist/...` — is how you actually *use* the menu bar app: it lives
# outside the source tree, so `git clean`, a rebuild's `rm -rf dist`, or moving the
# repo never deletes the running binary. Pair it with the in-app "登录时启动" switch
# to get a resident, restart-surviving tool.
set -euo pipefail

cd "$(dirname "$0")"

NAME="${APP_NAME:-Cooldown}"
BUNDLE_ID="${BUNDLE_ID:-com.coldxiangyu.cooldownbar}"

# 1. Build the .app into dist/ (reuses build-app.sh's bundle assembly + signing).
APP_NAME="$NAME" BUNDLE_ID="$BUNDLE_ID" ./build-app.sh

SRC="dist/${NAME}.app"
[ -d "$SRC" ] || { echo "build did not produce $SRC" >&2; exit 1; }

# 2. Pick an install dir: /Applications if writable, else ~/Applications.
DEST_DIR="/Applications"
if [ ! -w "$DEST_DIR" ]; then
  DEST_DIR="$HOME/Applications"
  mkdir -p "$DEST_DIR"
  echo "==> /Applications not writable — installing to $DEST_DIR"
fi
DEST="$DEST_DIR/${NAME}.app"

# 3. Quit any running instance so we can overwrite its binary cleanly.
if pgrep -x "$NAME" >/dev/null 2>&1; then
  echo "==> quitting running $NAME"
  osascript -e "tell application id \"$BUNDLE_ID\" to quit" >/dev/null 2>&1 || true
  pkill -x "$NAME" >/dev/null 2>&1 || true
  for _ in 1 2 3 4 5 6; do pgrep -x "$NAME" >/dev/null 2>&1 || break; sleep 0.3; done
fi

# 4. Replace and launch from the install location.
rm -rf "$DEST"
cp -R "$SRC" "$DEST"
echo "==> installed $DEST"

open "$DEST"
echo "==> launched."
echo "    菜单栏点雪花 → 页脚开机自启开关，让它登录时常驻（登录项会指向 ${DEST}）。"
