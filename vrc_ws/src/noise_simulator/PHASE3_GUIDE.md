# Phase 3: Noise Simulation & ASR Testing

## Overview

In Phase 3, you'll create a complete noise testing framework to evaluate ASR performance under different acoustic conditions. This is the CORE of your research project!

## What We're Building

```
Clean Voice Commands
        ↓
    + Noise (Office/Street/Machine/Crowd)
        ↓
    @ Different SNR levels (20dB, 10dB, 0dB, -5dB)
        ↓
    = Test Dataset
        ↓
    → ASR Recognition
        ↓
    → Performance Metrics (WER, Accuracy, Latency)
```

---

## Step 1: Setup Noise Simulator Package

### 1.1 Copy Package to Workspace

Copy the `noise_simulator` folder to:
```
C:\VRC_Project\vrc_ws\src\noise_simulator\
```

### 1.2 Build Package

```bash
# Inside container
cd /root/vrc_ws
colcon build --packages-select noise_simulator
source install/setup.bash
```

### 1.3 Verify Installation

```bash
# Check available commands
ros2 run noise_simulator <TAB><TAB>

# Should show:
#   batch_test_asr
#   generate_noise_samples
#   mix_audio_with_noise
```

---

## Step 2: Generate Background Noise

Generate synthetic background noise for different environments:

```bash
# Generate all noise types (60 seconds each)
ros2 run noise_simulator generate_noise_samples \
  --output-dir /root/noise_data \
  --duration 60 \
  --types office street machine crowd

# Expected output:
# ✓ Saved: /root/noise_data/office_noise.wav
# ✓ Saved: /root/noise_data/street_noise.wav
# ✓ Saved: /root/noise_data/machine_noise.wav
# ✓ Saved: /root/noise_data/crowd_noise.wav
```

### Noise Types Generated:

- **Office**: AC hum, keyboard clicks, distant murmur
- **Street**: Traffic rumble, car passes, wind
- **Machine**: Motor hum, vibrations, mechanical clanks
- **Crowd**: Overlapping voices, general chatter, occasional laughter

---

## Step 3: Create Clean Voice Commands

You have two options:

### Option A: Record on Windows (Recommended for Final Tests)

Use **Audacity** or **Windows Voice Recorder**:

**Settings:**
- Format: WAV
- Sample rate: 16000 Hz (16 kHz)
- Channels: Mono
- Duration: 2-3 seconds per command

**Commands to record:**
- "forward" (3 variations)
- "backward" (3 variations)
- "left" or "turn left" (3 variations)
- "right" or "turn right" (3 variations)
- "stop" (3 variations)

Save as: `forward_1.wav`, `forward_2.wav`, etc.

**Copy to container:**
```powershell
# Windows PowerShell
docker cp C:\path\to\clean_commands vrc_robot_sim:/root/clean_commands/
```

### Option B: Use Text-to-Speech (Quick Testing)

Create synthetic speech for rapid prototyping:

```bash
# Inside container
mkdir -p /root/clean_commands

# Install espeak (if not already installed)
apt-get update && apt-get install -y espeak ffmpeg

# Generate commands
for cmd in "forward" "backward" "left" "right" "stop"; do
    espeak -v en -s 150 -w /tmp/${cmd}.wav "$cmd"
    ffmpeg -i /tmp/${cmd}.wav -ar 16000 -ac 1 /root/clean_commands/${cmd}.wav -y
done
```

---

## Step 4: Mix Clean Commands with Noise

Create test dataset at different SNR levels:

```bash
# Mix all clean commands with all noise types at multiple SNR levels
ros2 run noise_simulator mix_audio_with_noise \
  --clean-dir /root/clean_commands \
  --noise-dir /root/noise_data \
  --output-dir /root/test_data \
  --snr-levels 20 10 0 -5 \
  --stats-file /root/test_data/mixing_stats.json

# This creates files like:
# forward_1_office_snr20db.wav
# forward_1_office_snr10db.wav
# forward_1_street_snr20db.wav
# ... etc
```

**Expected output:**
```
✓ Created: forward_1_office_snr20db.wav (target: 20 dB, actual: 20.02 dB)
✓ Created: forward_1_office_snr10db.wav (target: 10 dB, actual: 10.01 dB)
✓ Created: forward_1_street_snr20db.wav (target: 20 dB, actual: 19.98 dB)
...
✓ Created 60 mixed audio files
```

---

## Step 5: Create Test Manifest

Create a JSON file listing all test cases with ground truth:

```bash
# Create manifest
cat > /root/test_data/test_manifest.json << 'EOF'
[
  {
    "audio_path": "/root/test_data/forward_1_office_snr20db.wav",
    "ground_truth": "forward",
    "noise_type": "office",
    "snr_db": 20,
    "command": "forward",
    "take": 1
  },
  {
    "audio_path": "/root/test_data/forward_1_office_snr10db.wav",
    "ground_truth": "forward",
    "noise_type": "office",
    "snr_db": 10,
    "command": "forward",
    "take": 1
  },
  {
    "audio_path": "/root/test_data/forward_1_street_snr20db.wav",
    "ground_truth": "forward",
    "noise_type": "street",
    "snr_db": 20,
    "command": "forward",
    "take": 1
  }
]
EOF
```

**Or generate automatically with Python:**

```python
import json
import os

test_data_dir = '/root/test_data'
commands = ['forward', 'backward', 'left', 'right', 'stop']
noise_types = ['office', 'street', 'machine', 'crowd']
snr_levels = [20, 10, 0, -5]
takes = [1, 2, 3]

manifest = []
for cmd in commands:
    for take in takes:
        for noise in noise_types:
            for snr in snr_levels:
                filename = f"{cmd}_{take}_{noise}_snr{snr}db.wav"
                filepath = os.path.join(test_data_dir, filename)
                
                if os.path.exists(filepath):
                    manifest.append({
                        "audio_path": filepath,
                        "ground_truth": cmd,
                        "noise_type": noise,
                        "snr_db": snr,
                        "command": cmd,
                        "take": take
                    })

with open('/root/test_data/test_manifest.json', 'w') as f:
    json.dump(manifest, f, indent=2)

print(f"✓ Created manifest with {len(manifest)} test cases")
```

---

## Step 6: Run Batch Tests

Test all audio files and collect metrics:

```bash
# Run batch ASR testing
ros2 run noise_simulator batch_test_asr \
  --model-path /root/vosk-models/vosk-model-small-en-us-0.15 \
  --manifest /root/test_data/test_manifest.json \
  --output-dir /root/test_results
```

**Expected output:**
```
[1/60] Testing: forward_1_office_snr20db.wav
  Ground truth: "forward"
  Recognized:   "forward"
  Correct: True
  WER: 0.00%
  Accuracy: 100.00%
  Confidence: 0.987
  Latency: 156.3 ms

[2/60] Testing: forward_1_office_snr10db.wav
  Ground truth: "forward"
  Recognized:   "forward"
  Correct: True
  WER: 0.00%
  Accuracy: 100.00%
  Confidence: 0.892
  Latency: 158.7 ms

...

SUMMARY STATISTICS
==================================================
Total tests: 60
Correct: 52/60 (86.67%)
Average WER: 15.23%
Average Accuracy: 84.77%
Average Confidence: 0.823
Average Latency: 162.4 ms

Performance by SNR:
  SNR 20 dB: 15/15 correct (100.00% accuracy)
  SNR 10 dB: 14/15 correct (93.33% accuracy)
  SNR 0 dB: 12/15 correct (80.00% accuracy)
  SNR -5 dB: 11/15 correct (73.33% accuracy)

Performance by Noise Type:
  office: 14/15 correct (93.33% accuracy)
  street: 13/15 correct (86.67% accuracy)
  machine: 12/15 correct (80.00% accuracy)
  crowd: 13/15 correct (86.67% accuracy)

✓ Results saved to: /root/test_results/results_20260218_143022.csv
✓ Results saved to: /root/test_results/results_20260218_143022.json
```

---

## Step 7: Analyze Results

### View Results

```bash
# View CSV results
column -t -s, /root/test_results/results_*.csv | less -S

# View JSON results
cat /root/test_results/results_*.json | jq '.'
```

### Copy Results to Windows

```powershell
# Windows PowerShell
docker cp vrc_robot_sim:/root/test_results C:\VRC_Project\results
```

### Visualize with Python

```python
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

# Load results
df = pd.read_csv('results_20260218_143022.csv')

# Plot 1: Accuracy by SNR
plt.figure(figsize=(10, 6))
snr_accuracy = df.groupby('snr_db')['accuracy'].mean()
plt.plot(snr_accuracy.index, snr_accuracy.values * 100, marker='o')
plt.xlabel('SNR (dB)')
plt.ylabel('Accuracy (%)')
plt.title('ASR Accuracy vs SNR Level')
plt.grid(True)
plt.savefig('accuracy_vs_snr.png')

# Plot 2: Accuracy by Noise Type
plt.figure(figsize=(10, 6))
noise_accuracy = df.groupby('noise_type')['accuracy'].mean()
noise_accuracy.plot(kind='bar')
plt.ylabel('Accuracy (%)')
plt.title('ASR Accuracy by Noise Type')
plt.xticks(rotation=45)
plt.tight_layout()
plt.savefig('accuracy_by_noise.png')

# Plot 3: Latency distribution
plt.figure(figsize=(10, 6))
df['latency_ms'].hist(bins=30)
plt.xlabel('Latency (ms)')
plt.ylabel('Count')
plt.title('Recognition Latency Distribution')
plt.savefig('latency_distribution.png')

print("✓ Plots saved!")
```

---

## Quick Test Workflow

For rapid iteration during development:

```bash
# 1. Generate noise (once)
ros2 run noise_simulator generate_noise_samples --output-dir /root/noise_data

# 2. Create a few test samples
# (Use TTS or record 1-2 commands)

# 3. Mix quickly
ros2 run noise_simulator mix_audio_with_noise \
  --clean-dir /root/clean_commands \
  --noise-dir /root/noise_data \
  --output-dir /root/quick_test \
  --snr-levels 20 10

# 4. Test manually
ros2 run voice_control audio_file_processor \
  --audio-folder /root/quick_test

# Watch in another terminal:
ros2 topic echo /voice/recognized_text
```

---

## Troubleshooting

### "No module named scipy"

```bash
pip3 install scipy --break-system-packages
```

### "No such file or directory: /root/noise_data"

```bash
mkdir -p /root/noise_data /root/clean_commands /root/test_data
```

### Audio files not 16kHz mono

Convert with ffmpeg:
```bash
ffmpeg -i input.wav -ar 16000 -ac 1 output.wav
```

---

## Expected Deliverables from Phase 3

After completing Phase 3, you should have:

- [x] Noise dataset (4 types, 60s each)
- [x] Clean command recordings (5 commands, 3 takes each)
- [x] Test dataset (5 commands × 3 takes × 4 noise types × 4 SNR levels = 240 files)
- [x] Test manifest (JSON file with all test cases)
- [x] Batch test results (CSV + JSON)
- [x] Performance metrics (WER, accuracy, latency by SNR and noise type)
- [x] Visualization plots

---

## Next: Phase 4 Preview

Once Phase 3 is working:
- Add **Online ASR** (Google/Azure) for comparison
- Implement **confidence-based decision making**
- Add **safety layer** (reject low-confidence commands)
- Compare **offline vs online** performance under noise

---

## File Structure After Phase 3

```
/root/
├── noise_data/              # Generated background noise
│   ├── office_noise.wav
│   ├── street_noise.wav
│   ├── machine_noise.wav
│   └── crowd_noise.wav
├── clean_commands/          # Your recorded commands
│   ├── forward_1.wav
│   ├── forward_2.wav
│   └── ...
├── test_data/              # Mixed noisy samples
│   ├── forward_1_office_snr20db.wav
│   ├── forward_1_office_snr10db.wav
│   ├── test_manifest.json
│   └── mixing_stats.json
└── test_results/           # Test results
    ├── results_TIMESTAMP.csv
    └── results_TIMESTAMP.json
```

---

**Ready to start?** Begin with Step 1 (build noise_simulator package) and work through each step!