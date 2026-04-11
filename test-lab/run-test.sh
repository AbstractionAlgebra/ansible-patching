#!/bin/bash
###############################################################################
# run-test.sh — Spin up test containers and run the patching playbook
#
# Usage:
#   ./test-lab/run-test.sh          # Build, start, test, leave running
#   ./test-lab/run-test.sh --reset  # Tear down, rebuild, test (clean slate)
#   ./test-lab/run-test.sh --down   # Just tear down containers
###############################################################################
set -euo pipefail
cd "$(dirname "$0")/.."

LAB_DIR="test-lab"

case "${1:-}" in
  --down)
    echo "🔻 Tearing down test lab..."
    docker compose -f "$LAB_DIR/docker-compose.yml" down --rmi local
    echo "✅ Done."
    exit 0
    ;;
  --reset)
    echo "🔄 Resetting test lab (full rebuild)..."
    docker compose -f "$LAB_DIR/docker-compose.yml" down --rmi local 2>/dev/null || true
    docker compose -f "$LAB_DIR/docker-compose.yml" up -d --build --force-recreate
    ;;
  *)
    echo "🚀 Starting test lab..."
    docker compose -f "$LAB_DIR/docker-compose.yml" up -d --build
    ;;
esac

echo ""
echo "⏳ Waiting for SSH to be ready..."
for port in 2201 2202 2203 2204; do
  for i in $(seq 1 30); do
    if ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
       -o ConnectTimeout=2 -i "$LAB_DIR/test_key" \
       -p "$port" ansible@127.0.0.1 "echo ready" 2>/dev/null; then
      echo "  ✅ Port $port ready"
      break
    fi
    if [ "$i" -eq 30 ]; then
      echo "  ❌ Port $port timed out"
      exit 1
    fi
    sleep 1
  done
done

echo ""
echo "🏥 Running patching playbook..."
echo "============================================="
ansible-playbook -i "$LAB_DIR/inventory.ini" patch_linux.yml
echo "============================================="
echo ""
echo "✅ Test complete. Containers still running."
echo ""
echo "To re-test from scratch:  ./test-lab/run-test.sh --reset"
echo "To tear down:             ./test-lab/run-test.sh --down"
