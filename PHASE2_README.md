# Phase 2: Voice Command Integration

## What You've Built
✅ Offline ASR using Vosk
✅ Command interpreter for robot control  
✅ Simple all-in-one testing node
✅ Launch file to start everything

## Setup Instructions

### 1. Rebuild Docker Image

Since we added new packages (Vosk, audio libraries), you need to rebuild:

```powershell
# In C:\VRC_Project (PowerShell)
docker-compose down
docker-compose build --no-cache
```

This will take 10-15 minutes (downloads Vosk model ~40MB).

### 2. Copy Voice Control Package

Copy the `voice_control` folder to your workspace:

```powershell
# Copy voice_control folder to C:\VRC_Project\vrc_ws\src\
```

### 3. Start Container

```powershell
# Start XLaunch first!
docker-compose run --rm ros2-vrc
```

### 4. Build the Package

Inside the container:

```bash
cd /root/vrc_ws
colcon build --packages-select voice_control
source install/setup.bash
```

### 5. Test Voice Recognition (Simple Mode)

**Terminal 1 - Launch Gazebo:**
```bash
ros2 launch turtlebot3_gazebo empty_world.launch.py
```

**Terminal 2 - Launch Voice Control:**
```bash
# Open new PowerShell
docker exec -it vrc_robot_sim bash

# Inside container
cd /root/vrc_ws
source install/setup.bash
ros2 run voice_control simple_voice_control
```

You should see:
```
==================================================
🎤 VOICE CONTROL READY!
==================================================
Say commands like:
  - "forward" or "go forward"
  - "backward" or "back"
  - "left" or "turn left"
  - "right" or "turn right"
  - "stop"
==================================================
```

### 6. Test Commands

**Speak clearly into your microphone:**
- "forward" → Robot moves forward
- "left" → Robot turns left
- "right" → Robot turns right
- "stop" → Robot stops

**Watch the terminal** - you'll see:
```
🎤 Heard: "forward"
➡️  Moving FORWARD
```

---

## Troubleshooting

### No Audio Input / Microphone Not Working

**Problem**: Docker on Windows doesn't automatically share audio devices.

**Solution Option 1 - Test with Simulated Audio (Recommended for now)**

We'll create a test script that simulates voice commands:

```bash
# Test without microphone
ros2 topic pub /voice/recognized_text std_msgs/String "data: 'forward'" --once
```

**Solution Option 2 - Enable Audio Passthrough**

This is complex on Windows. For now, focus on the architecture. We'll add real audio testing later.

### "Model not found" Error

Check if Vosk model was downloaded:

```bash
ls -la /root/vosk-models/
```

Should show: `vosk-model-small-en-us-0.15/`

If missing:
```bash
cd /root/vosk-models
wget https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip
unzip vosk-model-small-en-us-0.15.zip
```

### Robot Not Moving

Check if commands are being published:

```bash
# Terminal 3
ros2 topic echo /cmd_vel
```

You should see Twist messages when speaking commands.

---

## Testing Without Microphone (Recommended)

Since audio passthrough is tricky in Docker on Windows, test with manual commands:

**Terminal 1 - Gazebo:**
```bash
ros2 launch turtlebot3_gazebo empty_world.launch.py
```

**Terminal 2 - Command Interpreter Only:**
```bash
ros2 run voice_control command_interpreter
```

**Terminal 3 - Manual Commands:**
```bash
# Send text as if it came from voice recognition
ros2 topic pub /voice/recognized_text std_msgs/String "data: 'forward'" --once
ros2 topic pub /voice/recognized_text std_msgs/String "data: 'left'" --once
ros2 topic pub /voice/recognized_text std_msgs/String "data: 'stop'" --once
```

The robot should respond to these commands!

---

## Alternative: Using Separate Nodes

For more flexibility, run nodes separately:

**Terminal 1:**
```bash
ros2 launch turtlebot3_gazebo empty_world.launch.py
```

**Terminal 2:**
```bash
ros2 run voice_control vosk_recognizer
```

**Terminal 3:**
```bash
ros2 run voice_control command_interpreter
```

**Terminal 4 (Monitor):**
```bash
# Watch recognized text
ros2 topic echo /voice/recognized_text

# Watch velocity commands
ros2 topic echo /cmd_vel
```

---

## What's Working Now

✅ **Architecture**: Voice recognition → Command interpretation → Robot control  
✅ **ROS 2 Communication**: Nodes talk via topics  
✅ **Command Mapping**: Text → Robot actions  
✅ **Offline ASR**: Vosk model loaded and ready  

🔄 **Audio Input**: Needs workaround for Windows Docker  

---

## Next Steps (Phase 3)

Once you verify the command interpreter works (even with manual text input), we'll move to:

1. **Noise Simulation**: Add background noise to test robustness
2. **Online ASR**: Integrate Google/Azure for comparison
3. **Confidence Scoring**: Add decision-making based on recognition confidence

---

## Useful Commands

```bash
# List all topics
ros2 topic list

# Check node connections
ros2 node list
ros2 node info /simple_voice_control

# Monitor specific topic
ros2 topic echo /voice/recognized_text
ros2 topic echo /cmd_vel

# Send manual test command
ros2 topic pub /voice/recognized_text std_msgs/String "data: 'forward'" --once

# Kill all nodes
pkill -9 python3
```

---

## File Structure

```
vrc_ws/
└── src/
    └── voice_control/
        ├── package.xml
        ├── setup.py
        ├── setup.cfg
        ├── resource/
        │   └── voice_control
        ├── launch/
        │   └── voice_control.launch.py
        └── voice_control/
            ├── __init__.py
            ├── vosk_recognizer.py         # ASR node
            ├── command_interpreter.py      # Command mapping
            └── simple_voice_control.py     # All-in-one test node
```

---

**Questions or Issues?** Let me know what error messages you see!