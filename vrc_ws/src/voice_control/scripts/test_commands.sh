#!/bin/bash
# Test Voice Commands Script
# Use this to test the command interpreter without a microphone

echo "=================================="
echo "Voice Command Tester"
echo "=================================="
echo ""
echo "This script sends commands as if they came from voice recognition."
echo "Make sure the command_interpreter node is running!"
echo ""
echo "Available commands:"
echo "  1) forward"
echo "  2) backward"
echo "  3) left"
echo "  4) right"
echo "  5) stop"
echo "  6) Custom command"
echo "  0) Exit"
echo ""

while true; do
    read -p "Choose command (0-6): " choice
    
    case $choice in
        1)
            echo "Sending: forward"
            ros2 topic pub /voice/recognized_text std_msgs/String "data: 'forward'" --once
            ;;
        2)
            echo "Sending: backward"
            ros2 topic pub /voice/recognized_text std_msgs/String "data: 'backward'" --once
            ;;
        3)
            echo "Sending: left"
            ros2 topic pub /voice/recognized_text std_msgs/String "data: 'left'" --once
            ;;
        4)
            echo "Sending: right"
            ros2 topic pub /voice/recognized_text std_msgs/String "data: 'right'" --once
            ;;
        5)
            echo "Sending: stop"
            ros2 topic pub /voice/recognized_text std_msgs/String "data: 'stop'" --once
            ;;
        6)
            read -p "Enter custom command: " cmd
            echo "Sending: $cmd"
            ros2 topic pub /voice/recognized_text std_msgs/String "data: '$cmd'" --once
            ;;
        0)
            echo "Exiting..."
            exit 0
            ;;
        *)
            echo "Invalid choice. Try again."
            ;;
    esac
    echo ""
done