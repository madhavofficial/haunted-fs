#!/usr/bin/env bash
# Non-destructive 10-check end-to-end FUSE integration test for Haunted FS.
# Run inside container: `docker exec haunted-fs /app/tests/test_hauntedfs.sh`
set -euo pipefail

MNT="${1:-/haunted/mnt}"
LOWER="${2:-/haunted/lower}"
UPPER="${3:-/haunted/upper}"

BACKUP_DIR="$(mktemp -d)"
TOUCHED_FILES=(
  "service-config.yaml"
  "prod-crash.log"
  ".wh.prod-crash.log"
  "triage/prod-crash.log"
)

backup_upper_file() {
  local rel="$1"
  local src="$UPPER/$rel"
  local dst="$BACKUP_DIR/$rel"
  if [ -e "$src" ]; then
    mkdir -p "$(dirname "$dst")"
    cp -a "$src" "$dst"
    stat -c %a "$src" > "${dst}.mode"
  fi
}

restore_upper_state() {
  for rel in "${TOUCHED_FILES[@]}"; do
    local dst="$UPPER/$rel"
    local bak="$BACKUP_DIR/$rel"
    if [ -e "$bak" ]; then
      mkdir -p "$(dirname "$dst")"
      cp -a "$bak" "$dst"
      if [ -f "${bak}.mode" ]; then
        chmod "$(cat "${bak}.mode")" "$dst" 2>/dev/null || true
      fi
    else
      rm -f "$dst" 2>/dev/null || true
    fi
  done
  rmdir "$UPPER/triage" 2>/dev/null || true
  rm -rf "$BACKUP_DIR"
}

for rel in "${TOUCHED_FILES[@]}"; do
  backup_upper_file "$rel"
done
trap restore_upper_state EXIT

echo "=== Haunted FS End-to-End FUSE Test Suite (10 Checks, Non-Destructive) ==="
echo "Mount: $MNT | Lower: $LOWER | Upper: $UPPER"

# 1. Verify spectral realms are visible
echo "[1/10] Checking spectral realms in $MNT..."
ls "$MNT" | grep -q "ghosts"
ls "$MNT" | grep -q "triage"
ls "$MNT" | grep -q "cursed"
ls "$MNT" | grep -q "as-json"
echo "  OK: Spectral realms visible"

# 2. Dynamic spectral read in /ghosts (regression check for EIO)
echo "[2/10] Reading /ghosts/why-did-prod-break.log..."
GHOST_OUT="$(cat "$MNT/ghosts/why-did-prod-break.log")"
test -n "$GHOST_OUT"
echo "  OK: Read ${#GHOST_OUT} bytes (no EIO)"

# 3. Semantic JSON shift (/as-json/ -> valid jq JSON)
echo "[3/10] Verifying /as-json/prod-crash.log pipes cleanly into jq..."
cat "$MNT/as-json/prod-crash.log" | jq -e '._haunted_meta' >/dev/null
echo "  OK: Valid jq-parseable JSON"

# 4. Copy-on-Write isolation + /review/ diff
echo "[4/10] Testing Copy-on-Write on service-config.yaml..."
rm -f "$UPPER/service-config.yaml"
ORIG_HASH="$(sha256sum "$LOWER/service-config.yaml" | awk '{print $1}')"
echo "# test-cow-marker" >> "$MNT/service-config.yaml"
NEW_LOWER_HASH="$(sha256sum "$LOWER/service-config.yaml" | awk '{print $1}')"
test "$ORIG_HASH" = "$NEW_LOWER_HASH"
grep -q "test-cow-marker" "$UPPER/service-config.yaml"
REV_OUT="$(cat "$MNT/review/service-config.yaml")"
test -n "$REV_OUT"
echo "  OK: CoW isolated to upper & /review/ generated (${#REV_OUT} bytes)"

# 5. Write-to-Summon Triage (/triage/root-cause.md)
echo "[5/10] Testing Write-to-Summon root-cause.md in /triage/..."
cp "$MNT/prod-crash.log" "$MNT/triage/prod-crash.log"
ls "$MNT/triage" | grep -q "root-cause.md"
RCA_OUT="$(cat "$MNT/triage/root-cause.md")"
test -n "$RCA_OUT"
echo "  OK: Triage summoned & root-cause.md read (${#RCA_OUT} bytes, no EIO)"

# 6. Triage suggested-fix.patch
echo "[6/10] Testing /triage/suggested-fix.patch..."
PATCH_OUT="$(cat "$MNT/triage/suggested-fix.patch")"
test -n "$PATCH_OUT"
echo "  OK: suggested-fix.patch read (${#PATCH_OUT} bytes, no EIO)"

# 7. Executable /dream/ script
echo "[7/10] Testing /dream/check-open-ports.py..."
DREAM_OUT="$(cat "$MNT/dream/check-open-ports.py")"
test -n "$DREAM_OUT"
echo "  OK: Dreamed code read (${#DREAM_OUT} bytes)"

# 8. chmod 777 syscall path
echo "[8/10] Testing chmod 777..."
chmod 777 "$MNT/service-config.yaml"
test "$(stat -c %a "$MNT/service-config.yaml")" = "777"
echo "  OK: chmod 777 succeeded"

# 9. Whiteout (.wh.) deletion + /graveyard/ epitaph
echo "[9/10] Testing whiteout deletion & /graveyard/ epitaph..."
rm "$MNT/prod-crash.log"
test -f "$UPPER/.wh.prod-crash.log"
ls "$MNT/graveyard" | grep -q "prod-crash.log.epitaph.md"
EPI_OUT="$(cat "$MNT/graveyard/prod-crash.log.epitaph.md")"
test -n "$EPI_OUT"
echo "  OK: Whiteout created & graveyard epitaph read (${#EPI_OUT} bytes)"

# 10. Cursed resurrection on rm
echo "[10/10] Testing /cursed/ resurrection on rm..."
rm "$MNT/cursed/do-not-delete.txt"
RES_OUT="$(cat "$MNT/cursed/do-not-delete.txt")"
echo "$RES_OUT" | grep -q "RESURRECTED"
echo "  OK: Cursed file resurrected!"

echo "=== ALL 10 HAUNTED FS FUSE TESTS PASSED! ==="
