#!/bin/bash
# Reliable Gazebo + TurtleBot3 Launcher

echo "========================================"
echo "Starting Gazebo + TurtleBot3"
echo "========================================"
echo ""

# Source ROS 2
source /opt/ros/humble/setup.bash

# Set environment
export TURTLEBOT3_MODEL=burger
export GAZEBO_MODEL_PATH=/opt/ros/humble/share/turtlebot3_gazebo/models:${GAZEBO_MODEL_PATH:-}

# Kill any existing Gazebo processes
echo "1/3 Cleaning up old processes..."
pkill -9 gzserver gzclient 2>/dev/null
sleep 2

# Launch Gazebo WITH ROS plugins using ros2 launch
echo "2/3 Starting Gazebo with ROS 2 plugins..."
ros2 launch gazebo_ros gazebo.launch.py \
    world:=/opt/ros/humble/share/turtlebot3_gazebo/worlds/empty_world.world \
    verbose:=true &
GAZEBO_PID=$!

# Wait for the /spawn_entity service to become available
echo "    Waiting for Gazebo ROS services..."
for i in $(seq 1 30); do
    if ros2 service list 2>/dev/null | grep -q "/spawn_entity"; then
        echo "    ✓ Spawn service is ready (took ~${i}s)"
        break
    fi
    if [ $i -eq 30 ]; then
        echo "❌ ERROR: Gazebo ROS services never became available"
        kill $GAZEBO_PID 2>/dev/null
        exit 1
    fi
    sleep 1
done

# Spawn robot
echo "3/3 Spawning TurtleBot3..."
ros2 run gazebo_ros spawn_entity.py \
    -entity turtlebot3_burger \
    -file /opt/ros/humble/share/turtlebot3_gazebo/models/turtlebot3_burger/model.sdf \
    -x 0.0 -y 0.0 -z 0.01

if [ $? -eq 0 ]; then
    echo ""
    echo "========================================"
    echo "✅ SUCCESS! TurtleBot3 is ready!"
    echo "========================================"
    echo ""
    echo "You can now control the robot with:"
    echo "  - Keyboard: ros2 run turtlebot3_teleop teleop_keyboard"
    echo "  - Voice:    ros2 run voice_control command_interpreter"
    echo ""
    echo "Press Ctrl+C to stop Gazebo"
    wait $GAZEBO_PID
else
    echo ""
    echo "❌ ERROR: Failed to spawn robot"
    echo "Cleaning up..."
    kill $GAZEBO_PID 2>/dev/null
    exit 1
fi