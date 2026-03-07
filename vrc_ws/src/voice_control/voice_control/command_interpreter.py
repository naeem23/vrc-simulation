#!/usr/bin/env python3
"""
Command Interpreter Node
Converts recognized speech text into robot movement commands.

Author: VRC Group 2
Date: February 2026
"""

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from geometry_msgs.msg import Twist


class CommandInterpreter(Node):
    """
    ROS 2 Node that interprets voice commands and publishes velocity commands.
    
    Subscribers:
        /voice/recognized_text (String): Recognized speech text
    
    Publishers:
        /cmd_vel (Twist): Velocity commands for robot
        /voice/command_status (String): Command execution status
    """
    
    def __init__(self):
        super().__init__('command_interpreter')
        
        # Declare parameters
        self.declare_parameter('linear_speed', 0.2)  # m/s
        self.declare_parameter('angular_speed', 0.5)  # rad/s
        self.declare_parameter('command_timeout', 2.0)  # seconds
        
        # Get parameters
        self.linear_speed = self.get_parameter('linear_speed').value
        self.angular_speed = self.get_parameter('angular_speed').value
        self.command_timeout = self.get_parameter('command_timeout').value
        
        # Create subscriber
        self.text_sub = self.create_subscription(
            String,
            '/voice/recognized_text',
            self.text_callback,
            10
        )
        
        # Create publishers
        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel', 10)
        self.status_pub = self.create_publisher(String, '/voice/command_status', 10)
        
        # Command mapping dictionary
        self.command_map = {
            # Forward movement
            'forward': self.move_forward,
            'go forward': self.move_forward,
            'move forward': self.move_forward,
            'ahead': self.move_forward,
            'straight': self.move_forward,
            
            # Backward movement
            'backward': self.move_backward,
            'go backward': self.move_backward,
            'move backward': self.move_backward,
            'back': self.move_backward,
            'reverse': self.move_backward,
            
            # Left turn
            'left': self.turn_left,
            'turn left': self.turn_left,
            'go left': self.turn_left,
            'rotate left': self.turn_left,
            
            # Right turn
            'right': self.turn_right,
            'turn right': self.turn_right,
            'go right': self.turn_right,
            'rotate right': self.turn_right,
            
            # Stop
            'stop': self.stop,
            'halt': self.stop,
            'freeze': self.stop,
            'wait': self.stop,
            'pause': self.stop,
        }
        
        # Timer to stop robot after timeout
        self.last_command_time = self.get_clock().now()
        self.create_timer(0.1, self.check_timeout)
        
        self.get_logger().info('=== Command Interpreter Ready ===')
        self.get_logger().info(f'Available commands: {list(set(self.command_map.keys()))}')
        self.get_logger().info(f'Linear speed: {self.linear_speed} m/s')
        self.get_logger().info(f'Angular speed: {self.angular_speed} rad/s')
    
    def text_callback(self, msg):
        """Process recognized text and execute command"""
        text = msg.data.lower().strip()
        
        if not text:
            return
        
        self.get_logger().info(f'Received text: "{text}"')
        
        # Try to match command
        if text in self.command_map:
            # Execute command
            self.command_map[text]()
            self.last_command_time = self.get_clock().now()
            
            # Publish status
            status_msg = String()
            status_msg.data = f'Executing: {text}'
            self.status_pub.publish(status_msg)
            
            self.get_logger().info(f'✓ Command executed: {text}')
        else:
            # Unknown command
            self.get_logger().warn(f'✗ Unknown command: "{text}"')
            status_msg = String()
            status_msg.data = f'Unknown command: {text}'
            self.status_pub.publish(status_msg)
    
    def move_forward(self):
        """Move robot forward"""
        twist = Twist()
        twist.linear.x = self.linear_speed
        twist.angular.z = 0.0
        self.cmd_pub.publish(twist)
    
    def move_backward(self):
        """Move robot backward"""
        twist = Twist()
        twist.linear.x = -self.linear_speed
        twist.angular.z = 0.0
        self.cmd_pub.publish(twist)
    
    def turn_left(self):
        """Turn robot left"""
        twist = Twist()
        twist.linear.x = 0.0
        twist.angular.z = self.angular_speed
        self.cmd_pub.publish(twist)
    
    def turn_right(self):
        """Turn robot right"""
        twist = Twist()
        twist.linear.x = 0.0
        twist.angular.z = -self.angular_speed
        self.cmd_pub.publish(twist)
    
    def stop(self):
        """Stop robot"""
        twist = Twist()
        twist.linear.x = 0.0
        twist.angular.z = 0.0
        self.cmd_pub.publish(twist)
    
    def check_timeout(self):
        """Stop robot if no command received for timeout duration"""
        time_since_last = (self.get_clock().now() - self.last_command_time).nanoseconds / 1e9
        
        if time_since_last > self.command_timeout:
            self.stop()


def main(args=None):
    rclpy.init(args=args)
    node = CommandInterpreter()
    
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()