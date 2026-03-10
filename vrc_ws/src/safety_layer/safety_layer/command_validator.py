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
import math
import threading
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
    "turn around":  ( 0.00,  0.50),   # spins ~180 °; duration handled below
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
    # "turn around" duration is computed in the waypoint table below
}

# ── Waypoint sequences ────────────────────────────────────────────────────────
# Each waypoint is a list of (linear_x m/s, angular_z rad/s, duration_sec).
# Steps execute sequentially; a (0, 0, 0) stop is appended automatically.
#
# World layout assumed (TurtleBot3 house / simple_room):
#   Robot starts at (0, 0) facing +X.
#   Kitchen  ≈ 2 m ahead, then 1 m left
#   Room     ≈ 3 m ahead
#   Door     ≈ 1 m ahead, then 90 ° right, 1 m ahead
#   Table    ≈ 1.5 m ahead, 45 ° left, 1 m ahead
#   Charging ≈ turn around, 2 m back (back-right corner)
#
# Tune the durations to match your Gazebo world.
# Speed: 0.20 m/s → 1 m ≈ 5 s
#        0.50 rad/s → 90 ° ≈ π/(2×0.50) ≈ 3.14 s
_FWD  = 0.20   # m/s
_ANG  = 0.50   # rad/s — positive = left / CCW
_90L  = math.pi / (2 * _ANG)   # ≈ 3.14 s  → 90 ° left
_90R  = _90L                    # same magnitude, angular sign flipped
_180  = math.pi / _ANG          # ≈ 6.28 s  → 180 °

WAYPOINT_SEQUENCES: dict[str, list[tuple[float, float, float]]] = {
    # ── go to kitchen ─────────────────────────────────────────────────────────
    # forward 2 m  →  turn left 90 °  →  forward 1 m  →  stop
    "go to kitchen": [
        ( _FWD,   0.0,   10.0),   # 2 m forward  (5 s/m × 2 m)
        ( 0.0,   _ANG,   _90L),   # 90 ° left
        ( _FWD,   0.0,    5.0),   # 1 m forward
    ],

    # ── go to room ────────────────────────────────────────────────────────────
    # forward 3 m straight ahead
    "go to room": [
        ( _FWD,   0.0,   15.0),   # 3 m forward
    ],

    # ── go to door ────────────────────────────────────────────────────────────
    # forward 1 m  →  turn right 90 °  →  forward 1 m  →  stop
    "go to door": [
        ( _FWD,   0.0,    5.0),   # 1 m forward
        ( 0.0,  -_ANG,   _90R),   # 90 ° right
        ( _FWD,   0.0,    5.0),   # 1 m forward
    ],

    # ── go to table ───────────────────────────────────────────────────────────
    # forward 1.5 m  →  turn left 45 °  →  forward 1 m
    "go to table": [
        ( _FWD,   0.0,    7.5),   # 1.5 m forward
        ( 0.0,   _ANG,   _90L / 2.0),   # 45 ° left
        ( _FWD,   0.0,    5.0),   # 1 m forward
    ],

    # ── go to charging station ────────────────────────────────────────────────
    # turn around 180 °  →  forward 2 m  →  stop
    "go to charging station": [
        ( 0.0,   _ANG,   _180),   # 180 ° spin
        ( _FWD,   0.0,   10.0),   # 2 m forward
    ],

    # ── turn around ───────────────────────────────────────────────────────────
    # 180 ° spin in place
    "turn around": [
        ( 0.0,   _ANG,   _180),
    ],
}

# User-facing feedback messages
FEEDBACK = {
    "accept":    "✓ Command executed: {command}",
    "waypoint":  "🗺 Navigating to {destination} — executing route.",
    "repeat":    "⟳ Please repeat your command more clearly.",
    "reject":    "✗ Command rejected ({reason}). Please try again.",
    "estop":     "🛑 Emergency stop! Obstacle detected. Move obstacle to continue.",
    "unknown":   "? Unrecognised command. Valid commands: forward, backward, left, right, stop, "
                 "turn left, turn right, turn around, go to kitchen, go to room, go to door, "
                 "go to table, go to charging station.",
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
        self._waypoint_runs:     int = 0
        self._session_start:   float = time.time()

        # ── waypoint execution state ──────────────────────────────────────
        self._waypoint_active:  bool = False
        self._waypoint_thread: threading.Thread | None = None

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

        # ── waypoint command branch ───────────────────────────────────────
        if command in WAYPOINT_SEQUENCES:
            self._execute_waypoint(command, data)
            return

        # ── simple single-step command branch ─────────────────────────────
        if command not in COMMAND_VELOCITIES:
            self.get_logger().warn(f"Unknown command received: '{command}'")
            self._publish_feedback("unknown", command=command)
            return

        # Interrupt any running waypoint if a simple command arrives
        self._abort_waypoint()

        lin, ang = COMMAND_VELOCITIES[command]
        self._send_velocity(lin, ang)

        duration = COMMAND_DURATION_SEC.get(command, self.default_duration)
        if duration > 0:
            self.create_timer(duration, self._stop_robot)

        self._executed_commands += 1
        self._publish_feedback("accept", command=command)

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
    # Waypoint execution
    # ─────────────────────────────────────────────────────────────────────

    def _execute_waypoint(self, command: str, data: dict):
        """Kick off the waypoint Twist sequence in a background thread."""
        if self._waypoint_active:
            self.get_logger().warn(
                f"⚠ Waypoint already running — ignoring '{command}'. "
                "Say 'stop' first to interrupt."
            )
            return

        self._waypoint_runs += 1
        self._executed_commands += 1
        destination = command.replace("go to ", "").replace("turn ", "").strip()
        self._publish_feedback("waypoint", destination=destination)

        action_record = {
            "command":     command,
            "type":        "waypoint",
            "timestamp":   time.time(),
            "confidence":  data.get("confidence", None),
        }
        self.pub_action_log.publish(String(data=json.dumps(action_record)))
        self.get_logger().info(f"🗺 WAYPOINT '{command}' — starting route")

        self._waypoint_active = True
        self._waypoint_thread = threading.Thread(
            target=self._run_waypoint_sequence,
            args=(command, WAYPOINT_SEQUENCES[command]),
            daemon=True,
        )
        self._waypoint_thread.start()

    def _run_waypoint_sequence(
        self, command: str, steps: list[tuple[float, float, float]]
    ):
        """Execute each (lin, ang, duration) step in order, then stop."""
        try:
            for step_idx, (lin, ang, dur) in enumerate(steps):
                if not self._waypoint_active:
                    break   # aborted by estop or 'stop' command
                self.get_logger().info(
                    f"  └─ step {step_idx + 1}/{len(steps)}: "
                    f"lin={lin:.2f} ang={ang:.2f} dur={dur:.2f}s"
                )
                self._send_velocity(lin, ang)
                time.sleep(dur)
        finally:
            self._stop_robot()
            self._waypoint_active = False
            self.get_logger().info(f"🏁 WAYPOINT '{command}' — route complete")

    def _abort_waypoint(self):
        """Signal the running waypoint thread to stop and wait briefly."""
        if self._waypoint_active:
            self._waypoint_active = False
            self._stop_robot()
            self.get_logger().warn("⛔ Waypoint route aborted by new command.")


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
        self._abort_waypoint()   # cancel route if one is running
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
            f"  Waypoints:     {self._waypoint_runs}\n"
            f"  Repeat req.:   {self._repeat_requests}\n"
            f"  Rejected:      {self._rejected_commands}\n"
            f"  E-stops:       {self._estop_events}\n"
            f"─────────────────────────────────────────"
        )

    def destroy_node(self):
        self.logger_ev.close()
        self._abort_waypoint()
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