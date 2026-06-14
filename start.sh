#!/usr/bin/env bash
# ============================================================================
#  QR Reconstructor — Startup Script (Linux / macOS)
#  Copyright (c) 2026 QR Reconstructor Authors
#  License: Non-Commercial Use Only — see LICENSE file for full terms.
#
#  Checks for and terminates any existing service on port 8080 before launch.
# ============================================================================

set -euo pipefail

PORT=8080
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo ""
echo "===================================================="
echo "       QR Reconstructor — Service Launcher"
echo "===================================================="
echo ""

cd "$SCRIPT_DIR"

# ---------------------------------------------------------------------------
# Step 1 — Check for existing service on the target port
# ---------------------------------------------------------------------------
echo "[1/3] Checking port $PORT for existing services ..."

OLD_PID=$(lsof -ti tcp:"$PORT" 2>/dev/null || true)

if [[ -z "$OLD_PID" ]]; then
    OLD_PID=$(ss -tlnp 2>/dev/null | grep ":$PORT " | sed -n 's/.*pid=\([0-9]*\).*/\1/p' || true)
fi

if [[ -z "$OLD_PID" ]]; then
    echo "       No service found on port $PORT."
else
    # -----------------------------------------------------------------------
    # Step 2 — Kill the old process
    # -----------------------------------------------------------------------
    echo "       Found existing process PID: $OLD_PID on port $PORT."
    echo "[2/3] Terminating old process (PID $OLD_PID) ..."

    kill -9 "$OLD_PID" 2>/dev/null && echo "       Old process terminated successfully." \
        || echo "       Warning: Could not terminate PID $OLD_PID."

    sleep 1
fi

# ---------------------------------------------------------------------------
# Step 3 — Launch the application
# ---------------------------------------------------------------------------
echo "[3/3] Starting QR Reconstructor on port $PORT ..."

# Open browser (runs in background; may show loading until server is ready)
if command -v xdg-open &>/dev/null; then
    xdg-open "http://localhost:$PORT" &>/dev/null &
elif command -v open &>/dev/null; then
    open "http://localhost:$PORT" &>/dev/null &
fi

echo ""
echo "===================================================="
echo "  Service running at: http://localhost:$PORT"
echo "  Press Ctrl+C to stop."
echo "===================================================="
echo ""

python app.py
