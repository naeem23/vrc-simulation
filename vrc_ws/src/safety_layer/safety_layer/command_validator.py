#!/usr/bin/env python3
"""
command_validator.py
────────────────────
ROS 2 Node — Final gate between safety layer and robot.

Subscribes to:
  /safety/validated_commands  (std_msgs/String)  — from safety_monitor
  /safety/repeat_request      (std_msgs/String)  — repeat requests from checker
  /safety/emergency_stop      (std_msgs/String)  — emergency signals

Publishes to:
  /cmd_vel                    (geometry_msgs/Twist)  — robot velocity commands
  /voice/robot_feedback       (std_msgs/String)      — feedback to user UI
  /safety/action_log          (std_msgs/String)      — every executed action

Responsibilities:
  - Maps validated voice commands to geometry_msgs/Twist velocity commands
  - Handles emergency stop signal by publishing zero velocity
  - Provides user feedback (accept / repeat / reject messages)
  - Tracks task completion metrics
"""

import json
import time
from typing import Optional

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

try:
    from geometry_msgs.msg import Twist
    HAS_GEOMETRY = True
except ImportError:
    HAS_GEOMETRY = False

from safety_layer.utils import SafetyEventLogger

# ── Velocity mapping ──────────────────────────────────────────────────────────
# Each command maps to (linear_x, angular_z) in m/s and rad/s
COMMAND_VELOCITIES = {
    "forward":      ( 0.20,  0.00),
    "go forward":   ( 0.20,  0.00),
    "backward":     (-0.20,  0.00),
    "go backward":  (-0.20,  0.00),
    "left":         ( 0.00,  0.50),
    "turn left":    ( 0.00,  0.50),
    "right":        ( 0.00, -0.50),
    "turn right":   ( 0.00, -0.50),
    "stop":         ( 0.00,  0.00),
}

COMMAND_DURATION_SEC = {
    "forward":     0.5,
    "go forward":  0.5,
    "backward":    0.5,
    "go backward": 0.5,
    "left":        0.5,
    "turn left":   0.5,
    "right":       0.5,
    "turn right":  0.5,
    "stop":        0.0,   # instantaneous
}

# User-facing feedback messages
FEEDBACK = {
    "accept":  "✓ Command executed: {command}",
    "repeat":  "⟳ Please repeat your command more clearly.",
    "reject":  "✗ Command rejected ({reason}). Please try again.",
    "estop":   "🛑 Emergency stop! Obstacle detected. Move obstacle to continue.",
    "unknown": "? Unrecognised command. Valid commands: forward, backward, left, right, stop.",
}


class CommandValidator(Node):

    def __init__(self):
        super().__init__("command_validator")

        self.declare_parameter("log_dir",              "/root/safety_logs")
        self.declare_parameter("command_duration_sec", 0.5)
        self.declare_parameter("feedback_enabled",     True)

        self.log_dir          = self.get_parameter("log_dir").value
        self.default_duration = self.get_parameter("command_duration_sec").value
        self.feedback_enabled = self.get_parameter("feedback_enabled").value

        # ── publishers ────────────────────────────────────────────────────
        self.pub_feedback   = self.create_publisher(String, "/voice/robot_feedback", 10)
        self.pub_action_log = self.create_publisher(String, "/safety/action_log",    10)

        if HAS_GEOMETRY:
            self.pub_cmdvel = self.create_publisher(Twist, "/cmd_vel", 10)

        # ── subscribers ───────────────────────────────────────────────────
        self.sub_validated = self.create_subscription(
            String, "/safety/validated_commands", self._on_validated_command, 10
        )
        self.sub_repeat = self.create_subscription(
            String, "/safety/repeat_request", self._on_repeat_request, 10
        )
        self.sub_estop = self.create_subscription(
            String, "/safety/emergency_stop", self._on_emergency_stop, 10
        )
        self.sub_rejected = self.create_subscription(
            String, "/safety/rejected_commands", self._on_rejected_command, 10
        )

        # ── metrics state ─────────────────────────────────────────────────
        self._total_commands:    int = 0
        self._executed_commands: int = 0
        self._rejected_commands: int = 0
        self._repeat_requests:   int = 0
        self._estop_events:      int = 0
        self._session_start:   float = time.time()

        # ── logger ────────────────────────────────────────────────────────
        self.logger_ev = SafetyEventLogger(self.log_dir, session_name="command_validator")

        # ── metrics timer ─────────────────────────────────────────────────
        self.create_timer(30.0, self._log_metrics)

        self.get_logger().info(
            f"CommandValidator started | "
            f"geometry_msgs={'yes' if HAS_GEOMETRY else 'NO (log-only mode)'}"
        )

    # ─────────────────────────────────────────────────────────────────────
    # Validated command → execute
    # ─────────────────────────────────────────────────────────────────────

    def _on_validated_command(self, msg: String):
        self._total_commands += 1

        try:
            data = json.loads(msg.data)
        except json.JSONDecodeError:
            data = {"command": msg.data.strip()}

        command = data.get("command", "").strip().lower()

        if command not in COMMAND_VELOCITIES:
            self.get_logger().warn(f"Unknown command received: '{command}'")
            self._publish_feedback("unknown", command=command)
            return

        # ── send velocity command ─────────────────────────────────────────
        lin, ang = COMMAND_VELOCITIES[command]
        self._send_velocity(lin, ang)

        # Schedule stop after duration (for non-stop commands)
        duration = COMMAND_DURATION_SEC.get(command, self.default_duration)
        if duration > 0:
            self.create_timer(duration, self._stop_robot)

        self._executed_commands += 1
        self._publish_feedback("accept", command=command)

        # ── action log ────────────────────────────────────────────────────
        action_record = {
            "command":     command,
            "linear_vel":  lin,
            "angular_vel": ang,
            "duration_sec": duration,
            "timestamp":   time.time(),
            "confidence":  data.get("confidence", None),
        }
        self.pub_action_log.publish(String(data=json.dumps(action_record)))
        self.get_logger().info(
            f"▶ EXECUTE  '{command}' | lin={lin} ang={ang} dur={duration}s"
        )

    # ─────────────────────────────────────────────────────────────────────
    # Repeat request
    # ─────────────────────────────────────────────────────────────────────

    def _on_repeat_request(self, msg: String):
        self._total_commands += 1
        self._repeat_requests += 1
        self._publish_feedback("repeat")
        self.get_logger().warn("⟳ Repeat request sent to user.")

    # ─────────────────────────────────────────────────────────────────────
    # Rejected command
    # ─────────────────────────────────────────────────────────────────────

    def _on_rejected_command(self, msg: String):
        self._total_commands += 1
        self._rejected_commands += 1

        try:
            data   = json.loads(msg.data)
            reason = data.get("reason", "UNKNOWN")
        except Exception:
            reason = "UNKNOWN"

        self._publish_feedback("reject", reason=reason)

    # ─────────────────────────────────────────────────────────────────────
    # Emergency stop
    # ─────────────────────────────────────────────────────────────────────

    def _on_emergency_stop(self, msg: String):
        self._estop_events += 1
        self._stop_robot()
        self._publish_feedback("estop")
        self.get_logger().error("🛑 Emergency stop executed — robot halted.")

    # ─────────────────────────────────────────────────────────────────────
    # Velocity helpers
    # ─────────────────────────────────────────────────────────────────────

    def _send_velocity(self, linear: float, angular: float):
        if HAS_GEOMETRY:
            twist = Twist()
            twist.linear.x  = linear
            twist.angular.z = angular
            self.pub_cmdvel.publish(twist)
        else:
            self.get_logger().info(
                f"[sim] velocity: linear={linear} angular={angular}"
            )

    def _stop_robot(self):
        self._send_velocity(0.0, 0.0)

    # ─────────────────────────────────────────────────────────────────────
    # Feedback publisher
    # ─────────────────────────────────────────────────────────────────────

    def _publish_feedback(self, key: str, **kwargs):
        if not self.feedback_enabled:
            return
        template = FEEDBACK.get(key, "")
        try:
            message = template.format(**kwargs)
        except KeyError:
            message = template

        payload = json.dumps({"type": key, "message": message})
        self.pub_feedback.publish(String(data=payload))

    # ─────────────────────────────────────────────────────────────────────
    # Periodic metrics
    # ─────────────────────────────────────────────────────────────────────

    def _log_metrics(self):
        if self._total_commands == 0:
            return
        uptime = time.time() - self._session_start
        success_rate = self._executed_commands / self._total_commands * 100
        self.get_logger().info(
            f"── Metrics ──────────────────────────────\n"
            f"  Uptime:        {uptime:.0f}s\n"
            f"  Total:         {self._total_commands}\n"
            f"  Executed:      {self._executed_commands} ({success_rate:.1f}%)\n"
            f"  Repeat req.:   {self._repeat_requests}\n"
            f"  Rejected:      {self._rejected_commands}\n"
            f"  E-stops:       {self._estop_events}\n"
            f"─────────────────────────────────────────"
        )

    def destroy_node(self):
        self.logger_ev.close()
        self._stop_robot()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = CommandValidator()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()