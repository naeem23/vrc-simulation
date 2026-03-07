#!/bin/bash
# setup_phase5.sh
# Automates Phase 5 safety layer setup and evaluation
# Mirrors the pattern of setup_phase3.sh

set -e

echo "========================================"
echo "Phase 5: Safety Layer Setup & Evaluation"
echo "========================================"
echo ""

# ── Step 1: Create directories ────────────────────────────────────────────────
echo "[1/4] Creating directories..."
mkdir -p /root/safety_logs
mkdir -p /root/vrc_ws/results/phase5_evaluation
echo "✓ Directories created"
echo ""

# ── Step 2: Build the package ─────────────────────────────────────────────────
echo "[2/4] Building safety_layer package..."
cd /root/vrc_ws

colcon build --packages-select safety_layer \
  --symlink-install \
  2>&1 | tail -5

source install/setup.bash
echo "✓ Package built and sourced"
echo ""

# ── Step 3: Verify nodes are available ────────────────────────────────────────
echo "[3/4] Verifying installation..."

for node in confidence_checker safety_monitor command_validator evaluate_safety_layer; do
    if ros2 run safety_layer $node --help > /dev/null 2>&1; then
        echo "  ✓ $node"
    else
        echo "  ✗ $node — check for import errors"
    fi
done
echo ""

# ── Step 4: Run evaluation against Phase 3 results ───────────────────────────
echo "[4/4] Running Phase 5 evaluation..."
echo ""

# Find the most recent Phase 3 results file
BASELINE=$(ls -t /root/vrc_ws/results/baseline/results_*.json 2>/dev/null | head -1)

if [ -z "$BASELINE" ]; then
    # Fallback to test_results directory
    BASELINE=$(ls -t /root/test_results/results_*.json 2>/dev/null | head -1)
fi

if [ -z "$BASELINE" ]; then
    echo "⚠ No Phase 3 results found."
    echo "  Expected at: /root/vrc_ws/results/baseline/results_*.json"
    echo "  Copy your Phase 3 results there and re-run this script."
    echo ""
    echo "  Example:"
    echo "  mkdir -p /root/vrc_ws/results/baseline"
    echo "  cp /root/test_results/results_*.json /root/vrc_ws/results/baseline/"
    exit 1
fi

echo "  Using baseline: $BASELINE"
echo ""

ros2 run safety_layer evaluate_safety_layer \
    --results    "$BASELINE" \
    --output-dir /root/vrc_ws/results/phase5_evaluation

echo ""
echo "========================================"
echo "✅ Phase 5 Setup Complete!"
echo "========================================"
echo ""
echo "Deliverables:"
echo "  Safety logs:    /root/safety_logs/"
echo "  Eval results:   /root/vrc_ws/results/phase5_evaluation/"
echo "  Report:         /root/vrc_ws/results/phase5_evaluation/PHASE5_EVALUATION_REPORT.md"
echo ""
echo "To run individual nodes:"
echo ""
echo "  # Terminal 1 — Confidence checker"
echo "  ros2 run safety_layer confidence_checker \\"
echo "    --ros-args --params-file \$(ros2 pkg prefix safety_layer)/share/safety_layer/config/safety_params.yaml"
echo ""
echo "  # Terminal 2 — Safety monitor"
echo "  ros2 run safety_layer safety_monitor \\"
echo "    --ros-args --params-file \$(ros2 pkg prefix safety_layer)/share/safety_layer/config/safety_params.yaml"
echo ""
echo "  # Terminal 3 — Command validator"
echo "  ros2 run safety_layer command_validator \\"
echo "    --ros-args --params-file \$(ros2 pkg prefix safety_layer)/share/safety_layer/config/safety_params.yaml"
echo ""
echo "To monitor topics:"
echo "  ros2 topic echo /safety/decision"
echo "  ros2 topic echo /safety/approved_commands"
echo "  ros2 topic echo /safety/warnings"
echo "  ros2 topic echo /voice/robot_feedback"