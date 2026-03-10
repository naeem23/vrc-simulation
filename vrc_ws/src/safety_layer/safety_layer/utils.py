"""
safety_layer/utils.py
─────────────────────
Shared data classes, enums, constants, and SNR-aware threshold logic.
Used by confidence_checker, safety_monitor, and command_validator.
"""

from __future__ import annotations

import json
import math
import os
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import Optional


# ─────────────────────────────────────────────────────────────────────────────
# Enums
# ─────────────────────────────────────────────────────────────────────────────

class SafetyDecision(Enum):
    """Three-state safety decision."""
    ACCEPT         = "ACCEPT"          # confidence high + no hazard → execute
    REQUEST_REPEAT = "REQUEST_REPEAT"  # confidence medium → ask user to repeat
    REJECT         = "REJECT"          # confidence too low OR hazard → block


class RejectionReason(Enum):
    """Why a command was rejected or held."""
    CONFIDENCE_TOO_LOW   = "CONFIDENCE_TOO_LOW"
    CONFIDENCE_UNCERTAIN = "CONFIDENCE_UNCERTAIN"   # → REQUEST_REPEAT
    OBSTACLE_DETECTED    = "OBSTACLE_DETECTED"
    RAPID_DIRECTION_CHANGE = "RAPID_DIRECTION_CHANGE"
    VELOCITY_LIMIT       = "VELOCITY_LIMIT"
    UNKNOWN_COMMAND      = "UNKNOWN_COMMAND"
    NONE                 = "NONE"


# ─────────────────────────────────────────────────────────────────────────────
# Valid commands vocabulary
# ─────────────────────────────────────────────────────────────────────────────

VALID_COMMANDS = {"forward", "backward", "left", "right", "stop",
                  "turn left", "turn right", "go forward", "go backward",
                  # ── waypoint / named-destination commands ──────────────────
                  "turn around",
                  "go to kitchen", "go to room", "go to door",
                  "go to table", "go to charging station"}

DIRECTION_COMMANDS = {"forward", "backward", "go forward", "go backward"}
TURN_COMMANDS      = {"left", "right", "turn left", "turn right",
                      "turn around"}
STOP_COMMANDS      = {"stop"}

# Waypoint commands — handled as multi-step Twist sequences in command_validator
WAYPOINT_COMMANDS  = {"go to kitchen", "go to room", "go to door",
                      "go to table", "go to charging station"}

# Commands considered "opposite" — rapid switch is suspicious
OPPOSITE_PAIRS = [
    ({"forward", "go forward"}, {"backward", "go backward"}),
    ({"left", "turn left"},     {"right", "turn right"}),
]


# ─────────────────────────────────────────────────────────────────────────────
# SNR-aware dynamic threshold
# ─────────────────────────────────────────────────────────────────────────────

def compute_dynamic_threshold(
    base_high: float,
    base_low: float,
    estimated_snr_db: Optional[float],
) -> tuple[float, float]:
    """
    Return (high_threshold, low_threshold) adjusted for estimated SNR.

    Logic (derived from Phase 3 results):
      - At SNR >= 20 dB  → relax thresholds slightly (clean audio, ASR reliable)
      - At SNR 10 dB     → use base thresholds
      - At SNR 0 dB      → tighten thresholds (noisy, higher false-accept risk)
      - At SNR -5 dB     → near-maximum thresholds (reject almost everything)
      - Unknown SNR      → use base thresholds (safe default)

    Correction formula:
      correction = clip( (10 - snr_db) * 0.01 , -0.05 , +0.15 )
      high_threshold = clip( base_high + correction , 0.70 , 1.00 )
      low_threshold  = clip( base_low  + correction , 0.50 , 0.98 )
    """
    if estimated_snr_db is None:
        return base_high, base_low

    correction = (10.0 - estimated_snr_db) * 0.01
    correction = max(-0.05, min(0.15, correction))

    high = max(0.70, min(1.00, base_high + correction))
    low  = max(0.50, min(0.98, base_low  + correction))
    return round(high, 3), round(low, 3)


# ─────────────────────────────────────────────────────────────────────────────
# Safety event data class (structured log schema)
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class SafetyEvent:
    """
    One entry in the safety event log.
    Schema is fixed so Week 3 evaluation scripts can parse it reliably.
    """
    # --- recognition info ---
    recognized_text:    str
    confidence:         float
    ground_truth:       Optional[str]   = None
    audio_file:         Optional[str]   = None
    snr_db_nominal:     Optional[int]   = None      # from test manifest
    snr_db_estimated:   Optional[float] = None      # computed at runtime

    # --- threshold info ---
    base_threshold_high: float          = 0.85
    base_threshold_low:  float          = 0.60
    applied_threshold_high: float       = 0.85
    applied_threshold_low:  float       = 0.60

    # --- obstacle info ---
    obstacle_detected:    bool          = False
    obstacle_distance_m:  Optional[float] = None

    # --- command history ---
    rapid_direction_change: bool        = False
    previous_command:       Optional[str] = None

    # --- decision ---
    decision:          str              = SafetyDecision.REJECT.value
    rejection_reason:  str              = RejectionReason.NONE.value
    final_action:      str              = "NONE"

    # --- correctness (filled during evaluation) ---
    was_correct_rejection:  Optional[bool] = None   # True if GT ≠ recognized
    was_false_positive:     Optional[bool] = None   # True if GT == recognized but rejected

    # --- timing ---
    timestamp:          str             = field(default_factory=lambda: datetime.now().isoformat())
    processing_latency_ms: float        = 0.0

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def fill_correctness(self):
        """Compute correctness fields from ground_truth vs recognized_text."""
        if self.ground_truth is None:
            return
        gt  = self.ground_truth.strip().lower()
        rec = self.recognized_text.strip().lower()
        correct_recognition = (gt == rec)

        if self.decision == SafetyDecision.REJECT.value or \
           self.decision == SafetyDecision.REQUEST_REPEAT.value:
            self.was_correct_rejection = not correct_recognition
            self.was_false_positive    = correct_recognition
        else:
            self.was_correct_rejection = False
            self.was_false_positive    = False


# ─────────────────────────────────────────────────────────────────────────────
# Safety event logger
# ─────────────────────────────────────────────────────────────────────────────

class SafetyEventLogger:
    """
    Appends SafetyEvent records to a JSON-lines file and maintains
    an in-memory buffer for real-time statistics.
    """

    def __init__(self, log_dir: str, session_name: Optional[str] = None):
        os.makedirs(log_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        name = session_name or f"safety_events_{ts}"
        self.log_path  = os.path.join(log_dir, f"{name}.jsonl")
        self.json_path = os.path.join(log_dir, f"{name}_summary.json")
        self._events: list[SafetyEvent] = []
        self._file = open(self.log_path, "a")

    def log(self, event: SafetyEvent):
        event.fill_correctness()
        self._events.append(event)
        self._file.write(event.to_json().replace("\n", " ") + "\n")
        self._file.flush()

    def summary(self) -> dict:
        if not self._events:
            return {}
        total   = len(self._events)
        accepted = sum(1 for e in self._events if e.decision == SafetyDecision.ACCEPT.value)
        repeated = sum(1 for e in self._events if e.decision == SafetyDecision.REQUEST_REPEAT.value)
        rejected = sum(1 for e in self._events if e.decision == SafetyDecision.REJECT.value)
        fp       = sum(1 for e in self._events if e.was_false_positive)
        cr       = sum(1 for e in self._events if e.was_correct_rejection)
        obs_rej  = sum(1 for e in self._events if e.obstacle_detected and
                       e.decision != SafetyDecision.ACCEPT.value)
        avg_lat  = sum(e.processing_latency_ms for e in self._events) / total

        return {
            "total_commands":      total,
            "accepted":            accepted,
            "request_repeat":      repeated,
            "rejected":            rejected,
            "accept_rate":         round(accepted / total, 3),
            "false_positives":     fp,
            "correct_rejections":  cr,
            "obstacle_rejections": obs_rej,
            "avg_latency_ms":      round(avg_lat, 2),
        }

    def save_summary(self):
        s = self.summary()
        with open(self.json_path, "w") as f:
            json.dump(s, f, indent=2)

    def close(self):
        self.save_summary()
        self._file.close()