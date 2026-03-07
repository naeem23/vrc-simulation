# Phase 3 Quick Reference Card

## 🎯 Goal
Test ASR performance under noise at different SNR levels (20dB, 10dB, 0dB, -5dB)

## ⚡ Quick Start (5 minutes)

```bash
# 1. Copy noise_simulator to workspace
# Place in: C:\VRC_Project\vrc_ws\src\noise_simulator\

# 2. Build package
cd /root/vrc_ws
colcon build --packages-select noise_simulator
source install/setup.bash

# 3. Run automated setup
chmod +x /root/setup_phase3.sh
/root/setup_phase3.sh

# 4. Run batch test
ros2 run noise_simulator batch_test_asr \
  --manifest /root/test_data/test_manifest.json \
  --output-dir /root/test_results

# 5. View results
cat /root/test_results/results_*.json | jq '.[] | select(.snr_db == 20)'
```

## 📊 What You'll Get

**Metrics:**
- Word Error Rate (WER)
- Recognition Accuracy
- Confidence Scores
- Recognition Latency

**Grouped by:**
- SNR Level (20, 10, 0, -5 dB)
- Noise Type (office, street, machine, crowd)
- Command Type (forward, left, right, stop, backward)

**Output Files:**
- `results_TIMESTAMP.csv` - Easy to open in Excel
- `results_TIMESTAMP.json` - Easy to parse with Python
- `mixing_stats.json` - SNR verification data

## 🔧 Key Commands

### Generate Noise Only
```bash
ros2 run noise_simulator generate_noise_samples \
  --output-dir /root/noise_data \
  --types office street
```

### Mix Specific Files
```bash
ros2 run noise_simulator mix_audio_with_noise \
  --clean-dir /root/clean_commands \
  --noise-dir /root/noise_data \
  --output-dir /root/test_data \
  --snr-levels 20 10
```

### Test Single File
```bash
# Use audio_file_processor for manual testing
ros2 run voice_control audio_file_processor \
  --audio-folder /root/test_data
```

## 📁 Directory Structure

```
/root/
├── noise_data/          # Background noise (generated)
├── clean_commands/      # Your recordings (YOU provide)
├── test_data/          # Mixed samples (generated)
│   ├── *_snr20db.wav
│   ├── *_snr10db.wav
│   └── test_manifest.json
└── test_results/       # Test results (generated)
    ├── results_*.csv
    └── results_*.json
```

## 🎤 Recording Commands (Windows)

### With Audacity:
1. File → New
2. Edit → Preferences → Quality:
   - Sample rate: 16000 Hz
   - Sample format: 16-bit
3. Record command
4. File → Export → Export as WAV
5. Repeat 3x per command

### Commands to Record:
- "forward" ×3
- "backward" ×3  
- "left" ×3
- "right" ×3
- "stop" ×3

Save as: `forward_1.wav`, `forward_2.wav`, etc.

## 📈 Example Results

```
SUMMARY STATISTICS
==================================================
Total tests: 60
Correct: 52/60 (86.67%)
Average WER: 15.23%
Average Accuracy: 84.77%
Average Latency: 162.4 ms

Performance by SNR:
  SNR 20 dB: 15/15 correct (100.00%)
  SNR 10 dB: 14/15 correct (93.33%)
  SNR 0 dB:  12/15 correct (80.00%)
  SNR -5 dB: 11/15 correct (73.33%)
```

## 🐛 Quick Fixes

### Missing scipy
```bash
pip3 install scipy --break-system-packages
```

### Wrong audio format
```bash
ffmpeg -i input.wav -ar 16000 -ac 1 output.wav
```

### Build errors
```bash
cd /root/vrc_ws
rm -rf build install log
colcon build --packages-select noise_simulator
```

## 📊 Analyze Results (Python)

```python
import pandas as pd
import matplotlib.pyplot as plt

# Load results
df = pd.read_csv('results_TIMESTAMP.csv')

# Plot accuracy vs SNR
df.groupby('snr_db')['accuracy'].mean().plot(marker='o')
plt.xlabel('SNR (dB)')
plt.ylabel('Accuracy')
plt.title('ASR Performance vs Noise Level')
plt.savefig('accuracy_vs_snr.png')
```

## ✅ Checklist

Before moving to Phase 4:

- [ ] Noise samples generated (4 types)
- [ ] Clean commands recorded (5 commands × 3 takes)
- [ ] Test dataset created (mixed audio files)
- [ ] Test manifest generated
- [ ] Batch test completed
- [ ] Results saved (CSV + JSON)
- [ ] Performance analyzed by SNR and noise type
- [ ] Results copied to Windows for visualization

## 🚀 Next Phase

**Phase 4:** Online ASR Integration
- Add Google Cloud Speech API
- Compare offline (Vosk) vs online (Google)
- Measure latency differences
- Analyze accuracy trade-offs

---

**Need help?** Check PHASE3_GUIDE.md for detailed instructions!