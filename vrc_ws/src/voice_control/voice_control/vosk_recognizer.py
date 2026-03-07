#!/usr/bin/env python3
"""
Vosk ASR Node - Offline Speech Recognition
Listens to microphone input and publishes recognized text with confidence scores.

Author: VRC Group 2
Date: February 2026
"""

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import json
import queue
import sounddevice as sd
from vosk import Model, KaldiRecognizer
import sys


class VoskRecognizer(Node):
    """
    ROS 2 Node for offline speech recognition using Vosk.
    
    Publishers:
        /voice/recognized_text (String): Recognized speech text
        /voice/raw_result (String): Raw JSON result from Vosk (includes confidence)
    """
    
    def __init__(self):
        super().__init__('vosk_recognizer')
        
        # Declare parameters
        self.declare_parameter('model_path', '/root/vosk-models/vosk-model-small-en-us-0.15')
        self.declare_parameter('sample_rate', 16000)
        self.declare_parameter('device', None)  # None = default device
        
        # Get parameters
        model_path = self.get_parameter('model_path').value
        self.sample_rate = self.get_parameter('sample_rate').value
        device = self.get_parameter('device').value
        
        # Create publishers
        self.text_pub = self.create_publisher(String, '/voice/recognized_text', 10)
        self.raw_pub = self.create_publisher(String, '/voice/raw_result', 10)
        
        # Initialize Vosk model
        self.get_logger().info(f'Loading Vosk model from: {model_path}')
        try:
            self.model = Model(model_path)
            self.recognizer = KaldiRecognizer(self.model, self.sample_rate)
            self.get_logger().info('Vosk model loaded successfully!')
        except Exception as e:
            self.get_logger().error(f'Failed to load Vosk model: {e}')
            sys.exit(1)
        
        # Audio queue for thread-safe communication
        self.audio_queue = queue.Queue()
        
        # Start audio stream
        self.get_logger().info(f'Starting audio input (sample rate: {self.sample_rate} Hz)')
        try:
            self.stream = sd.RawInputStream(
                samplerate=self.sample_rate,
                blocksize=8000,
                device=device,
                dtype='int16',
                channels=1,
                callback=self.audio_callback
            )
            self.stream.start()
            self.get_logger().info('Audio stream started. Listening for commands...')
        except Exception as e:
            self.get_logger().error(f'Failed to start audio stream: {e}')
            self.get_logger().info('Available audio devices:')
            self.get_logger().info(str(sd.query_devices()))
            sys.exit(1)
        
        # Create timer to process audio
        self.create_timer(0.1, self.process_audio)
        
        self.get_logger().info('=== Vosk Recognizer Ready ===')
        self.get_logger().info('Speak commands like: "forward", "turn left", "stop"')
    
    def audio_callback(self, indata, frames, time, status):
        """Callback for audio input - runs in separate thread"""
        if status:
            self.get_logger().warn(f'Audio status: {status}')
        self.audio_queue.put(bytes(indata))
    
    def process_audio(self):
        """Process audio from queue and perform recognition"""
        try:
            # Get all available audio data
            data = b''
            while not self.audio_queue.empty():
                data += self.audio_queue.get()
            
            if not data:
                return
            
            # Feed to recognizer
            if self.recognizer.AcceptWaveform(data):
                # Final result (end of utterance)
                result = json.loads(self.recognizer.Result())
                self.handle_result(result, final=True)
            else:
                # Partial result (still speaking)
                result = json.loads(self.recognizer.PartialResult())
                self.handle_result(result, final=False)
                
        except Exception as e:
            self.get_logger().error(f'Error processing audio: {e}')
    
    def handle_result(self, result, final=False):
        """Handle recognition result"""
        # Extract text
        text = result.get('text', '').strip()
        
        if not text:
            return
        
        # Only publish final results to avoid spam
        if final:
            self.get_logger().info(f'Recognized: "{text}"')
            
            # Publish recognized text
            msg = String()
            msg.data = text
            self.text_pub.publish(msg)
            
            # Publish raw result (includes confidence if available)
            raw_msg = String()
            raw_msg.data = json.dumps(result)
            self.raw_pub.publish(raw_msg)
    
    def destroy_node(self):
        """Clean up resources"""
        self.get_logger().info('Shutting down Vosk recognizer...')
        if hasattr(self, 'stream'):
            self.stream.stop()
            self.stream.close()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = VoskRecognizer()
    
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()