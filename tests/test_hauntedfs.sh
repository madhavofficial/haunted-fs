#!/usr/bin/env bash
# End-to-end FUSE integration test for Haunted FS (run inside `docker exec haunted-fs /app/tests/test_hauntedfs.sh`).
set -euo pipefail

MNT="${1:-/haunted/mnt}"
LOWER="${2:-/haunted/lower}"
UPPER="${3:-/haunted/upper}"

echo "=== Haunted FS End-to-End FUSE Test Suite ==="
echo "Mount: $MNT | Lower: $LOWER | Upper: $UPPER"

# 1. Verify spectral realms are visible
echo "[1/8] Checking spectral realms in $MNT..."
ls "$MNT" | grep -q "ghosts"
ls "$MNT" | grep -q "triage"
ls "$MNT" | grep -q "cursed"
ls "$MNT" | grep -q "as-json"
echo "  OK: Spectral realms visible"

# 2. Dynamic spectral read in /ghosts (regression check for EIO)
echo "[2/8] Reading /ghosts/why-did-prod-break.log..."
GHOST_OUT="$(cat "$MNT/ghosts/why-did-prod-break.log")"
test -n "$GHOST_OUT"
echo "  OK: Read ${#GHOST_OUT} bytes (no EIO)"

# 3. Semantic JSON shift (/as-json/ -> valid jq JSON)
echo "[3/8] Verifying /as-json/prod-crash.log pipes cleanly into jq..."
cat "$MNT/as-json/prod-crash.log" | jq -e '._haunted_meta' >/dev/null
echo "  OK: Valid jq-parseable JSON"

# 4. Copy-on-Write isolation + /review/ diff
echo "[4/8] Testing Copy-on-Write on service-config.yaml..."
ORIG_HASH="$(sha256sum "$LOWER/service-config.yaml" | awk '{print $1}')"
echo "# test-cow-marker" >> "$MNT/service-config.yaml"
NEW_LOWER_HASH="$(sha256sum "$LOWER/service-config.yaml" | awk '{print $1}')"
test "$ORIG_HASH" = "$NEW_LOWER_HASH"
grep -q "test-cow-marker" "$UPPER/service-config.yaml"
REV_OUT="$(cat "$MNT/review/service-config.yaml")"
test -n "$REV_OUT"
echo "  OK: CoW isolated to upper & /review/ generated (${#REV_OUT} bytes)"

# 5. Write-to-Summon Triage (/triage/)
echo "[5/8] Testing Write-to-Summon in /triage/..."
cp "$MNT/prod-crash.log" "$MNT/triage/prod-crash.log"
ls "$MNT/triage" | grep -q "root-cause.md"
RCA_OUT="$(cat "$MNT/triage/root-cause.md")"
test -n "$RCA_OUT"
echo "  OK: Triage summoned & root-cause.md read (${#RCA_OUT} bytes, no EIO)"

# 6. Executable /dream/ script
echo "[6/8] Testing /dream/check-open-ports.py..."
DREAM_OUT="$(cat "$MNT/dream/check-open-ports.py")"
test -n "$DREAM_OUT"
echo "  OK: Dreamed code read (${#DREAM_OUT} bytes)"

# 7. chmod 777 syscall path
echo "[7/8] Testing chmod 777..."
chmod 777 "$MNT/service-config.yaml"
echo "  OK: chmod 777 succeeded"

# 8. Cursed resurrection on rm
echo "[8/8] Testing /cursed/ resurrection on rm..."
rm "$MNT/cursed/do-not-delete.txt"
RES_OUT="$(cat "$MNT/cursed/do-not-delete.txt")"
echo "$RES_OUT" | grep -q "RESURRECTED"
echo "  OK: Cursed file resurrected!"

# Cleanup test artifacts in upper
rm -f "$UPPER/service-config.yaml" "$UPPER/triage/prod-crash.log" 2>/dev/null || true

echo "=== ALL 8 HAUNTED FS FUSE TESTS PASSED! ==="
