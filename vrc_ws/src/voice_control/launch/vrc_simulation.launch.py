"""
vrc_simulation.launch.py
─────────────────────────
Unified launch file for the full VRC simulation pipeline.

Starts all nodes in this order:
  1. vrc_simulation_driver  (bridge: WAV → ASR → /voice/raw_result)
  2. confidence_checker     (safety layer node 1: confidence gating)
  3. safety_monitor         (safety layer node 2: obstacle detection)
  4. command_validator      (safety layer node 3: /cmd_vel publisher)

Usage examples:
  # Full pipeline (enhancement + safety):
  ros2 launch voice_control vrc_simulation.launch.py

  # Baseline mode (no enhancement, no safety layer, direct /cmd_vel):
  ros2 launch voice_control vrc_simulation.launch.py mode:=baseline

  # Enhanced only (enhancement, but still through safety layer):
  ros2 launch voice_control vrc_simulation.launch.py mode:=enhanced enable_enhancement:=true

  # Custom data directory and slower delay:
  ros2 launch voice_control vrc_simulation.launch.py \\
      test_data_dir:=/root/my_data delay_between_cmds:=5.0

  # Loop forever:
  ros2 launch voice_control vrc_simulation.launch.py loop:=true

Author: VRC Group 2
Date: March 2026
"""

from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    LogInfo,
    TimerAction,
    GroupAction,
)
from launch.conditions import IfCondition, UnlessCondition
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch.substitutions import TextSubstitution
import os
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():

    # ── Safety layer config file ──────────────────────────────────────────
    safety_layer_share = get_package_share_directory("safety_layer")
    safety_params_file = os.path.join(
        safety_layer_share, "config", "safety_params.yaml"
    )

    # ── Declare launch arguments ──────────────────────────────────────────
    args = [
        DeclareLaunchArgument(
            "test_data_dir",
            default_value="/root/vrc_ws/data/test_data",
            description="Directory containing noisy WAV test files."
        ),
        DeclareLaunchArgument(
            "manifest_file",
            default_value="",
            description="Optional JSON manifest file from batch_test_asr. "
                        "If set, only the files listed in the manifest are processed."
        ),
        DeclareLaunchArgument(
            "model_path",
            default_value="/root/vosk-models/vosk-model-small-en-us-0.15",
            description="Absolute path to the Vosk model directory."
        ),
        DeclareLaunchArgument(
            "delay_between_cmds",
            default_value="3.0",
            description="Seconds to wait between processing consecutive WAV files."
        ),
        DeclareLaunchArgument(
            "enable_enhancement",
            default_value="true",
            description="Apply audio_enhancer (noise reduction) before Vosk ASR. "
                        "Set to false for pure baseline (no enhancement)."
        ),
        DeclareLaunchArgument(
            "mode",
            default_value="full",
            description="Pipeline mode: "
                        "'full' (enhancement + safety layer), "
                        "'enhanced' (enhancement only, safety layer still active), "
                        "'baseline' (no enhancement, direct /cmd_vel, safety layer NOT started)."
        ),
        DeclareLaunchArgument(
            "loop",
            default_value="false",
            description="If true, loop through WAV files indefinitely."
        ),
        DeclareLaunchArgument(
            "file_pattern",
            default_value="*.wav",
            description="Glob pattern to filter WAV files in test_data_dir."
        ),
        DeclareLaunchArgument(
            "log_dir",
            default_value="/root/vrc_ws/data/safety_logs",
            description="Directory where safety layer decision logs are written."
        ),
        DeclareLaunchArgument(
            "enhanced_output_dir",
            default_value="/root/vrc_ws/data/enhanced_data",
            description="Directory where enhanced (noise-reduced) WAV files are saved."
        ),
        DeclareLaunchArgument(
            "save_enhanced",
            default_value="true",
            description="If true, save enhanced WAV files to enhanced_output_dir."
        ),
        DeclareLaunchArgument(
            "confidence_threshold_high",
            default_value="0.70",
            description="High confidence threshold for safety layer ACCEPT decision."
        ),
        DeclareLaunchArgument(
            "confidence_threshold_low",
            default_value="0.45",
            description="Low confidence threshold for safety layer REQUEST_REPEAT decision."
        ),
    ]

    # ── Convenience substitutions ─────────────────────────────────────────
    mode                   = LaunchConfiguration("mode")
    test_data_dir          = LaunchConfiguration("test_data_dir")
    manifest_file          = LaunchConfiguration("manifest_file")
    model_path             = LaunchConfiguration("model_path")
    delay_between_cmds     = LaunchConfiguration("delay_between_cmds")
    enable_enhancement     = LaunchConfiguration("enable_enhancement")
    loop                   = LaunchConfiguration("loop")
    file_pattern           = LaunchConfiguration("file_pattern")
    log_dir                = LaunchConfiguration("log_dir")
    enhanced_output_dir    = LaunchConfiguration("enhanced_output_dir")
    save_enhanced          = LaunchConfiguration("save_enhanced")
    conf_high              = LaunchConfiguration("confidence_threshold_high")
    conf_low               = LaunchConfiguration("confidence_threshold_low")

    # Is mode NOT baseline? Used to conditionally start safety layer nodes.
    is_not_baseline = PythonExpression(["'", mode, "' != 'baseline'"])

    # ─────────────────────────────────────────────────────────────────────
    # Node 1 — VRC Simulation Driver (BRIDGE — always runs)
    # ─────────────────────────────────────────────────────────────────────
    driver_node = Node(
        package="voice_control",
        executable="vrc_simulation_driver",
        name="vrc_simulation_driver",
        output="screen",
        parameters=[{
            "test_data_dir":        ParameterValue(test_data_dir,       value_type=str),
            "manifest_file":        ParameterValue(manifest_file,       value_type=str),
            "model_path":           ParameterValue(model_path,          value_type=str),
            "delay_between_cmds":   ParameterValue(delay_between_cmds,  value_type=float),
            "enable_enhancement":   ParameterValue(enable_enhancement,  value_type=bool),
            "mode":                 ParameterValue(mode,                value_type=str),
            "loop":                 ParameterValue(loop,                value_type=bool),
            "file_pattern":         ParameterValue(file_pattern,        value_type=str),
            "enhanced_output_dir":  ParameterValue(enhanced_output_dir, value_type=str),
            "save_enhanced":        ParameterValue(save_enhanced,       value_type=bool),
        }],
    )

    # ─────────────────────────────────────────────────────────────────────
    # Node 2 — Confidence Checker  (safety layer — skipped in baseline)
    # ─────────────────────────────────────────────────────────────────────
    confidence_checker_node = Node(
        package="safety_layer",
        executable="confidence_checker",
        name="confidence_checker",
        output="screen",
        condition=IfCondition(is_not_baseline),
        parameters=[
            safety_params_file,
            {
                "confidence_threshold_high": ParameterValue(conf_high, value_type=float),
                "confidence_threshold_low":  ParameterValue(conf_low,  value_type=float),
                "log_dir":                   ParameterValue(log_dir,   value_type=str),
            },
        ],
    )

    # ─────────────────────────────────────────────────────────────────────
    # Node 3 — Safety Monitor  (safety layer — skipped in baseline)
    # ─────────────────────────────────────────────────────────────────────
    safety_monitor_node = Node(
        package="safety_layer",
        executable="safety_monitor",
        name="safety_monitor",
        output="screen",
        condition=IfCondition(is_not_baseline),
        parameters=[
            safety_params_file,
            {"log_dir": ParameterValue(log_dir, value_type=str)},
        ],
    )

    # ─────────────────────────────────────────────────────────────────────
    # Node 4 — Command Validator  (safety layer — skipped in baseline)
    # Delayed 1 second to ensure confidence_checker and safety_monitor
    # are fully subscribed before commands start arriving.
    # ─────────────────────────────────────────────────────────────────────
    command_validator_node = TimerAction(
        period=1.0,
        actions=[
            Node(
                package="safety_layer",
                executable="command_validator",
                name="command_validator",
                output="screen",
                condition=IfCondition(is_not_baseline),
                parameters=[
                    safety_params_file,
                    {"log_dir": ParameterValue(log_dir, value_type=str)},
                ],
            )
        ],
    )

    # ─────────────────────────────────────────────────────────────────────
    # Startup log message
    # ─────────────────────────────────────────────────────────────────────
    startup_log = LogInfo(
        msg=[
            "\n",
            "══════════════════════════════════════════════════\n",
            "  VRC Safety-Aware Voice Navigation — Simulation\n",
            "══════════════════════════════════════════════════\n",
            "  Mode:         ", mode, "\n",
            "  Test data:    ", test_data_dir, "\n",
            "  Enhancement:  ", enable_enhancement, "\n",
            "  Conf high:    ", conf_high, "\n",
            "  Conf low:     ", conf_low, "\n",
            "  Delay:        ", delay_between_cmds, "s\n",
            "══════════════════════════════════════════════════\n",
            "  Topics to monitor:\n",
            "    ros2 topic echo /voice/raw_result\n",
            "    ros2 topic echo /safety/decision\n",
            "    ros2 topic echo /cmd_vel\n",
            "    ros2 topic echo /voice/robot_feedback\n",
            "══════════════════════════════════════════════════",
        ]
    )

    return LaunchDescription(
        args + [
            startup_log,
            driver_node,
            confidence_checker_node,
            safety_monitor_node,
            command_validator_node,
        ]
    )