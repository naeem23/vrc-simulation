# VRC (Voice Recognition for Robot Control) - Setup Guide

## Project Overview
This project develops a simulation system where a robot can be controlled through voice commands, comparing online vs offline ASR under various noise conditions.

## Prerequisites (Windows)
- Docker Desktop (installed)
- VcXsrv X11 Server
- Git (optional but recommended)

---

## Quick Start Guide

### Step 1: Start X11 Server

1. Launch **XLaunch** from Start menu
2. Configuration:
   - Multiple windows → Next
   - Start no client → Next
   - **CHECK "Disable access control"** → Next
   - Finish

**Important**: Keep XLaunch running in the background!

### Step 2: Set Display Variable

Open PowerShell in project folder and run:

```powershell
# Get your Windows IP address
ipconfig

# Look for IPv4 Address (e.g., 192.168.1.100)
```

Edit `docker-compose.yml` and replace `host.docker.internal:0.0` with your IP if connection fails.

### Step 3: Build Docker Image

```powershell
# In project folder (C:\VRC_Project)
docker-compose build
```

This will take 5-10 minutes the first time.

### Step 4: Start Container

```powershell
docker-compose run --rm ros2-vrc
```

You should now be inside the container with a bash prompt like: `root@...:/root/vrc_ws#`

### Step 5: Test ROS 2 Installation

Inside the container, run:

```bash
# Check ROS 2 version
ros2 --version

# List available ROS 2 topics (should be empty for now)
ros2 topic list
```

### Step 6: Launch Your First Simulation

```bash
# Launch TurtleBot3 in an empty world
ros2 launch turtlebot3_gazebo empty_world.launch.py
```

**You should see the Gazebo window open with a small robot!**

### Step 7: Control the Robot (New Terminal)

Open a **new PowerShell window** and run:

```powershell
# Connect to the running container
docker exec -it vrc_robot_sim bash
```

Inside this new terminal:

```bash
# Launch keyboard teleop control
ros2 run turtlebot3_teleop teleop_keyboard
```

**Use your keyboard to drive the robot:**
- `w` = forward
- `a` = turn left
- `d` = turn right
- `s` = stop
- `x` = backward
- `q/z` = increase/decrease speed

---

## Troubleshooting

### Gazebo doesn't open / Black window
1. Make sure XLaunch is running
2. In PowerShell, run: `ipconfig` and note your IP
3. Edit `docker-compose.yml`: change `DISPLAY=host.docker.internal:0.0` to `DISPLAY=YOUR_IP:0.0`
4. Restart container: `docker-compose down` then `docker-compose run --rm ros2-vrc`

### "Cannot connect to X server"
- Restart XLaunch
- Make sure "Disable access control" is checked
- Try setting `DISPLAY=host.docker.internal:0.0` back in docker-compose.yml

### Container won't start
```powershell
# Remove old containers
docker-compose down

# Rebuild
docker-compose build --no-cache
```

---

## Next Steps

Once you have the robot moving with keyboard control:

1. ✓ Docker + ROS 2 working
2. ✓ Gazebo simulation running
3. ✓ TurtleBot3 responding to commands

**Next phase**: We'll create a simple voice command node to replace keyboard control!

---

## Useful Commands

```bash
# Inside container

# List all ROS 2 topics
ros2 topic list

# See messages on a topic
ros2 topic echo /cmd_vel

# List available launch files
ros2 launch turtlebot3_gazebo <TAB><TAB>

# Exit container
exit
```

```powershell
# Outside container (PowerShell)

# Stop container
docker-compose down

# View running containers
docker ps

# View all containers (including stopped)
docker ps -a

# Remove all stopped containers
docker container prune
```

---

## Project Structure (Coming Soon)

```
vrc_ws/
├── src/
│   ├── voice_control/          # Voice command ROS 2 package
│   ├── noise_simulator/        # Noise injection module
│   └── safety_layer/           # Confidence-based decision making
├── data/
│   ├── noise_samples/          # Background noise files
│   └── results/                # Experimental data
└── scripts/                    # Helper scripts
```

---

## Resources

- **ROS 2 Documentation**: https://docs.ros.org/en/humble/
- **TurtleBot3 Docs**: https://emanual.robotis.com/docs/en/platform/turtlebot3/
- **Gazebo Tutorial**: https://classic.gazebosim.org/tutorials

---

**Need Help?** Check the troubleshooting section or review project expose documents.