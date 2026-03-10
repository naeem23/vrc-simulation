#!/bin/bash
# Phase 3 Quick Setup Script
# Automates noise generation and test data creation

set -e  # Exit on error

echo "========================================"
echo "Phase 3: Noise Simulation Setup"
echo "========================================"
echo ""

# Step 1: Create directories
echo "[1/5] Creating directories..."
mkdir -p /root/noise_data
mkdir -p /root/clean_commands
mkdir -p /root/test_data
mkdir -p /root/test_results
echo "✓ Directories created"
echo ""

# Step 2: Generate noise samples
echo "[2/5] Generating background noise..."
echo "This will take ~30 seconds..."
ros2 run noise_simulator generate_noise_samples \
  --output-dir /root/noise_data \
  --duration 60 \
  --types office street machine crowd

echo "✓ Noise samples generated"
echo ""

# Step 3: Check for clean commands
echo "[3/5] Checking for clean commands..."
num_clean=$(ls /root/clean_commands/*.wav 2>/dev/null | wc -l)

if [ $num_clean -eq 0 ]; then
    echo "⚠ No clean commands found!"
    echo ""
    echo "You need to either:"
    echo "  A) Record commands on Windows and copy them:"
    echo "     docker cp C:\\path\\to\\clean_commands vrc_robot_sim:/root/clean_commands/"
    echo ""
    echo "  B) Generate synthetic commands with TTS (quick test):"
    read -p "Generate TTS commands now? (y/n): " generate_tts
    
    if [[ $generate_tts == "y" ]]; then
        echo "Installing espeak..."
        apt-get update -qq && apt-get install -y -qq espeak ffmpeg
        
        echo "Generating TTS commands..."
        # Multi-word commands use hyphens in the filename, e.g. go-to-kitchen_1.wav
        declare -A tts_commands=(
            ["forward"]="forward"
            ["backward"]="backward"
            ["left"]="left"
            ["right"]="right"
            ["stop"]="stop"
            ["turn-left"]="turn left"
            ["turn-right"]="turn right"
            ["turn-around"]="turn around"
            ["go-to-kitchen"]="go to kitchen"
            ["go-to-room"]="go to room"
            ["go-to-door"]="go to door"
            ["go-to-table"]="go to table"
            ["go-to-charging-station"]="go to charging station"
        )

        for file_stem in "${!tts_commands[@]}"; do
            spoken="${tts_commands[$file_stem]}"
            for i in 1 2 3; do
                echo "  Creating ${file_stem}_${i}.wav  (spoken: '$spoken')"
                espeak -v en -s 150 -w /tmp/${file_stem}_${i}.wav "$spoken" 2>/dev/null
                ffmpeg -i /tmp/${file_stem}_${i}.wav -ar 16000 -ac 1 \
                       /root/clean_commands/${file_stem}_${i}.wav -y 2>/dev/null
            done
        done
        echo "✓ TTS commands generated"
        num_clean=39
    else
        echo "❌ Cannot proceed without clean commands"
        exit 1
    fi
else
    echo "✓ Found $num_clean clean command files"
fi
echo ""

# Step 4: Mix clean + noise
echo "[4/5] Mixing clean commands with noise..."
echo "This will create test samples at different SNR levels..."
ros2 run noise_simulator mix_audio_with_noise \
  --clean-dir /root/clean_commands \
  --noise-dir /root/noise_data \
  --output-dir /root/test_data \
  --snr-levels 20 10 0 -5 \
  --stats-file /root/test_data/mixing_stats.json

echo "✓ Test data created"
echo ""

# Step 5: Generate test manifest
echo "[5/5] Generating test manifest..."

python3 << 'PYTHON_SCRIPT'
import json
import os
import glob
import re

# Maps the hyphenated file stem back to the spoken command string
FILE_STEM_TO_COMMAND = {
    "forward":              "forward",
    "backward":             "backward",
    "left":                 "left",
    "right":                "right",
    "stop":                 "stop",
    "turn-left":            "turn left",
    "turn-right":           "turn right",
    "turn-around":          "turn around",
    "go-to-kitchen":        "go to kitchen",
    "go-to-room":           "go to room",
    "go-to-door":           "go to door",
    "go-to-table":          "go to table",
    "go-to-charging-station": "go to charging station",
}

test_data_dir = '/root/test_data'
manifest = []

wav_files = glob.glob(os.path.join(test_data_dir, '*_snr*.wav'))

for filepath in sorted(wav_files):
    filename = os.path.basename(filepath)

    # Expected format: <cmd-stem>_<take>_<noise_type>_snr<N>db.wav
    # e.g.  go-to-kitchen_1_office_snr20db.wav
    #        forward_2_street_snr10db.wav
    m = re.match(r'^(.+?)_(\d+)_([^_]+)_snr(-?\d+)db\.wav$', filename)
    if not m:
        print(f"  ⚠ Skipping unrecognised filename format: {filename}")
        continue

    file_stem  = m.group(1)          # e.g. "go-to-kitchen"
    take       = int(m.group(2))     # e.g. 1
    noise_type = m.group(3)          # e.g. "office"
    snr_db     = int(m.group(4))     # e.g. 20

    command = FILE_STEM_TO_COMMAND.get(file_stem)
    if command is None:
        print(f"  ⚠ Unknown command stem '{file_stem}' in {filename} — skipping")
        continue

    manifest.append({
        "audio_path":   filepath,
        "ground_truth": command,
        "noise_type":   noise_type,
        "snr_db":       snr_db,
        "command":      command,
        "file_stem":    file_stem,
        "take":         take,
    })

manifest_path = os.path.join(test_data_dir, 'test_manifest.json')
with open(manifest_path, 'w') as f:
    json.dump(manifest, f, indent=2)

print(f"✓ Created manifest with {len(manifest)} test cases")
print(f"  Saved to: {manifest_path}")

# Quick breakdown by command
from collections import Counter
counts = Counter(e['command'] for e in manifest)
for cmd, n in sorted(counts.items()):
    print(f"  {cmd:<30} {n} entries")
PYTHON_SCRIPT

echo ""
echo "========================================"
echo "✅ Phase 3 Setup Complete!"
echo "========================================"
echo ""
echo "Summary:"
echo "  - Noise samples: 4 types (office, street, machine, crowd)"
echo "  - Clean commands: $num_clean files (13 commands × 3 takes)"
num_test=$(ls /root/test_data/*_snr*.wav 2>/dev/null | wc -l)
echo "  - Test samples: $num_test files"
echo ""
echo "Next steps:"
echo ""
echo "1. Run batch ASR test:"
echo "   ros2 run noise_simulator batch_test_asr \\"
echo "     --manifest /root/test_data/test_manifest.json \\"
echo "     --output-dir /root/test_results"
echo ""
echo "2. View results:"
echo "   cat /root/test_results/results_*.json | jq '.'"
echo ""
echo "3. Copy results to Windows:"
echo "   docker cp vrc_robot_sim:/root/test_results C:\\VRC_Project\\results"
echo ""