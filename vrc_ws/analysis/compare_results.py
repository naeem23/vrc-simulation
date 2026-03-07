#!/usr/bin/env python3
"""
compare_results.py
──────────────────
Compare baseline vs enhanced ASR results and produce:
  - Console summary table
  - results_comparison.json
  - comparison_report.md  (ready to paste into your project report)

Usage
-----
python3 compare_results.py \
    --baseline results_20260218_141308.json \
    --enhanced results_enhanced_TIMESTAMP.json \
    --output-dir /root/enhanced_results
"""

import argparse
import json
import os
from collections import defaultdict
from datetime import datetime


# ─────────────────────────────────────────────────────────────────────────────
# helpers
# ─────────────────────────────────────────────────────────────────────────────

def load(path: str):
    with open(path) as f:
        return json.load(f)


def grouped_accuracy(records, key):
    buckets = defaultdict(list)
    for r in records:
        buckets[r[key]].append(r["is_correct"])
    return {k: sum(v)/len(v) for k, v in buckets.items()}


def avg(records, field):
    vals = [r[field] for r in records if field in r]
    return sum(vals) / len(vals) if vals else 0.0


def fmt_pct(v):
    return f"{v*100:.1f}%"


def delta_str(new_v, old_v, scale=100):
    d = (new_v - old_v) * scale
    sign = "+" if d >= 0 else ""
    return f"{sign}{d:.1f}"


def delta_f(new_v, old_v, scale=100):
    return (new_v - old_v) * scale


# ─────────────────────────────────────────────────────────────────────────────
# main comparison
# ─────────────────────────────────────────────────────────────────────────────

def compare(baseline_path: str, enhanced_path: str, output_dir: str):
    base = load(baseline_path)
    enh  = load(enhanced_path)

    os.makedirs(output_dir, exist_ok=True)

    # ── overall ──────────────────────────────────────────────────────────────
    base_acc  = avg(base, "accuracy")
    enh_acc   = avg(enh,  "accuracy")
    base_wer  = avg(base, "wer")
    enh_wer   = avg(enh,  "wer")
    base_conf = avg(base, "confidence")
    enh_conf  = avg(enh,  "confidence")
    base_lat  = avg(base, "latency_ms")
    enh_lat   = avg(enh,  "latency_ms")

    # ── by SNR ───────────────────────────────────────────────────────────────
    base_snr = grouped_accuracy(base, "snr_db")
    enh_snr  = grouped_accuracy(enh,  "snr_db")
    snr_keys = sorted(set(base_snr) | set(enh_snr))

    # ── by noise type ────────────────────────────────────────────────────────
    base_noise = grouped_accuracy(base, "noise_type")
    enh_noise  = grouped_accuracy(enh,  "noise_type")
    noise_keys = sorted(set(base_noise) | set(enh_noise))

    # ── by command ───────────────────────────────────────────────────────────
    base_cmd = grouped_accuracy(base, "command")
    enh_cmd  = grouped_accuracy(enh,  "command")
    cmd_keys = sorted(set(base_cmd) | set(enh_cmd))

    # ── console report ───────────────────────────────────────────────────────
    print()
    print("=" * 70)
    print("  ASR PERFORMANCE COMPARISON: Baseline vs Noise-Enhanced")
    print("=" * 70)

    W = 18
    print(f"\n{'Metric':<{W}} {'Baseline':>12} {'Enhanced':>12} {'Delta':>10}")
    print("-" * (W + 36))
    print(f"{'Accuracy':<{W}} {fmt_pct(base_acc):>12} {fmt_pct(enh_acc):>12} {delta_str(enh_acc, base_acc):>10} pp")
    print(f"{'WER':<{W}} {fmt_pct(base_wer):>12} {fmt_pct(enh_wer):>12} {delta_str(enh_wer, base_wer):>10} pp")
    print(f"{'Confidence':<{W}} {base_conf:>12.3f} {enh_conf:>12.3f} {(enh_conf - base_conf)*100:>+10.2f} %")
    print(f"{'Latency (ms)':<{W}} {base_lat:>12.1f} {enh_lat:>12.1f} {enh_lat - base_lat:>+10.1f} ms")

    print(f"\n{'SNR Level':<{W}} {'Baseline':>12} {'Enhanced':>12} {'Delta':>10}")
    print("-" * (W + 36))
    for snr in snr_keys:
        b = base_snr.get(snr, 0)
        e = enh_snr.get(snr, 0)
        print(f"  {str(snr)+'dB':<{W-2}} {fmt_pct(b):>12} {fmt_pct(e):>12} {delta_str(e, b):>10} pp")

    print(f"\n{'Noise Type':<{W}} {'Baseline':>12} {'Enhanced':>12} {'Delta':>10}")
    print("-" * (W + 36))
    for n in noise_keys:
        b = base_noise.get(n, 0)
        e = enh_noise.get(n, 0)
        print(f"  {n:<{W-2}} {fmt_pct(b):>12} {fmt_pct(e):>12} {delta_str(e, b):>10} pp")

    print(f"\n{'Command':<{W}} {'Baseline':>12} {'Enhanced':>12} {'Delta':>10}")
    print("-" * (W + 36))
    for c in cmd_keys:
        b = base_cmd.get(c, 0)
        e = enh_cmd.get(c, 0)
        print(f"  {c:<{W-2}} {fmt_pct(b):>12} {fmt_pct(e):>12} {delta_str(e, b):>10} pp")

    print()

    # ── JSON comparison ──────────────────────────────────────────────────────
    comparison = {
        "generated_at": datetime.now().isoformat(),
        "baseline_file": baseline_path,
        "enhanced_file": enhanced_path,
        "overall": {
            "accuracy":   {"baseline": base_acc,  "enhanced": enh_acc,  "delta_pp": (enh_acc - base_acc) * 100},
            "wer":        {"baseline": base_wer,  "enhanced": enh_wer,  "delta_pp": (enh_wer - base_wer) * 100},
            "confidence": {"baseline": base_conf, "enhanced": enh_conf, "delta":    enh_conf - base_conf},
            "latency_ms": {"baseline": base_lat,  "enhanced": enh_lat,  "delta_ms": enh_lat - base_lat},
        },
        "by_snr":      {str(snr): {"baseline": base_snr.get(snr,0), "enhanced": enh_snr.get(snr,0),
                                    "delta_pp": (enh_snr.get(snr,0)-base_snr.get(snr,0))*100}
                        for snr in snr_keys},
        "by_noise":    {n:        {"baseline": base_noise.get(n,0), "enhanced": enh_noise.get(n,0),
                                    "delta_pp": (enh_noise.get(n,0)-base_noise.get(n,0))*100}
                        for n in noise_keys},
        "by_command":  {c:        {"baseline": base_cmd.get(c,0), "enhanced": enh_cmd.get(c,0),
                                    "delta_pp": (enh_cmd.get(c,0)-base_cmd.get(c,0))*100}
                        for c in cmd_keys},
    }

    cmp_path = os.path.join(output_dir, "results_comparison.json")
    with open(cmp_path, "w") as f:
        json.dump(comparison, f, indent=2)
    print(f"✓ Comparison JSON  → {cmp_path}")

    # ── Markdown report ──────────────────────────────────────────────────────
    md_lines = []
    md = md_lines.append

    md("# ASR Performance Report: Noise Reduction Enhancement")
    md(f"\n_Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}_\n")

    md("## 1. Enhancement Pipeline")
    md("""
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
""")

    md("## 2. Overall Results\n")
    md("| Metric | Baseline | Enhanced | Improvement |")
    md("|---|---|---|---|")
    md(f"| **Accuracy** | {fmt_pct(base_acc)} | {fmt_pct(enh_acc)} | **{delta_str(enh_acc, base_acc)} pp** |")
    md(f"| **WER** | {fmt_pct(base_wer)} | {fmt_pct(enh_wer)} | {delta_str(enh_wer, base_wer)} pp |")
    md(f"| **Confidence** | {base_conf:.3f} | {enh_conf:.3f} | {(enh_conf - base_conf)*100:+.2f} % |")
    md(f"| **Latency** | {base_lat:.1f} ms | {enh_lat:.1f} ms | {enh_lat - base_lat:+.1f} ms |")

    md("\n## 3. Accuracy by SNR Level\n")
    md("| SNR | Baseline | Enhanced | Δ |")
    md("|---|---|---|---|")
    for snr in snr_keys:
        b, e = base_snr.get(snr,0), enh_snr.get(snr,0)
        md(f"| {snr} dB | {fmt_pct(b)} | {fmt_pct(e)} | {delta_f(e, b):+.1f} pp |")

    md("\n## 4. Accuracy by Noise Type\n")
    md("| Noise | Baseline | Enhanced | Δ |")
    md("|---|---|---|---|")
    for n in noise_keys:
        b, e = base_noise.get(n,0), enh_noise.get(n,0)
        md(f"| {n.capitalize()} | {fmt_pct(b)} | {fmt_pct(e)} | {delta_f(e, b):+.1f} pp |")

    md("\n## 5. Accuracy by Command\n")
    md("| Command | Baseline | Enhanced | Δ |")
    md("|---|---|---|---|")
    for c in cmd_keys:
        b, e = base_cmd.get(c,0), enh_cmd.get(c,0)
        md(f"| {c.capitalize()} | {fmt_pct(b)} | {fmt_pct(e)} | {delta_f(e, b):+.1f} pp |")

    md("\n## 6. Key Observations\n")
    best_snr  = max(snr_keys,   key=lambda s: (enh_snr.get(s,0)-base_snr.get(s,0)))
    worst_snr = min(snr_keys,   key=lambda s: (enh_snr.get(s,0)-base_snr.get(s,0)))
    best_n    = max(noise_keys, key=lambda n: (enh_noise.get(n,0)-base_noise.get(n,0)))

    d1 = delta_f(enh_snr.get(best_snr,0), base_snr.get(best_snr,0))
    md(f"- Largest SNR gain at **{best_snr} dB** ({d1:+.1f} pp)")
    d2 = delta_f(enh_snr.get(worst_snr,0), base_snr.get(worst_snr,0))
    md(f"- Smallest gain at **{worst_snr} dB** ({d2:+.1f} pp) — possibly limited by ASR ceiling")
    d3 = delta_f(enh_noise.get(best_n,0), base_noise.get(best_n,0))
    md(f"- Best noise-type improvement: **{best_n}** noise ({d3:+.1f} pp)")
    md(f"- Average enhancement processing overhead: **{avg(enh, 'enhance_ms'):.1f} ms** per file")
    md(f"- Overall accuracy improved from **{fmt_pct(base_acc)}** to **{fmt_pct(enh_acc)}**"
       f" (+{(enh_acc-base_acc)*100:.1f} percentage points)")

    md_path = os.path.join(output_dir, "comparison_report.md")
    with open(md_path, "w") as f:
        f.write("\n".join(md_lines))
    print(f"✓ Markdown report  → {md_path}")

    return comparison


def main():
    parser = argparse.ArgumentParser(description="Compare baseline vs enhanced ASR results")
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--enhanced", required=True)
    parser.add_argument("--output-dir", default=".")
    args = parser.parse_args()
    compare(args.baseline, args.enhanced, args.output_dir)


if __name__ == "__main__":
    main()