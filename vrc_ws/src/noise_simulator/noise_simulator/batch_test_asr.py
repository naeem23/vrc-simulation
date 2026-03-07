#!/usr/bin/env python3
"""
Batch ASR Testing
Automatically test ASR performance on multiple audio files and collect metrics.

Author: VRC Group 2
Date: February 2026
"""

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import json
import os
import time
import wave
from vosk import Model, KaldiRecognizer
import argparse
from datetime import datetime
import csv


class BatchASRTester(Node):
    """Batch test ASR system and collect performance metrics"""
    
    def __init__(self, model_path, test_files, output_dir):
        super().__init__('batch_asr_tester')
        
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
        
        # Load Vosk model
        self.get_logger().info(f'Loading model: {model_path}')
        try:
            self.model = Model(model_path)
            self.get_logger().info('✓ Model loaded')
        except Exception as e:
            self.get_logger().error(f'Failed to load model: {e}')
            raise
        
        # Test files with ground truth
        self.test_files = test_files  # List of (filepath, ground_truth_text, metadata)
        
        # Results storage
        self.results = []
    
    def recognize_file(self, audio_path):
        """
        Recognize speech in audio file.
        
        Returns:
            (recognized_text, confidence, latency_ms)
        """
        try:
            # Open audio file
            wf = wave.open(audio_path, "rb")
            
            if wf.getnchannels() != 1:
                self.get_logger().error(f'Audio must be mono, got {wf.getnchannels()} channels')
                return None, 0.0, 0.0
            
            sample_rate = wf.getframerate()
            
            # Create recognizer
            recognizer = KaldiRecognizer(self.model, sample_rate)
            recognizer.SetWords(True)  # Get word-level info
            
            # Process audio and measure time
            start_time = time.time()
            
            while True:
                data = wf.readframes(4000)
                if len(data) == 0:
                    break
                recognizer.AcceptWaveform(data)
            
            # Get final result
            result = json.loads(recognizer.FinalResult())
            
            end_time = time.time()
            latency_ms = (end_time - start_time) * 1000
            
            # Extract text and confidence
            text = result.get('text', '').strip()
            
            # Calculate average confidence if available
            confidence = 0.0
            if 'result' in result:
                word_confs = [w.get('conf', 0.0) for w in result['result']]
                if word_confs:
                    confidence = sum(word_confs) / len(word_confs)
            
            wf.close()
            
            return text, confidence, latency_ms
        
        except Exception as e:
            self.get_logger().error(f'Error recognizing {audio_path}: {e}')
            return None, 0.0, 0.0
    
    def calculate_wer(self, reference, hypothesis):
        """
        Calculate Word Error Rate (WER).
        
        WER = (S + D + I) / N
        S = substitutions, D = deletions, I = insertions, N = words in reference
        """
        ref_words = reference.lower().split()
        hyp_words = hypothesis.lower().split()
        
        # Simple Levenshtein distance
        d = [[0] * (len(hyp_words) + 1) for _ in range(len(ref_words) + 1)]
        
        for i in range(len(ref_words) + 1):
            d[i][0] = i
        for j in range(len(hyp_words) + 1):
            d[0][j] = j
        
        for i in range(1, len(ref_words) + 1):
            for j in range(1, len(hyp_words) + 1):
                if ref_words[i-1] == hyp_words[j-1]:
                    d[i][j] = d[i-1][j-1]
                else:
                    substitution = d[i-1][j-1] + 1
                    insertion = d[i][j-1] + 1
                    deletion = d[i-1][j] + 1
                    d[i][j] = min(substitution, insertion, deletion)
        
        if len(ref_words) == 0:
            return 0.0 if len(hyp_words) == 0 else float('inf')
        
        wer = d[len(ref_words)][len(hyp_words)] / len(ref_words)
        return wer
    
    def calculate_accuracy(self, reference, hypothesis):
        """Calculate word-level accuracy"""
        ref_words = set(reference.lower().split())
        hyp_words = set(hypothesis.lower().split())
        
        if len(ref_words) == 0:
            return 1.0 if len(hyp_words) == 0 else 0.0
        
        correct = len(ref_words.intersection(hyp_words))
        accuracy = correct / len(ref_words)
        return accuracy
    
    def run_tests(self):
        """Run all tests and collect results"""
        self.get_logger().info('=' * 60)
        self.get_logger().info(f'Starting batch testing on {len(self.test_files)} files...')
        self.get_logger().info('=' * 60)
        
        for i, (audio_path, ground_truth, metadata) in enumerate(self.test_files, 1):
            filename = os.path.basename(audio_path)
            self.get_logger().info(f'\n[{i}/{len(self.test_files)}] Testing: {filename}')
            
            # Recognize
            recognized, confidence, latency = self.recognize_file(audio_path)
            
            if recognized is None:
                self.get_logger().error(f'  ✗ Recognition failed')
                continue
            
            # Calculate metrics
            wer = self.calculate_wer(ground_truth, recognized)
            accuracy = self.calculate_accuracy(ground_truth, recognized)
            is_correct = (recognized.lower() == ground_truth.lower())
            
            # Log results
            self.get_logger().info(f'  Ground truth: "{ground_truth}"')
            self.get_logger().info(f'  Recognized:   "{recognized}"')
            self.get_logger().info(f'  Correct: {is_correct}')
            self.get_logger().info(f'  WER: {wer:.2%}')
            self.get_logger().info(f'  Accuracy: {accuracy:.2%}')
            self.get_logger().info(f'  Confidence: {confidence:.3f}')
            self.get_logger().info(f'  Latency: {latency:.1f} ms')
            
            # Store result
            result = {
                'filename': filename,
                'ground_truth': ground_truth,
                'recognized': recognized,
                'is_correct': is_correct,
                'wer': wer,
                'accuracy': accuracy,
                'confidence': confidence,
                'latency_ms': latency,
                **metadata  # Include SNR, noise type, etc.
            }
            self.results.append(result)
        
        return self.results
    
    def save_results(self):
        """Save results to CSV and JSON"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        # Save CSV
        csv_path = os.path.join(self.output_dir, f'results_{timestamp}.csv')
        if self.results:
            keys = self.results[0].keys()
            with open(csv_path, 'w', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=keys)
                writer.writeheader()
                writer.writerows(self.results)
            self.get_logger().info(f'✓ Results saved to: {csv_path}')
        
        # Save JSON
        json_path = os.path.join(self.output_dir, f'results_{timestamp}.json')
        with open(json_path, 'w') as f:
            json.dump(self.results, f, indent=2)
        self.get_logger().info(f'✓ Results saved to: {json_path}')
        
        return csv_path, json_path
    
    def print_summary(self):
        """Print summary statistics"""
        if not self.results:
            self.get_logger().warn('No results to summarize')
            return
        
        # Overall statistics
        total = len(self.results)
        correct = sum(1 for r in self.results if r['is_correct'])
        avg_wer = sum(r['wer'] for r in self.results) / total
        avg_accuracy = sum(r['accuracy'] for r in self.results) / total
        avg_confidence = sum(r['confidence'] for r in self.results) / total
        avg_latency = sum(r['latency_ms'] for r in self.results) / total
        
        self.get_logger().info('\n' + '=' * 60)
        self.get_logger().info('SUMMARY STATISTICS')
        self.get_logger().info('=' * 60)
        self.get_logger().info(f'Total tests: {total}')
        self.get_logger().info(f'Correct: {correct}/{total} ({correct/total:.2%})')
        self.get_logger().info(f'Average WER: {avg_wer:.2%}')
        self.get_logger().info(f'Average Accuracy: {avg_accuracy:.2%}')
        self.get_logger().info(f'Average Confidence: {avg_confidence:.3f}')
        self.get_logger().info(f'Average Latency: {avg_latency:.1f} ms')
        
        # Group by SNR if available
        if 'snr_db' in self.results[0]:
            self.get_logger().info('\nPerformance by SNR:')
            snr_groups = {}
            for r in self.results:
                snr = r['snr_db']
                if snr not in snr_groups:
                    snr_groups[snr] = []
                snr_groups[snr].append(r)
            
            for snr in sorted(snr_groups.keys(), reverse=True):
                group = snr_groups[snr]
                group_correct = sum(1 for r in group if r['is_correct'])
                group_accuracy = sum(r['accuracy'] for r in group) / len(group)
                self.get_logger().info(f'  SNR {snr} dB: {group_correct}/{len(group)} correct ({group_accuracy:.2%} accuracy)')
        
        # Group by noise type if available
        if 'noise_type' in self.results[0]:
            self.get_logger().info('\nPerformance by Noise Type:')
            noise_groups = {}
            for r in self.results:
                noise = r['noise_type']
                if noise not in noise_groups:
                    noise_groups[noise] = []
                noise_groups[noise].append(r)
            
            for noise in sorted(noise_groups.keys()):
                group = noise_groups[noise]
                group_correct = sum(1 for r in group if r['is_correct'])
                group_accuracy = sum(r['accuracy'] for r in group) / len(group)
                self.get_logger().info(f'  {noise}: {group_correct}/{len(group)} correct ({group_accuracy:.2%} accuracy)')
        
        self.get_logger().info('=' * 60)


def load_test_manifest(manifest_path):
    """
    Load test file manifest.
    
    Expected format (JSON):
    [
        {
            "audio_path": "/path/to/forward_office_snr20db.wav",
            "ground_truth": "forward",
            "noise_type": "office",
            "snr_db": 20
        },
        ...
    ]
    """
    with open(manifest_path, 'r') as f:
        manifest = json.load(f)
    
    test_files = []
    for item in manifest:
        audio_path = item['audio_path']
        ground_truth = item['ground_truth']
        metadata = {k: v for k, v in item.items() if k not in ['audio_path', 'ground_truth']}
        test_files.append((audio_path, ground_truth, metadata))
    
    return test_files


def main(args=None):
    parser = argparse.ArgumentParser(description='Batch test ASR system')
    parser.add_argument('--model-path', type=str, 
                        default='/root/vosk-models/vosk-model-small-en-us-0.15',
                        help='Path to Vosk model')
    parser.add_argument('--manifest', type=str, required=True,
                        help='Test manifest JSON file')
    parser.add_argument('--output-dir', type=str, default='/root/test_results',
                        help='Output directory for results')
    
    cmd_args = parser.parse_args()
    
    # Load test files
    print("Loading test manifest...")
    test_files = load_test_manifest(cmd_args.manifest)
    print(f"Loaded {len(test_files)} test cases")
    
    # Initialize ROS
    rclpy.init(args=args)
    
    # Create tester
    tester = BatchASRTester(cmd_args.model_path, test_files, cmd_args.output_dir)
    
    try:
        # Run tests
        tester.run_tests()
        
        # Save results
        tester.save_results()
        
        # Print summary
        tester.print_summary()
    
    except KeyboardInterrupt:
        pass
    finally:
        tester.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()