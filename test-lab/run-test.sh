#!/bin/bash
###############################################################################
# run-test.sh — Test lab driver for the ansible-patching role.
#
# Modes (default if none given: --matrix):
#   --matrix       Run patch_linux.yml + assert.yml against the 8-host matrix
#                  (current + stale variants for each supported OS).
#   --current      Run only against the 4 current-image hosts.
#   --stale        Run only against the 4 stale-image hosts.
#   --broken       Run against the 2 deliberately-broken hosts and expect
#                  ansible-playbook to FAIL. Used to verify the role's rescue
#                  path fires correctly on unreachable repos.
#
# Modifiers:
#   --idempotent   After the initial run succeeds, run the playbook a second
#                  time and assert no host reports updates_applied=true.
#                  (Ignored in --broken mode.)
#
# Lifecycle:
#   --reset        Tear down + rebuild the active profile (clean slate).
#   --down         Stop and remove all containers + locally-built images.
#   --prune        docker image prune + builder prune (reclaim disk).
#
# Combine freely:
#   ./test-lab/run-test.sh --reset --matrix --idempotent
#   ./test-lab/run-test.sh --reset --broken
#   ./test-lab/run-test.sh --down --prune
#
# The test SSH keypair is generated automatically into test-lab/test_key{,.pub}
# on first run if missing. The keypair is gitignored.
###############################################################################
set -euo pipefail
cd "$(dirname "$0")/.."

LAB_DIR="test-lab"
COMPOSE_FILE="$LAB_DIR/docker-compose.yml"
INVENTORY="$LAB_DIR/inventory.ini"
INVENTORY_BROKEN="$LAB_DIR/inventory.broken.ini"
KEY="$LAB_DIR/test_key"

DO_RESET=0
DO_DOWN=0
DO_PRUNE=0
DO_IDEMPOTENT=0
MODE=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --reset) DO_RESET=1 ;;
    --down) DO_DOWN=1 ;;
    --prune) DO_PRUNE=1 ;;
    --idempotent) DO_IDEMPOTENT=1 ;;
    --matrix) MODE="matrix" ;;
    --current) MODE="current" ;;
    --stale) MODE="stale" ;;
    --broken) MODE="broken" ;;
    -h|--help)
      sed -n '3,32p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown flag: $1" >&2
      echo "Try: $0 --help" >&2
      exit 1
      ;;
  esac
  shift
done

# Default mode if no lifecycle-only action was requested
if [[ -z "$MODE" && "$DO_DOWN" -eq 0 && "$DO_PRUNE" -eq 0 ]]; then
  MODE="matrix"
fi

# ---------- Generate ephemeral test SSH key if missing ----------
if [[ ! -f "$KEY" ]]; then
  echo "🔑 Generating ephemeral test SSH keypair at $KEY"
  ssh-keygen -t ed25519 -N "" -C "ansible-patching-test-lab" -f "$KEY" >/dev/null
fi
# Enforce key perms on every run — SSH refuses to load a private key that is
# group/world-readable, and the key file can land at 0664 after a git clone
# (umask-dependent) even though it's gitignored in fresh checkouts.
chmod 600 "$KEY"
chmod 644 "$KEY.pub"

# ---------- Lifecycle: --down (always runs first if requested) ----------
if [[ "$DO_DOWN" -eq 1 ]]; then
  echo "🔻 Tearing down all profiles..."
  docker compose -f "$COMPOSE_FILE" --profile all down --rmi local 2>/dev/null || true
  echo "✅ Teardown complete."
fi

# ---------- Lifecycle: --prune ----------
if [[ "$DO_PRUNE" -eq 1 ]]; then
  echo "🧹 Pruning unused docker images and build cache..."
  docker image prune -f
  docker builder prune -f
  echo "✅ Prune complete."
fi

# Nothing else to do if no mode was selected
if [[ -z "$MODE" ]]; then
  exit 0
fi

# Map mode → compose profile + inventory
case "$MODE" in
  matrix)  PROFILE="matrix";  USE_INVENTORY="$INVENTORY" ;;
  current) PROFILE="current"; USE_INVENTORY="$INVENTORY" ;;
  stale)   PROFILE="stale";   USE_INVENTORY="$INVENTORY" ;;
  broken)  PROFILE="broken";  USE_INVENTORY="$INVENTORY_BROKEN" ;;
esac

# ---------- Lifecycle: --reset (only the active profile) ----------
if [[ "$DO_RESET" -eq 1 ]]; then
  echo "🔄 Resetting profile '$PROFILE' (full rebuild)..."
  docker compose -f "$COMPOSE_FILE" --profile "$PROFILE" down --rmi local 2>/dev/null || true
fi

# ---------- Bring up containers and wait for healthchecks ----------
echo "🚀 Starting profile '$PROFILE'..."
docker compose -f "$COMPOSE_FILE" --profile "$PROFILE" up -d --build --wait

# ---------- Broken mode: expect failure ----------
if [[ "$MODE" == "broken" ]]; then
  echo ""
  echo "💥 Running patching playbook against BROKEN hosts (expecting failure)..."
  echo "============================================="
  set +e
  ansible-playbook -i "$USE_INVENTORY" patch_linux.yml
  PLAYBOOK_RC=$?
  set -e
  echo "============================================="

  if [[ "$PLAYBOOK_RC" -eq 0 ]]; then
    echo "❌ FAIL: broken hosts unexpectedly succeeded (exit code 0)."
    echo "   The role's rescue path is NOT firing on unreachable repos —"
    echo "   investigate precheck.yml refresh tasks before trusting the matrix."
    exit 1
  fi

  echo "✅ Broken hosts failed as expected (exit code $PLAYBOOK_RC)."
  echo "   Rescue path fired and ansible-playbook returned non-zero."
  exit 0
fi

# ---------- Normal modes: initial run + assertions ----------
echo ""
echo "🏥 Running patching playbook (initial run + assertions)..."
echo "============================================="
ansible-playbook \
  -i "$USE_INVENTORY" \
  patch_linux.yml \
  "$LAB_DIR/assert.yml" \
  -e "test_phase=initial"
echo "============================================="
echo "✅ Initial run + assertions passed."

# ---------- Optional idempotency check ----------
if [[ "$DO_IDEMPOTENT" -eq 1 ]]; then
  echo ""
  echo "♻️  Running idempotency check (second invocation, expects zero changes)..."
  echo "============================================="
  ansible-playbook \
    -i "$USE_INVENTORY" \
    patch_linux.yml \
    "$LAB_DIR/assert.yml" \
    -e "test_phase=idempotent"
  echo "============================================="
  echo "✅ Idempotency check passed."
fi

echo ""
echo "✅ Test complete. Containers still running on profile '$PROFILE'."
echo ""
echo "Re-test:           $0 --reset --$MODE"
echo "Idempotency check: $0 --$MODE --idempotent"
echo "Rescue-path test:  $0 --reset --broken"
echo "Tear down:         $0 --down"
