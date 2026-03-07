# Phase 2 Quick Start Checklist

## Goal
Control your TurtleBot3 robot with voice commands using Vosk (offline ASR)!

---

## Step-by-Step Checklist

### 1. Rebuild Docker
```powershell
cd C:\VRC_Project
# Clean everything
docker-compose down
docker system prune -a -f

# Rebuild 
docker-compose build --no-cache
```
This takes ~10-15 minutes (downloads Vosk model)

### 2. Start Container
```powershell
# Start XLaunch first!
docker-compose run --rm ros2-vrc
```

### 3. Build Voice Control Package
```bash
cd /root/vrc_ws
colcon build --packages-select voice_control
source install/setup.bash
```

### 4. Test Without Microphone (Recommended First Test)

**Terminal 1 - Start Gazebo:**
```bash
ros2 launch turtlebot3_gazebo empty_world.launch.py
```
You should see the robot in Gazebo

**Terminal 2 - Start Command Interpreter:**
```powershell
# New PowerShell window
docker exec -it vrc_robot_sim bash
```
```bash
cd /root/vrc_ws
source install/setup.bash
ros2 run voice_control command_interpreter
```
You should see "Command Interpreter Ready"

**Terminal 3 - Send Test Commands:**
```powershell
# New PowerShell window
docker exec -it vrc_robot_sim bash
```
```bash
# Make script executable
chmod +x /root/vrc_ws/src/voice_control/scripts/test_commands.sh

# Run test script
/root/vrc_ws/src/voice_control/scripts/test_commands.sh
```
Choose commands (1-5) and watch robot move!

---

## Test With Microphone (Optional - Advanced)

**Note**: Audio passthrough in Docker on Windows is complex. This is optional for now.

**Terminal 1 - Gazebo:**
```bash
ros2 launch turtlebot3_gazebo empty_world.launch.py
```

**Terminal 2 - Voice Control:**
```bash
cd /root/vrc_ws
source install/setup.bash
ros2 run voice_control simple_voice_control
```

Speak commands: "forward", "left", "right", "stop"

---

## Verify It's Working

### Check Topics
```bash
# List active topics (should include /cmd_vel, /voice/recognized_text)
ros2 topic list

# Watch velocity commands (you'll see Twist messages)
ros2 topic echo /cmd_vel
```

### Check Nodes
```bash
# List running nodes
ros2 node list

# Get node info
ros2 node info /command_interpreter
```

### Manual Command Test
```bash
# Send a command directly
ros2 topic pub /voice/recognized_text std_msgs/String "data: 'forward'" --once
```
Robot should move forward!

---

## Troubleshooting

### Build Errors
```bash
# Clean build
cd /root/vrc_ws
rm -rf build install log
colcon build --packages-select voice_control
```

### Robot Not Moving
1. Check Gazebo is running
2. Check command_interpreter is running: `ros2 node list`
3. Check topics: `ros2 topic list` (should have /cmd_vel)
4. Send manual command: `ros2 topic pub /voice/recognized_text std_msgs/String "data: 'forward'" --once`

### "Package not found"
```bash
# Source the workspace
source /root/vrc_ws/install/setup.bash

# Add to bashrc so it's always sourced
echo "source /root/vrc_ws/install/setup.bash" >> ~/.bashrc
```

---
