#!/usr/bin/env python3
"""
Simple Voice Control - All-in-one testing node
Combines recognition and command execution for easy testing.

Author: VRC Group 2
Date: February 2026
"""

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
import json
import queue
import sounddevice as sd
from vosk import Model, KaldiRecognizer
import sys


class SimpleVoiceControl(Node):
    """Simple voice control node for testing"""
    
    def __init__(self):
        super().__init__('simple_voice_control')
        
        # Parameters
        self.declare_parameter('model_path', '/root/vosk-models/vosk-model-small-en-us-0.15')
        self.declare_parameter('sample_rate', 16000)
        self.declare_parameter('linear_speed', 0.2)
        self.declare_parameter('angular_speed', 0.5)
        
        model_path = self.get_parameter('model_path').value
        self.sample_rate = self.get_parameter('sample_rate').value
        self.linear_speed = self.get_parameter('linear_speed').value
        self.angular_speed = self.get_parameter('angular_speed').value
        
        # Create publisher
        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel', 10)
        
        # Load Vosk model
        self.get_logger().info(f'Loading model from: {model_path}')
        try:
            self.model = Model(model_path)
            self.recognizer = KaldiRecognizer(self.model, self.sample_rate)
            self.get_logger().info('✓ Model loaded!')
        except Exception as e:
            self.get_logger().error(f'Failed to load model: {e}')
            sys.exit(1)
        
        # Audio queue
        self.audio_queue = queue.Queue()
        
        # Start audio stream
        self.get_logger().info('Starting audio stream...')
        try:
            self.stream = sd.RawInputStream(
                samplerate=self.sample_rate,
                blocksize=8000,
                dtype='int16',
                channels=1,
                callback=lambda indata, frames, time, status: self.audio_queue.put(bytes(indata))
            )
            self.stream.start()
            self.get_logger().info('✓ Audio stream started!')
        except Exception as e:
            self.get_logger().error(f'Failed to start audio: {e}')
            sys.exit(1)
        
        # Process audio
        self.create_timer(0.1, self.process_audio)
        
        # Auto-stop after 2 seconds of no command
        self.last_command_time = self.get_clock().now()
        self.create_timer(0.1, self.check_timeout)
        
        self.get_logger().info('=' * 50)
        self.get_logger().info('🎤 VOICE CONTROL READY!')
        self.get_logger().info('=' * 50)
        self.get_logger().info('Say commands like:')
        self.get_logger().info('  - "forward" or "go forward"')
        self.get_logger().info('  - "backward" or "back"')
        self.get_logger().info('  - "left" or "turn left"')
        self.get_logger().info('  - "right" or "turn right"')
        self.get_logger().info('  - "stop"')
        self.get_logger().info('=' * 50)
    
    def process_audio(self):
        """Process audio and recognize commands"""
        try:
            data = b''
            while not self.audio_queue.empty():
                data += self.audio_queue.get()
            
            if not data:
                return
            
            if self.recognizer.AcceptWaveform(data):
                result = json.loads(self.recognizer.Result())
                text = result.get('text', '').strip().lower()
                
                if text:
                    self.get_logger().info(f'🎤 Heard: "{text}"')
                    self.execute_command(text)
        except Exception as e:
            self.get_logger().error(f'Error: {e}')
    
    def execute_command(self, text):
        """Execute voice command"""
        twist = Twist()
        executed = False
        
        # Forward
        if any(word in text for word in ['forward', 'ahead', 'straight']):
            twist.linear.x = self.linear_speed
            self.get_logger().info('➡️  Moving FORWARD')
            executed = True
        
        # Backward
        elif any(word in text for word in ['backward', 'back', 'reverse']):
            twist.linear.x = -self.linear_speed
            self.get_logger().info('⬅️  Moving BACKWARD')
            executed = True
        
        # Left
        elif 'left' in text:
            twist.angular.z = self.angular_speed
            self.get_logger().info('↰  Turning LEFT')
            executed = True
        
        # Right
        elif 'right' in text:
            twist.angular.z = -self.angular_speed
            self.get_logger().info('↱  Turning RIGHT')
            executed = True
        
        # Stop
        elif any(word in text for word in ['stop', 'halt', 'freeze', 'wait']):
            # twist already initialized to zeros
            self.get_logger().info('🛑 STOP')
            executed = True
        
        if executed:
            self.cmd_pub.publish(twist)
            self.last_command_time = self.get_clock().now()
        else:
            self.get_logger().warn(f'❓ Unknown command: "{text}"')
    
    def check_timeout(self):
        """Auto-stop after 2 seconds"""
        elapsed = (self.get_clock().now() - self.last_command_time).nanoseconds / 1e9
        if elapsed > 2.0:
            twist = Twist()  # All zeros
            self.cmd_pub.publish(twist)
    
    def destroy_node(self):
        """Cleanup"""
        self.get_logger().info('Shutting down...')
        if hasattr(self, 'stream'):
            self.stream.stop()
            self.stream.close()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = SimpleVoiceControl()
    
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()