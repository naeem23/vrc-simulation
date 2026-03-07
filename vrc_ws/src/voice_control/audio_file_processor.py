"""
Audio File Processor - Process pre-recorded voice commands
Use this to test with audio files instead of live microphone.

Author: VRC Group 2
Date: February 2026
"""

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import json
import wave
from vosk import Model, KaldiRecognizer
import sys
import os


class AudioFileProcessor(Node):
    """
    Process pre-recorded audio files for voice recognition testing.
    """
    
    def __init__(self):
        super().__init__('audio_file_processor')
        
        # Parameters
        self.declare_parameter('model_path', '/root/vosk-models/vosk-model-small-en-us-0.15')
        self.declare_parameter('audio_folder', '/root/audio_samples')
        
        model_path = self.get_parameter('model_path').value
        self.audio_folder = self.get_parameter('audio_folder').value
        
        # Publishers
        self.text_pub = self.create_publisher(String, '/voice/recognized_text', 10)
        self.raw_pub = self.create_publisher(String, '/voice/raw_result', 10)
        
        # Load model
        self.get_logger().info(f'Loading Vosk model from: {model_path}')
        try:
            self.model = Model(model_path)
            self.get_logger().info('✓ Model loaded successfully!')
        except Exception as e:
            self.get_logger().error(f'Failed to load model: {e}')
            sys.exit(1)
        
        self.get_logger().info('=== Audio File Processor Ready ===')
        self.get_logger().info(f'Monitoring folder: {self.audio_folder}')
        self.get_logger().info('Place .wav files (16kHz, mono) in the folder to process them')
        
        # Timer to check for new files
        self.processed_files = set()
        self.create_timer(1.0, self.check_for_files)
    
    def check_for_files(self):
        """Check audio folder for new .wav files"""
        if not os.path.exists(self.audio_folder):
            return
        
        wav_files = [f for f in os.listdir(self.audio_folder) if f.endswith('.wav')]
        
        for filename in wav_files:
            filepath = os.path.join(self.audio_folder, filename)
            
            if filepath not in self.processed_files:
                self.get_logger().info(f'Processing: {filename}')
                self.process_audio_file(filepath)
                self.processed_files.add(filepath)
    
    def process_audio_file(self, filepath):
        """Process a single audio file"""
        try:
            # Open WAV file
            wf = wave.open(filepath, "rb")
            
            # Check format
            if wf.getnchannels() != 1:
                self.get_logger().error(f'Audio must be mono (1 channel), got {wf.getnchannels()}')
                return
            
            sample_rate = wf.getframerate()
            self.get_logger().info(f'Sample rate: {sample_rate} Hz')
            
            # Create recognizer for this sample rate
            recognizer = KaldiRecognizer(self.model, sample_rate)
            
            # Process audio
            while True:
                data = wf.readframes(4000)
                if len(data) == 0:
                    break
                recognizer.AcceptWaveform(data)
            
            # Get final result
            result = json.loads(recognizer.FinalResult())
            text = result.get('text', '').strip()
            
            if text:
                self.get_logger().info(f'✓ Recognized: "{text}"')
                
                # Publish
                msg = String()
                msg.data = text
                self.text_pub.publish(msg)
                
                raw_msg = String()
                raw_msg.data = json.dumps(result)
                self.raw_pub.publish(raw_msg)
            else:
                self.get_logger().warn('No speech detected in file')
            
            wf.close()
            
        except Exception as e:
            self.get_logger().error(f'Error processing {filepath}: {e}')


def main(args=None):
    rclpy.init(args=args)
    node = AudioFileProcessor()
    
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()