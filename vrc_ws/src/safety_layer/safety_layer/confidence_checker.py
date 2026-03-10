#!/usr/bin/env python3
"""
confidence_checker.py
─────────────────────
ROS 2 Node — Heart of the Phase 5 safety layer.

Subscribes to:
  /voice/raw_result   (std_msgs/String, JSON payload with text + confidence)

Publishes to:
  /safety/approved_commands   (std_msgs/String)  — ACCEPT decisions
  /safety/repeat_request      (std_msgs/String)  — REQUEST_REPEAT decisions
  /safety/rejected_commands   (std_msgs/String)  — REJECT decisions
  /safety/decision            (std_msgs/String)  — every decision as JSON

Parameters:
  confidence_threshold_high   (float, default 0.85)
  confidence_threshold_low    (float, default 0.60)
  enable_repeat_request       (bool,  default True)
  log_dir                     (str,   default /root/safety_logs)
  rapid_change_window_sec     (float, default 1.5)

Input message format on /voice/raw_result (JSON string):
  {
    "text":        "forward",
    "confidence":  0.92,
    "snr_db":      10,          # optional — from noise simulator
    "audio_file":  "...",       # optional — for evaluation
    "ground_truth":"forward"    # optional — for evaluation
  }
"""

import json
import time

import rclpy
from rclpy.node import Node
from rclpy.parameter import Parameter
from std_msgs.msg import String

from safety_layer.utils import (
    VALID_COMMANDS,
    OPPOSITE_PAIRS,
    WAYPOINT_COMMANDS,
    SafetyDecision,
    RejectionReason,
    SafetyEvent,
    SafetyEventLogger,
    compute_dynamic_threshold,
)


class ConfidenceChecker(Node):

    def __init__(self):
        super().__init__("confidence_checker")

        # ── parameters ────────────────────────────────────────────────────
        self.declare_parameter("confidence_threshold_high",  0.85)
        self.declare_parameter("confidence_threshold_low",   0.60)
        self.declare_parameter("enable_repeat_request",      True)
        self.declare_parameter("log_dir",                    "/root/safety_logs")
        self.declare_parameter("rapid_change_window_sec",    1.5)

        self.base_high   = self.get_parameter("confidence_threshold_high").value
        self.base_low    = self.get_parameter("confidence_threshold_low").value
        self.enable_repeat = self.get_parameter("enable_repeat_request").value
        self.log_dir     = self.get_parameter("log_dir").value
        self.rapid_window = self.get_parameter("rapid_change_window_sec").value

        # ── publishers ────────────────────────────────────────────────────
        self.pub_approved = self.create_publisher(String, "/safety/approved_commands", 10)
        self.pub_repeat   = self.create_publisher(String, "/safety/repeat_request",    10)
        self.pub_rejected = self.create_publisher(String, "/safety/rejected_commands", 10)
        self.pub_decision = self.create_publisher(String, "/safety/decision",          10)

        # ── subscriber ────────────────────────────────────────────────────
        self.sub = self.create_subscription(
            String, "/voice/raw_result", self._on_voice_result, 10
        )

        # ── state ─────────────────────────────────────────────────────────
        self._last_command:     str   = ""
        self._last_command_time: float = 0.0

        # ── logger ────────────────────────────────────────────────────────
        self.logger = SafetyEventLogger(self.log_dir, session_name="confidence_checker")

        self.get_logger().info(
            f"ConfidenceChecker started | "
            f"high={self.base_high} low={self.base_low} "
            f"repeat_mode={self.enable_repeat}"
        )

    # ─────────────────────────────────────────────────────────────────────
    # Main callback
    # ─────────────────────────────────────────────────────────────────────

    def _on_voice_result(self, msg: String):
        t_start = time.perf_counter()

        # ── parse input ───────────────────────────────────────────────────
        try:
            data = json.loads(msg.data)
        except json.JSONDecodeError:
            # Plain text fallback (no confidence info)
            data = {"text": msg.data.strip(), "confidence": 0.0}

        text         = data.get("text", "").strip().lower()
        confidence   = float(data.get("confidence", 0.0))
        snr_db       = data.get("snr_db", None)       # may be None
        audio_file   = data.get("audio_file", None)
        ground_truth = data.get("ground_truth", None)
        snr_nominal  = data.get("snr_db_nominal", None)

        # ── compute SNR-aware thresholds ──────────────────────────────────
        high_thresh, low_thresh = compute_dynamic_threshold(
            self.base_high, self.base_low, snr_db
        )

        # ── validate command vocabulary ───────────────────────────────────
        if text not in VALID_COMMANDS and text != "":
            decision        = SafetyDecision.REJECT
            rejection_reason = RejectionReason.UNKNOWN_COMMAND
        # ── confidence gating ─────────────────────────────────────────────
        elif confidence >= high_thresh:
            decision         = SafetyDecision.ACCEPT
            rejection_reason = RejectionReason.NONE
        elif confidence >= low_thresh and self.enable_repeat:
            decision         = SafetyDecision.REQUEST_REPEAT
            rejection_reason = RejectionReason.CONFIDENCE_UNCERTAIN
        else:
            decision         = SafetyDecision.REJECT
            rejection_reason = RejectionReason.CONFIDENCE_TOO_LOW

        # ── rapid direction change check (even for high-confidence) ───────
        # Waypoint commands are intentional long routes — skip this check for them.
        now = time.time()
        rapid_change = False
        if decision == SafetyDecision.ACCEPT and text and text not in WAYPOINT_COMMANDS:
            if self._is_opposite(text, self._last_command):
                elapsed = now - self._last_command_time
                if elapsed < self.rapid_window:
                    decision         = SafetyDecision.REJECT
                    rejection_reason = RejectionReason.RAPID_DIRECTION_CHANGE
                    rapid_change     = True

        # ── build event ───────────────────────────────────────────────────
        latency_ms = (time.perf_counter() - t_start) * 1000
        event = SafetyEvent(
            recognized_text      = text,
            confidence           = confidence,
            ground_truth         = ground_truth,
            audio_file           = audio_file,
            snr_db_nominal       = snr_nominal,
            snr_db_estimated     = snr_db,
            base_threshold_high  = self.base_high,
            base_threshold_low   = self.base_low,
            applied_threshold_high = high_thresh,
            applied_threshold_low  = low_thresh,
            obstacle_detected    = False,       # set by safety_monitor, not here
            rapid_direction_change = rapid_change,
            previous_command     = self._last_command,
            decision             = decision.value,
            rejection_reason     = rejection_reason.value,
            final_action         = text if decision == SafetyDecision.ACCEPT else "NONE",
            processing_latency_ms = latency_ms,
        )
        self.logger.log(event)

        # ── publish decision ──────────────────────────────────────────────
        decision_payload = json.dumps(event.to_dict())
        self.pub_decision.publish(String(data=decision_payload))

        if decision == SafetyDecision.ACCEPT:
            self.pub_approved.publish(String(data=json.dumps({
                "command": text, "confidence": confidence,
                "threshold_used": high_thresh
            })))
            self._last_command      = text
            self._last_command_time = now
            self.get_logger().info(
                f"✓ ACCEPT   '{text}' | conf={confidence:.3f} >= {high_thresh:.3f}"
            )

        elif decision == SafetyDecision.REQUEST_REPEAT:
            self.pub_repeat.publish(String(data=json.dumps({
                "command": text, "confidence": confidence,
                "message": "Please repeat your command clearly."
            })))
            self.get_logger().warn(
                f"⟳ REPEAT   '{text}' | conf={confidence:.3f} "
                f"in [{low_thresh:.3f}, {high_thresh:.3f})"
            )

        else:
            self.pub_rejected.publish(String(data=json.dumps({
                "command": text, "confidence": confidence,
                "reason":  rejection_reason.value
            })))
            self.get_logger().warn(
                f"✗ REJECT   '{text}' | conf={confidence:.3f} | "
                f"reason={rejection_reason.value}"
            )

    # ─────────────────────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────────────────────

    def _is_opposite(self, cmd_a: str, cmd_b: str) -> bool:
        if not cmd_a or not cmd_b:
            return False
        for set_a, set_b in OPPOSITE_PAIRS:
            if (cmd_a in set_a and cmd_b in set_b) or \
               (cmd_a in set_b and cmd_b in set_a):
                return True
        return False

    def destroy_node(self):
        self.logger.close()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = ConfidenceChecker()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()