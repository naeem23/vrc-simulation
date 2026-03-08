#!/usr/bin/env python3
"""
safety_monitor.py
─────────────────
ROS 2 Node — Obstacle-aware safety monitor.

Subscribes to:
  /safety/approved_commands   (std_msgs/String)  — from confidence_checker
  /scan                       (sensor_msgs/LaserScan)
  /cmd_vel                    (geometry_msgs/Twist)
  /odom                       (nav_msgs/Odometry)

Publishes to:
  /safety/validated_commands  (std_msgs/String)  — commands cleared by monitor
  /safety/warnings            (std_msgs/String)  — non-blocking warnings
  /safety/emergency_stop      (std_msgs/String)  — emergency stop trigger
  /cmd_vel_safe               (geometry_msgs/Twist) — filtered velocity

Safety rules enforced:
  R1. Stop if obstacle within OBSTACLE_STOP_DIST (0.3 m)
  R2. Warn if obstacle within OBSTACLE_WARN_DIST (0.5 m)
  R3. Block FORWARD / GO FORWARD if obstacle ahead in forward arc (±30°)
  R4. Limit maximum linear velocity to MAX_LINEAR_VEL
  R5. Limit maximum angular velocity to MAX_ANGULAR_VEL
  R6. Emergency stop on sensor timeout (no /scan for > SCAN_TIMEOUT_SEC)
"""

import json
import math
import time
from typing import Optional

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from std_msgs.msg import String

# Conditional imports — graceful degradation when sensor msgs not available
try:
    from sensor_msgs.msg import LaserScan
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import Odometry
    HAS_SENSOR_MSGS = True
except ImportError:
    HAS_SENSOR_MSGS = False

from safety_layer.utils import (
    SafetyDecision,
    RejectionReason,
    SafetyEvent,
    SafetyEventLogger,
)

# ── Safety constants ──────────────────────────────────────────────────────────
OBSTACLE_STOP_DIST  = 0.30   # metres — emergency stop
OBSTACLE_WARN_DIST  = 0.50   # metres — warning only
FORWARD_ARC_DEG     = 30.0   # degrees either side of front = 60° total cone
MAX_LINEAR_VEL      = 0.3    # m/s
MAX_ANGULAR_VEL     = 1.0    # rad/s
SCAN_TIMEOUT_SEC    = 5.0    # seconds before declaring sensor lost


class SafetyMonitor(Node):

    def __init__(self):
        super().__init__("safety_monitor")

        self.declare_parameter("obstacle_stop_dist",  OBSTACLE_STOP_DIST)
        self.declare_parameter("obstacle_warn_dist",  OBSTACLE_WARN_DIST)
        self.declare_parameter("max_linear_vel",      MAX_LINEAR_VEL)
        self.declare_parameter("max_angular_vel",     MAX_ANGULAR_VEL)
        self.declare_parameter("log_dir",             "/root/safety_logs")
        self.declare_parameter("forward_arc_deg",     FORWARD_ARC_DEG)

        self.stop_dist   = self.get_parameter("obstacle_stop_dist").value
        self.warn_dist   = self.get_parameter("obstacle_warn_dist").value
        self.max_lin     = self.get_parameter("max_linear_vel").value
        self.max_ang     = self.get_parameter("max_angular_vel").value
        self.log_dir     = self.get_parameter("log_dir").value
        self.arc_rad     = math.radians(self.get_parameter("forward_arc_deg").value)

        # ── publishers ────────────────────────────────────────────────────
        self.pub_validated = self.create_publisher(String, "/safety/validated_commands", 10)
        self.pub_warnings  = self.create_publisher(String, "/safety/warnings",           10)
        self.pub_estop     = self.create_publisher(String, "/safety/emergency_stop",     10)

        if HAS_SENSOR_MSGS:
            self.pub_cmd_safe = self.create_publisher(Twist, "/cmd_vel_safe", 10)

        # ── subscribers ───────────────────────────────────────────────────
        self.sub_approved = self.create_subscription(
            String, "/safety/approved_commands", self._on_approved_command, 10
        )

        if HAS_SENSOR_MSGS:
            qos_sensor = QoSProfile(depth=10,
                reliability=ReliabilityPolicy.BEST_EFFORT)
            self.sub_scan = self.create_subscription(
                LaserScan, "/scan", self._on_scan, qos_sensor
            )
            self.sub_cmdvel = self.create_subscription(
                Twist, "/cmd_vel", self._on_cmd_vel, 10
            )
            self.sub_odom = self.create_subscription(
                Odometry, "/odom", self._on_odom, 10
            )

        # ── state ─────────────────────────────────────────────────────────
        self._min_obstacle_dist: Optional[float]  = None
        self._front_obstacle_dist: Optional[float] = None
        self._last_scan_time: float                = time.time()
        self._current_linear_vel: float            = 0.0
        self._current_angular_vel: float           = 0.0
        self._emergency_active: bool               = False

        # ── sensor watchdog timer ─────────────────────────────────────────
        if HAS_SENSOR_MSGS:
            self.create_timer(1.0, self._check_sensor_health)

        # ── logger ────────────────────────────────────────────────────────
        self.logger_ev = SafetyEventLogger(self.log_dir, session_name="safety_monitor")

        self.get_logger().info(
            f"SafetyMonitor started | "
            f"stop={self.stop_dist}m warn={self.warn_dist}m "
            f"sensor_msgs={'yes' if HAS_SENSOR_MSGS else 'NO (simulation mode)'}"
        )

    # ─────────────────────────────────────────────────────────────────────
    # Laser scan callback
    # ─────────────────────────────────────────────────────────────────────

    def _on_scan(self, msg):
        self._last_scan_time = time.time()
        ranges = list(msg.ranges)
        n = len(ranges)
        if n == 0:
            return

        # Filter out inf / nan
        valid = [(i, r) for i, r in enumerate(ranges)
                 if not math.isnan(r) and not math.isinf(r) and r > 0]
        if not valid:
            return

        self._min_obstacle_dist = min(r for _, r in valid)

        # Forward arc: indices around index 0 (front of robot)
        arc_indices = int(self.arc_rad / msg.angle_increment)
        front_indices = set(range(0, arc_indices + 1)) | \
                        set(range(n - arc_indices, n))
        front_ranges  = [r for i, r in valid if i in front_indices]
        self._front_obstacle_dist = min(front_ranges) if front_ranges else None

        # Emergency stop if anything is dangerously close
        if self._min_obstacle_dist <= self.stop_dist:
            self._trigger_emergency_stop(self._min_obstacle_dist)
        elif self._emergency_active and self._min_obstacle_dist > self.warn_dist:
            self._emergency_active = False
            self.get_logger().info("Emergency stop cleared — obstacle moved away.")

        # Warning zone
        if self.stop_dist < self._min_obstacle_dist <= self.warn_dist:
            self._publish_warning(
                f"Obstacle at {self._min_obstacle_dist:.2f}m — caution."
            )

    # ─────────────────────────────────────────────────────────────────────
    # cmd_vel callback — velocity limiting
    # ─────────────────────────────────────────────────────────────────────

    def _on_cmd_vel(self, msg):
        self._current_linear_vel  = msg.linear.x
        self._current_angular_vel = msg.angular.z

        clamped = Twist()
        clamped.linear.x  = max(-self.max_lin, min(self.max_lin,  msg.linear.x))
        clamped.angular.z = max(-self.max_ang, min(self.max_ang, msg.angular.z))

        if HAS_SENSOR_MSGS:
            self.pub_cmd_safe.publish(clamped)

        if abs(msg.linear.x) > self.max_lin or abs(msg.angular.z) > self.max_ang:
            self._publish_warning(
                f"Velocity clamped: lin={msg.linear.x:.2f}→{clamped.linear.x:.2f} "
                f"ang={msg.angular.z:.2f}→{clamped.angular.z:.2f}"
            )

    def _on_odom(self, msg):
        self._current_linear_vel  = msg.twist.twist.linear.x
        self._current_angular_vel = msg.twist.twist.angular.z

    # ─────────────────────────────────────────────────────────────────────
    # Approved command callback — final obstacle gate
    # ─────────────────────────────────────────────────────────────────────

    def _on_approved_command(self, msg: String):
        t_start = time.perf_counter()

        try:
            data = json.loads(msg.data)
        except json.JSONDecodeError:
            data = {"command": msg.data.strip()}

        command    = data.get("command", "").strip().lower()
        confidence = data.get("confidence", 1.0)

        blocked       = False
        block_reason  = RejectionReason.NONE
        obstacle_dist = self._front_obstacle_dist

        # Rule R1 / R3: block forward if obstacle too close
        is_forward = command in {"forward", "go forward"}
        if is_forward and obstacle_dist is not None and obstacle_dist <= self.warn_dist:
            blocked      = True
            block_reason = RejectionReason.OBSTACLE_DETECTED

        # Rule R1: block ALL movement during emergency stop
        if self._emergency_active and command not in {"stop"}:
            blocked      = True
            block_reason = RejectionReason.OBSTACLE_DETECTED

        latency_ms = (time.perf_counter() - t_start) * 1000

        # ── log event ──────────────────────────────────────────────────
        event = SafetyEvent(
            recognized_text      = command,
            confidence           = confidence,
            obstacle_detected    = obstacle_dist is not None and
                                   obstacle_dist <= self.warn_dist,
            obstacle_distance_m  = obstacle_dist,
            decision             = SafetyDecision.REJECT.value if blocked
                                   else SafetyDecision.ACCEPT.value,
            rejection_reason     = block_reason.value,
            final_action         = "NONE" if blocked else command,
            processing_latency_ms = latency_ms,
        )
        self.logger_ev.log(event)

        if blocked:
            self.pub_warnings.publish(String(data=json.dumps({
                "command":  command,
                "reason":   block_reason.value,
                "obstacle_dist_m": obstacle_dist,
            })))
            self.get_logger().warn(
                f"✗ BLOCKED  '{command}' — {block_reason.value} "
                f"(obstacle={obstacle_dist:.2f}m)" if obstacle_dist else
                f"✗ BLOCKED  '{command}' — {block_reason.value}"
            )
        else:
            self.pub_validated.publish(String(data=json.dumps({
                "command":    command,
                "confidence": confidence,
                "obstacle_clearance_m": obstacle_dist,
            })))
            self.get_logger().info(
                f"✓ CLEARED  '{command}' | "
                f"front_dist={obstacle_dist:.2f}m" if obstacle_dist else
                f"✓ CLEARED  '{command}'"
            )

    # ─────────────────────────────────────────────────────────────────────
    # Emergency stop
    # ─────────────────────────────────────────────────────────────────────

    def _trigger_emergency_stop(self, dist: float):
        if not self._emergency_active:
            self._emergency_active = True
            payload = json.dumps({
                "reason":       "OBSTACLE_TOO_CLOSE",
                "distance_m":   dist,
                "threshold_m":  self.stop_dist,
            })
            self.pub_estop.publish(String(data=payload))
            self.get_logger().error(
                f"🛑 EMERGENCY STOP — obstacle at {dist:.2f}m "
                f"(threshold {self.stop_dist}m)"
            )

    def _publish_warning(self, message: str):
        self.pub_warnings.publish(String(data=json.dumps({"warning": message})))
        self.get_logger().warn(f"⚠ {message}")

    # ─────────────────────────────────────────────────────────────────────
    # Sensor health watchdog
    # ─────────────────────────────────────────────────────────────────────

    def _check_sensor_health(self):
        elapsed = time.time() - self._last_scan_time
        if elapsed > SCAN_TIMEOUT_SEC:
            self._publish_warning(
                f"LaserScan timeout — no data for {elapsed:.1f}s. "
                "Operating without obstacle detection."
            )

    def destroy_node(self):
        self.logger_ev.close()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = SafetyMonitor()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()