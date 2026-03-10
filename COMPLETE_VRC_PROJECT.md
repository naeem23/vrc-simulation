# VRC Project — Complete Handover Document
## Safety-Aware Voice-Controlled Robot Navigation

**Project:** AIS Research Project — Group VRC 2
**Students:** Ahad, Md Abdul & Naeem, M A B Siddique
**Institution:** Frankfurt University of Applied Sciences (FRA-UAS)
**Supervisor:** Prof. Dr. Peter Nauth
**Timeline:** 01/Dec/2025 – 20/Mar/2026
**Last updated:** March 2026

---

## 1. One-Line Summary

A TurtleBot3 robot in a ROS 2 / Gazebo simulation is controlled by voice commands.
Audio files (possibly noisy) are enhanced, recognised by Vosk ASR, filtered through
a safety layer, and finally executed as robot velocity commands (`/cmd_vel`).

---

## 2. Phase Status

| Phase | Title | Status |
|---|---|---|
| 1 | Docker + ROS 2 + Gazebo setup | ✅ Complete |
| 2 | Voice recognition module (Vosk) | ✅ Complete |
| 3 | Noise simulation & batch ASR testing | ✅ Complete |
| 3.5 | Audio enhancement (spectral subtraction + Wiener) | ✅ Complete |
| 4 | Online ASR (Google/Azure) | ⏭ Skipped |
| 5 | Safety layer (confidence gating + obstacle detection) | ✅ Complete |
| 6 | Visualisation & final report | 🔜 Not started |

---

## 3. Environment

| Item | Value |
|---|---|
| Host OS | Windows 11 |
| Container | Docker Desktop — `vrc_robot_sim` |
| ROS version | ROS 2 Humble |
| Simulator | Gazebo Classic |
| Robot model | TurtleBot3 Burger (differential drive) |
| ASR engine | Vosk offline (`vosk-model-small-en-us-0.15`) |
| Python | 3.10 (inside container) |
| Vosk model path | `/root/vosk-models/vosk-model-small-en-us-0.15` |

> ⚠️ Docker on Windows cannot access the microphone directly.
> Voice input is simulated by feeding pre-recorded WAV files through the pipeline.

---

## 4. Full Workspace Structure

```
C:\VRC_Project\                        ← Windows host
└── vrc_ws\                            ← mounted into container at /root/vrc_ws/

/root/vrc_ws/                          ← inside container (PERSISTENT)
├── src/
│   ├── voice_control/                 ← Phase 2 + bridge node
│   │   ├── voice_control/
│   │   │   ├── __init__.py
│   │   │   ├── vosk_recognizer.py
│   │   │   ├── command_interpreter.py
│   │   │   ├── simple_voice_control.py
│   │   │   ├── audio_file_processor.py
│   │   │   └── vrc_simulation_driver.py   ← THE BRIDGE NODE (added in integration phase)
│   │   ├── launch/
│   │   │   └── vrc_simulation.launch.py   ← unified launch file (added in integration phase)
│   │   ├── resource/voice_control
│   │   ├── package.xml
│   │   ├── setup.cfg
│   │   └── setup.py
│   │
│   ├── noise_simulator/               ← Phase 3 + 3.5
│   │   ├── noise_simulator/
│   │   │   ├── __init__.py
│   │   │   ├── generate_noise_samples.py
│   │   │   ├── mix_audio_with_noise.py
│   │   │   ├── batch_test_asr.py
│   │   │   ├── audio_enhancer.py          ← noise reduction library
│   │   │   └── batch_enhance_and_test.py
│   │   ├── scripts/
│   │   │   ├── record_commands.sh
│   │   │   └── setup_phase3.sh
│   │   ├── resource/noise_simulator
│   │   ├── package.xml
│   │   ├── setup.cfg
│   │   └── setup.py
│   │
│   └── safety_layer/                  ← Phase 5
│       ├── safety_layer/
│       │   ├── __init__.py
│       │   ├── utils.py               ← shared data classes + SafetyEventLogger
│       │   ├── confidence_checker.py  ← Node 1: confidence gating
│       │   ├── safety_monitor.py      ← Node 2: obstacle detection
│       │   ├── command_validator.py   ← Node 3: /cmd_vel publisher
│       │   └── evaluate_safety_layer.py
│       ├── config/
│       │   └── safety_params.yaml
│       ├── resource/safety_layer
│       ├── scripts/setup_phase5.sh
│       ├── package.xml
│       ├── setup.cfg
│       └── setup.py
│
├── data/                              ← all generated data (PERSISTENT)
│   ├── clean_commands/                ← original clean WAV recordings
│   ├── noise_data/                    ← synthetic noise backgrounds
│   ├── test_data/                     ← noisy mixed WAV files (driver reads from here)
│   ├── enhanced_data/                 ← enhanced WAV files saved by driver
│   └── safety_logs/                   ← JSON decision logs from safety layer
│
├── results/
│   ├── baseline/
│   │   └── results_20260218_141308.json   ← 240-record Phase 3 baseline
│   ├── enhanced/
│   └── phase5_evaluation/
│
└── analysis/
    └── compare_results.py
```

---

## 5. Complete Data Flow (How Everything Connects)

```
WAV files in /root/vrc_ws/data/test_data/
        │
        ▼
vrc_simulation_driver.py          (voice_control package)
  - reads WAV files one by one
  - applies audio_enhancer.py if enable_enhancement=true
  - saves enhanced WAV to /root/vrc_ws/data/enhanced_data/
  - runs Vosk ASR → text + confidence score
  - publishes /voice/raw_result (JSON)
        │
        │  {"text":"forward","confidence":0.87,"snr_db":10,"noise_type":"office"}
        ▼
confidence_checker.py             (safety_layer package) — Node 1
  - checks confidence against thresholds (high=0.70, low=0.45)
  - publishes /safety/approved_commands  (ACCEPT)
  - publishes /safety/repeat_request     (UNCERTAIN)
  - publishes /safety/rejected_commands  (REJECT)
        │
        ▼
safety_monitor.py                 (safety_layer package) — Node 2
  - checks /scan (laser) for obstacles
  - blocks forward command if obstacle < 0.5m
  - triggers emergency stop if obstacle < 0.3m
  - publishes /safety/validated_commands
        │
        ▼
command_validator.py              (safety_layer package) — Node 3
  - maps command text → Twist velocity
  - publishes /cmd_vel  ← THIS moves the robot
  - publishes /voice/robot_feedback
        │
        ▼
TurtleBot3 in Gazebo
  - subscribes to /cmd_vel
  - moves for 0.5 seconds then stops
```

---

## 6. ROS 2 Topic Map

```
/voice/raw_result          ← driver publishes here (JSON)
/voice/recognized_text     ← driver also publishes plain text (backward compat)
/voice/driver_status       ← driver progress messages
/safety/approved_commands  ← confidence_checker ACCEPT
/safety/repeat_request     ← confidence_checker UNCERTAIN
/safety/rejected_commands  ← confidence_checker REJECT
/safety/decision           ← every decision as full JSON log
/safety/validated_commands ← safety_monitor CLEARED
/safety/warnings           ← safety_monitor non-blocking warnings
/safety/emergency_stop     ← safety_monitor obstacle too close
/cmd_vel                   ← command_validator → robot moves
/voice/robot_feedback      ← user-facing feedback (accept/repeat/reject message)
/safety/action_log         ← log of every executed action
/cmd_vel_safe              ← velocity-clamped output from safety_monitor
/scan                      ← from Gazebo (laser scan)
/odom                      ← from Gazebo (odometry)
```

---

## 7. Current Voice Commands

Commands are defined in TWO places that must be kept in sync:

### 7a. `command_validator.py` — velocity mapping
```python
COMMAND_VELOCITIES = {
    "forward":      (+0.20,  0.00),   # (linear_x m/s, angular_z rad/s)
    "go forward":   (+0.20,  0.00),
    "backward":     (-0.20,  0.00),
    "go backward":  (-0.20,  0.00),
    "left":         ( 0.00, +0.50),
    "turn left":    ( 0.00, +0.50),
    "right":        ( 0.00, -0.50),
    "turn right":   ( 0.00, -0.50),
    "stop":         ( 0.00,  0.00),
}
```

### 7b. `utils.py` — valid command vocabulary (used by confidence_checker)
```python
VALID_COMMANDS = {
    "forward", "go forward",
    "backward", "go backward",
    "left", "turn left",
    "right", "turn right",
    "stop",
}
```

### 7c. `command_interpreter.py` — legacy command map (only used if running old nodes)
```python
# Same commands as above, maps to move_forward(), turn_left() etc. methods
```

> ⚠️ When adding new commands, you MUST update both `command_validator.py`
> AND `utils.py`. If you only update one, the new command will be rejected
> by confidence_checker as "UNKNOWN_COMMAND" before it ever reaches the validator.

---

## 8. Safety Layer Parameters (`safety_params.yaml`)

```yaml
confidence_checker:
  confidence_threshold_high: 0.70   # >= this → ACCEPT (was 0.85, tuned down)
  confidence_threshold_low:  0.45   # >= this → REQUEST_REPEAT (was 0.60, tuned down)
  enable_repeat_request:     true
  rapid_change_window_sec:   1.5    # blocks instant forward→backward switches

safety_monitor:
  obstacle_stop_dist:  0.30   # metres — emergency stop
  obstacle_warn_dist:  0.50   # metres — warning + blocks forward
  max_linear_vel:      0.30   # m/s cap
  max_angular_vel:     1.00   # rad/s cap
  forward_arc_deg:     30.0   # cone angle for obstacle detection

command_validator:
  command_duration_sec: 0.50   # how long each command moves the robot
  feedback_enabled:     true
```

---

## 9. How to Run the Full Pipeline

```bash
# Step 1 — Start Gazebo (Terminal 1)
./start_gazebo.sh

# Step 2 — Run full pipeline (Terminal 2)
ros2 launch voice_control vrc_simulation.launch.py

# Optional overrides:
ros2 launch voice_control vrc_simulation.launch.py \
  mode:=baseline \
  enable_enhancement:=false \
  delay_between_cmds:=5.0 \
  test_data_dir:=/root/vrc_ws/data/test_data

# Step 3 — Monitor (Terminal 3, optional)
ros2 topic echo /safety/decision
ros2 topic echo /cmd_vel
ros2 topic echo /voice/robot_feedback
```

---

## 10. How to Generate Test Data

```bash
# Create folder structure
mkdir -p /root/vrc_ws/data/{clean_commands,noise_data,test_data,enhanced_data,safety_logs}

# Generate synthetic noise backgrounds
ros2 run noise_simulator generate_noise_samples \
  --output-dir /root/vrc_ws/data/noise_data \
  --duration 60 --types office street machine crowd

# Mix clean recordings with noise
ros2 run noise_simulator mix_audio_with_noise \
  --clean-dir /root/vrc_ws/data/clean_commands \
  --noise-dir /root/vrc_ws/data/noise_data \
  --output-dir /root/vrc_ws/data/test_data \
  --snr-levels 20 10 0 -5

# WAV filename format (important — driver parses metadata from name):
# {command}_{take}_{noise_type}_snr{level}db.wav
# Example: forward_1_office_snr10db.wav
```

---

## 11. Build Commands

```bash
cd /root/vrc_ws

# Build specific packages
colcon build --packages-select voice_control
colcon build --packages-select safety_layer
colcon build --packages-select noise_simulator

# Build all
colcon build

# Always source after building
source install/setup.bash

# Verify entry points registered
ros2 pkg executables voice_control
ros2 pkg executables safety_layer
```

---

## 12. Known Issues & Important Notes

1. **`utils` must be imported as `safety_layer.utils`** — bare `from utils import`
   fails when running as an installed ROS 2 node. All three safety layer nodes
   use `from safety_layer.utils import ...`.

2. **Docker data persistence** — only `/root/vrc_ws/` survives container restarts.
   All data goes under `/root/vrc_ws/data/`.

3. **Microphone not available in Docker on Windows** — voice input is simulated
   via WAV files fed through `vrc_simulation_driver.py`.

4. **WAV format required** — 16kHz, mono, 16-bit PCM. Convert with:
   ```bash
   ffmpeg -i input.wav -ar 16000 -ac 1 output.wav
   ```

5. **`file_pattern` parameter** — must use `ParameterValue(..., value_type=str)`
   in launch files because `*.wav` contains `*` which YAML misparses.

6. **Safety layer nodes keep running after driver finishes** — this is correct
   behaviour. Press Ctrl+C to stop everything when done.

---

## 13. Latest Experimental Results (March 2026)

### Phase 3 Baseline (no enhancement, no safety layer) — 240 files
| Metric | Value |
|---|---|
| Overall accuracy | 42.5% |
| Average confidence | 0.735 |
| Average latency | 288.2 ms |

### Accuracy by SNR (baseline):
| SNR | Accuracy |
|---|---|
| 20 dB | 71.7% |
| 10 dB | 50.0% |
| 0 dB | 25.0% |
| -5 dB | 23.3% |

### Full pipeline run (enhanced + safety layer) — 24 files
| Metric | Value |
|---|---|
| Files processed | 24 |
| ASR accuracy | 62.5% (15/24 correct) |
| Commands executed | 13 (54.2%) |
| Repeat requests | 2 |
| Rejected | 9 |
| Emergency stops | 0 |

---

## 14. Files You Must Share in a New Chat

To continue development in a new chat, attach ALL of the following files
AND paste the specific task you want done:

### Always required:
- This file: `VRC_PROJECT_HANDOVER.md`

### Required for modifying commands:
- `command_validator.py` — velocity mapping
- `utils.py` — VALID_COMMANDS set + data classes
- `confidence_checker.py` — safety gating logic
- `command_interpreter.py` — legacy command map (keep in sync)

### Required for modifying the pipeline / launch:
- `vrc_simulation_driver.py` — bridge node
- `vrc_simulation.launch.py` — launch file
- `voice_control_setup.py` (your `setup.py`) — entry points

### Required for modifying noise/audio:
- `audio_enhancer.py` — enhancement pipeline

### Required for modifying safety rules:
- `safety_monitor.py` — obstacle rules
- `command_validator.py` — velocity mapping + feedback
- `safety_params.yaml` — all thresholds

---

## 15. Example Prompts for New Chat

**To add new commands (e.g. "go to kitchen"):**
> "I have a VRC robot simulation project (see handover doc). I want to add
> new navigation commands: 'go to kitchen', 'go to room', 'go to door'.
> These should navigate the robot to fixed waypoint coordinates in Gazebo.
> Please modify command_validator.py, utils.py, and tell me what else needs changing.
> Attached: VRC_PROJECT_HANDOVER.md, command_validator.py, utils.py,
> confidence_checker.py, command_interpreter.py"

**To add Phase 6 visualisation / plots:**
> "I have a VRC project (see handover doc). Phase 5 is complete. I want to
> start Phase 6: generate matplotlib plots from the results JSON files.
> Plots needed: accuracy vs SNR, safety decision breakdown pie chart,
> latency distribution, baseline vs enhanced comparison.
> Attached: VRC_PROJECT_HANDOVER.md, results JSON file"

**To fix a specific error:**
> "I have a VRC project (see handover doc). I'm getting this error: [paste error].
> The error occurs when running: [paste command].
> Attached: VRC_PROJECT_HANDOVER.md, [relevant file that is crashing]"

---

## 16. For the "Go to Kitchen / Room" Feature Specifically

This feature requires a different approach than simple velocity commands.
A new chat should know:

- Simple commands (`forward`, `left`) → publish a Twist for 0.5 seconds
- Waypoint commands (`go to kitchen`) → need a **goal position (x, y)** in the Gazebo world
  and either:
  - **Option A (simple):** a sequence of pre-programmed Twist commands
    (e.g. forward 3s, turn left 90°, forward 2s) — no map needed
  - **Option B (proper nav):** publish a `geometry_msgs/PoseStamped` goal
    to ROS 2 Navigation2 (`/goal_pose` topic) — requires Nav2 running

Option A is faster to implement and works with your current setup.
Option B is more realistic but requires Nav2 stack to be running.

The files to modify for either option are:
`command_validator.py`, `utils.py`, `confidence_checker.py`
