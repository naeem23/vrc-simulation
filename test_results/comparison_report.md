# ASR Performance Report: Noise Reduction Enhancement

_Generated: 2026-02-25 11:50_

## 1. Enhancement Pipeline

The following signal-processing chain was applied to each audio file before
recognition:

| Stage | Method | Purpose |
|---|---|---|
| 1 | **Band-pass filter** (80 Hz – 8 kHz, Butterworth 5th order) | Remove sub-bass rumble and high-freq noise |
| 2 | **Pre-emphasis** (α = 0.97) | Boost high-freq consonants for ASR |
| 3 | **Spectral Subtraction** (α = 2.0, β = 0.01) | Suppress stationary background noise |
| 4 | **Wiener Filter** (adaptive, smoothing = 0.98) | MMSE optimal noise reduction |
| 5 | **De-emphasis** | Restore natural spectral shape |
| 6 | **RMS Normalisation** | Consistent loudness into ASR |

## 2. Overall Results

| Metric | Baseline | Enhanced | Improvement |
|---|---|---|---|
| **Accuracy** | 44.2% | 70.0% | **+25.8 pp** |
| **WER** | 82.9% | 30.0% | -52.9 pp |
| **Confidence** | 0.735 | 0.757 | +2.18 % |
| **Latency** | 288.2 ms | 315.2 ms | +27.1 ms |

## 3. Accuracy by SNR Level

| SNR | Baseline | Enhanced | Δ |
|---|---|---|---|
| -5 dB | 23.3% | 50.0% | +26.7 pp |
| 0 dB | 25.0% | 45.0% | +20.0 pp |
| 10 dB | 50.0% | 90.0% | +40.0 pp |
| 20 dB | 71.7% | 95.0% | +23.3 pp |

## 4. Accuracy by Noise Type

| Noise | Baseline | Enhanced | Δ |
|---|---|---|---|
| Crowd | 46.7% | 65.0% | +18.3 pp |
| Machine | 35.0% | 90.0% | +55.0 pp |
| Office | 51.7% | 60.0% | +8.3 pp |
| Street | 36.7% | 65.0% | +28.3 pp |

## 5. Accuracy by Command

| Command | Baseline | Enhanced | Δ |
|---|---|---|---|
| Backward | 0.0% | 68.8% | +68.8 pp |
| Forward | 18.8% | 81.2% | +62.5 pp |
| Left | 47.9% | 68.8% | +20.8 pp |
| Right | 100.0% | 62.5% | -37.5 pp |
| Stop | 45.8% | 68.8% | +22.9 pp |

## 6. Key Observations

- Largest SNR gain at **10 dB** (+40.0 pp)
- Smallest gain at **0 dB** (+20.0 pp) — possibly limited by ASR ceiling
- Best noise-type improvement: **machine** noise (+55.0 pp)
- Average enhancement processing overhead: **58.7 ms** per file
- Overall accuracy improved from **44.2%** to **70.0%** (+25.8 percentage points)