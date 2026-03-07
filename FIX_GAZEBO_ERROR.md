# Fixing "Spawn service failed" Error

## The Problem

```
[ERROR] [spawn_entity.py-4]: process has died
Spawn service failed. Exiting.
```

This happens when the spawn command runs before Gazebo is fully initialized.

---

## 🔧 Quick Fix - Method 1: Use Helper Script (EASIEST)

### Step 1: Copy the script to container

Download `start_gazebo.sh` and copy it to your container:

```powershell
# From Windows PowerShell
# Place start_gazebo.sh in C:\VRC_Project\

docker cp C:\VRC_Project\start_gazebo.sh vrc_robot_sim:/root/
```

### Step 2: Make it executable and run

```bash
# Inside container
chmod +x /root/start_gazebo.sh
/root/start_gazebo.sh
```

**Done!** The script will:
1. Clean old processes
2. Start Gazebo server (wait 5 sec)
3. Start Gazebo GUI (wait 3 sec)
4. Spawn robot

You should see: `✅ SUCCESS! TurtleBot3 is ready!`

---

## 🔧 Manual Fix - Method 2: Two-Step Launch

### Step 1: Start Gazebo ONLY (no robot)

```bash
# Terminal 1
gazebo --verbose /opt/ros/humble/share/turtlebot3_gazebo/worlds/empty_world.world
```

**WAIT** until you see:
```
[Msg] Publicized address: ...
[Msg] Connected to gazebo master
```
(This takes 5-10 seconds)

### Step 2: Spawn robot in new terminal

```bash
# Terminal 2 - New PowerShell
docker exec -it vrc_robot_sim bash

# Inside container
export GAZEBO_MODEL_PATH=/opt/ros/humble/share/turtlebot3_gazebo/models:$GAZEBO_MODEL_PATH

ros2 run gazebo_ros spawn_entity.py \
  -entity turtlebot3_burger \
  -file /opt/ros/humble/share/turtlebot3_gazebo/models/turtlebot3_burger/model.sdf \
  -x 0.0 -y 0.0 -z 0.01
```

**Success looks like:**
```
[INFO] [spawn_entity]: Spawn status: successfully spawned entity 'turtlebot3_burger'
```

---

## 🔧 Alternative Fix - Method 3: Use Reliable Launch File

### Step 1: Copy launch file

Download `turtlebot3_reliable.launch.py` to:
```
C:\VRC_Project\vrc_ws\src\voice_control\launch\
```

### Step 2: Rebuild workspace

```bash
# Inside container
cd /root/vrc_ws
colcon build --packages-select voice_control
source install/setup.bash
```

### Step 3: Use the reliable launch file

```bash
ros2 launch voice_control turtlebot3_reliable.launch.py
```

This launch file has built-in delays to ensure proper startup order.

---

## 🧹 If Nothing Works: Nuclear Clean

Sometimes Gazebo gets stuck. Full reset:

```bash
# Inside container

# 1. Kill everything
pkill -9 gzserver gzclient python3

# 2. Clean Gazebo cache
rm -rf ~/.gazebo/log/*
rm -rf /tmp/.gazebo-*

# 3. Clean ROS
rm -rf ~/.ros/log/*

# 4. Wait 5 seconds
sleep 5

# 5. Try again
/root/start_gazebo.sh
```

---

## 🐛 Debugging Tips

### Check if Gazebo is running

```bash
ps aux | grep gazebo
```

Should show `gzserver` and `gzclient` processes.

### Check ROS services

```bash
ros2 service list | grep spawn
```

Should show `/spawn_entity` when Gazebo is ready.

### Test Gazebo manually

```bash
# Start empty Gazebo
gazebo --verbose

# In another terminal, try spawning something
ros2 service call /spawn_entity gazebo_msgs/srv/SpawnEntity '{name: "test"}'
```

### View Gazebo logs

```bash
# Server log
tail -f ~/.gazebo/server-*.log

# Client log  
tail -f ~/.gazebo/client-*.log
```

---

## ✅ Success Checklist

You know it's working when you see:

- [ ] Gazebo window opens (GUI)
- [ ] TurtleBot3 robot appears in the world
- [ ] No error messages about "spawn service failed"
- [ ] Robot responds to teleop: `ros2 run turtlebot3_teleop teleop_keyboard`

---

## 📝 Pro Tip: Create an Alias

Add this to your container's `~/.bashrc`:

```bash
echo 'alias start-sim="/root/start_gazebo.sh"' >> ~/.bashrc
source ~/.bashrc
```

Now you can just type: `start-sim`

---

## Common Error Messages and Fixes

### "Service '/spawn_entity' not available"
**Fix**: Gazebo server isn't running yet. Wait 5 more seconds and try again.

### "Connection refused"
**Fix**: Clean Gazebo cache: `rm -rf ~/.gazebo/log/*` then restart.

### "Entity already exists"
**Fix**: Robot was spawned already. Kill and restart Gazebo:
```bash
pkill -9 gzserver gzclient
sleep 2
/root/start_gazebo.sh
```

### Black screen in Gazebo
**Fix**: X11 display issue. Check XLaunch is running on Windows.

---

## 🚀 Once Fixed: Next Steps

After Gazebo is working:

**Terminal 1:** Gazebo (running)

**Terminal 2:** Command interpreter
```bash
docker exec -it vrc_robot_sim bash
cd /root/vrc_ws
source install/setup.bash
ros2 run voice_control command_interpreter
```

**Terminal 3:** Test commands
```bash
docker exec -it vrc_robot_sim bash
/root/vrc_ws/src/voice_control/scripts/test_commands.sh
```

---