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
        for cmd in "forward" "backward" "left" "right" "stop"; do
            for i in 1 2 3; do
                echo "  Creating ${cmd}_${i}.wav"
                espeak -v en -s 150 -w /tmp/${cmd}_${i}.wav "$cmd" 2>/dev/null
                ffmpeg -i /tmp/${cmd}_${i}.wav -ar 16000 -ac 1 \
                       /root/clean_commands/${cmd}_${i}.wav -y 2>/dev/null
            done
        done
        echo "✓ TTS commands generated"
        num_clean=15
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

test_data_dir = '/root/test_data'
manifest = []

# Find all mixed wav files
wav_files = glob.glob(os.path.join(test_data_dir, '*_snr*.wav'))

for filepath in sorted(wav_files):
    filename = os.path.basename(filepath)
    
    # Parse filename: command_take_noisetype_snrXXdb.wav
    parts = filename.replace('.wav', '').split('_')
    
    if len(parts) >= 4:
        command = parts[0]
        take = int(parts[1]) if parts[1].isdigit() else 1
        noise_type = parts[2]
        snr_part = parts[3]  # snr20db
        snr_db = int(snr_part.replace('snr', '').replace('db', ''))
        
        manifest.append({
            "audio_path": filepath,
            "ground_truth": command,
            "noise_type": noise_type,
            "snr_db": snr_db,
            "command": command,
            "take": take
        })

manifest_path = os.path.join(test_data_dir, 'test_manifest.json')
with open(manifest_path, 'w') as f:
    json.dump(manifest, f, indent=2)

print(f"✓ Created manifest with {len(manifest)} test cases")
print(f"  Saved to: {manifest_path}")
PYTHON_SCRIPT

echo ""
echo "========================================"
echo "✅ Phase 3 Setup Complete!"
echo "========================================"
echo ""
echo "Summary:"
echo "  - Noise samples: 4 types (office, street, machine, crowd)"
echo "  - Clean commands: $num_clean files"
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