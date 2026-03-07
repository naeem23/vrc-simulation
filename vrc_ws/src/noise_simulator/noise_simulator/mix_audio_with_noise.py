#!/usr/bin/env python3
"""
Mix Audio with Noise
Adds background noise to clean audio at specified SNR levels.

Author: VRC Group 2
Date: February 2026
"""

import numpy as np
from scipy.io import wavfile
import os
import argparse
import json


class AudioNoiseMixer:
    """Mix clean audio with background noise at specific SNR levels"""
    
    def __init__(self):
        pass
    
    def calculate_snr(self, signal, noise):
        """Calculate current SNR in dB"""
        signal_power = np.mean(signal ** 2)
        noise_power = np.mean(noise ** 2)
        
        if noise_power == 0:
            return float('inf')
        
        snr = 10 * np.log10(signal_power / noise_power)
        return snr
    
    def add_noise_at_snr(self, clean_signal, noise_signal, target_snr_db):
        """
        Add noise to signal at specified SNR level.
        
        Args:
            clean_signal: Clean audio signal (numpy array)
            noise_signal: Noise signal (numpy array)
            target_snr_db: Target SNR in decibels
        
        Returns:
            Noisy signal, actual SNR achieved
        """
        # Ensure noise is at least as long as signal
        if len(noise_signal) < len(clean_signal):
            # Repeat noise if too short
            reps = int(np.ceil(len(clean_signal) / len(noise_signal)))
            noise_signal = np.tile(noise_signal, reps)
        
        # Extract noise segment of same length as signal
        start_idx = np.random.randint(0, len(noise_signal) - len(clean_signal) + 1)
        noise_segment = noise_signal[start_idx:start_idx + len(clean_signal)]
        
        # Calculate signal and noise power
        signal_power = np.mean(clean_signal ** 2)
        noise_power = np.mean(noise_segment ** 2)
        
        # Calculate required scaling factor for target SNR
        target_snr_linear = 10 ** (target_snr_db / 10)
        required_noise_power = signal_power / target_snr_linear
        
        # Scale noise to achieve target SNR
        if noise_power > 0:
            scaling_factor = np.sqrt(required_noise_power / noise_power)
        else:
            scaling_factor = 0
        
        scaled_noise = noise_segment * scaling_factor
        
        # Mix signal and noise
        noisy_signal = clean_signal + scaled_noise
        
        # Verify achieved SNR
        actual_snr = self.calculate_snr(clean_signal, scaled_noise)
        
        return noisy_signal, actual_snr
    
    def normalize_audio(self, audio, target_level=0.8):
        """Normalize audio to prevent clipping"""
        max_val = np.max(np.abs(audio))
        if max_val > 0:
            audio = audio * (target_level / max_val)
        return audio
    
    def mix_file(self, clean_path, noise_path, output_path, snr_db):
        """
        Mix a clean audio file with noise file at specified SNR.
        
        Args:
            clean_path: Path to clean audio file
            noise_path: Path to noise file
            output_path: Path to save mixed audio
            snr_db: Target SNR in dB
        
        Returns:
            Dictionary with mixing statistics
        """
        # Load audio files
        clean_sr, clean_audio = wavfile.read(clean_path)
        noise_sr, noise_audio = wavfile.read(noise_path)
        
        # Check sample rates match
        if clean_sr != noise_sr:
            raise ValueError(f"Sample rate mismatch: clean={clean_sr}, noise={noise_sr}")
        
        # Convert to float
        clean_float = clean_audio.astype(float) / 32768.0
        noise_float = noise_audio.astype(float) / 32768.0
        
        # Mix at target SNR
        noisy_float, actual_snr = self.add_noise_at_snr(clean_float, noise_float, snr_db)
        
        # Normalize to prevent clipping
        noisy_normalized = self.normalize_audio(noisy_float)
        
        # Convert back to int16
        noisy_int16 = (noisy_normalized * 32767).astype(np.int16)
        
        # Save mixed audio
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        wavfile.write(output_path, clean_sr, noisy_int16)
        
        # Return statistics
        stats = {
            'clean_file': clean_path,
            'noise_file': noise_path,
            'output_file': output_path,
            'target_snr_db': snr_db,
            'actual_snr_db': round(actual_snr, 2),
            'sample_rate': clean_sr,
            'duration_sec': len(clean_audio) / clean_sr
        }
        
        return stats
    
    def batch_mix(self, clean_files, noise_files, output_dir, snr_levels):
        """
        Create multiple noisy versions of clean files.
        
        Args:
            clean_files: List of clean audio file paths
            noise_files: Dictionary of {noise_type: noise_file_path}
            output_dir: Output directory
            snr_levels: List of SNR levels to test
        
        Returns:
            List of statistics for all mixed files
        """
        all_stats = []
        
        for clean_file in clean_files:
            clean_name = os.path.splitext(os.path.basename(clean_file))[0]
            
            for noise_type, noise_file in noise_files.items():
                for snr_db in snr_levels:
                    # Create output filename
                    output_filename = f"{clean_name}_{noise_type}_snr{snr_db}db.wav"
                    output_path = os.path.join(output_dir, output_filename)
                    
                    try:
                        stats = self.mix_file(clean_file, noise_file, output_path, snr_db)
                        all_stats.append(stats)
                        
                        print(f"✓ Created: {output_filename} "
                              f"(target: {snr_db} dB, actual: {stats['actual_snr_db']} dB)")
                    
                    except Exception as e:
                        print(f"✗ Error mixing {clean_name} with {noise_type}: {e}")
        
        return all_stats


def main():
    parser = argparse.ArgumentParser(description='Mix audio files with noise at specific SNR')
    parser.add_argument('--clean-dir', type=str, required=True,
                        help='Directory containing clean audio files')
    parser.add_argument('--noise-dir', type=str, required=True,
                        help='Directory containing noise files')
    parser.add_argument('--output-dir', type=str, default='/root/test_data',
                        help='Output directory for mixed files')
    parser.add_argument('--snr-levels', nargs='+', type=int,
                        default=[20, 10, 0, -5],
                        help='SNR levels to test (dB)')
    parser.add_argument('--stats-file', type=str, default=None,
                        help='Save mixing statistics to JSON file')
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("Audio Noise Mixer - VRC Project")
    print("=" * 60)
    print()
    
    # Find clean files
    clean_files = []
    for f in os.listdir(args.clean_dir):
        if f.endswith('.wav'):
            clean_files.append(os.path.join(args.clean_dir, f))
    
    print(f"Found {len(clean_files)} clean audio files")
    
    # Find noise files
    noise_files = {}
    for f in os.listdir(args.noise_dir):
        if f.endswith('_noise.wav'):
            noise_type = f.replace('_noise.wav', '')
            noise_files[noise_type] = os.path.join(args.noise_dir, f)
    
    print(f"Found {len(noise_files)} noise types: {list(noise_files.keys())}")
    print(f"SNR levels: {args.snr_levels} dB")
    print()
    
    # Mix audio
    mixer = AudioNoiseMixer()
    stats = mixer.batch_mix(clean_files, noise_files, args.output_dir, args.snr_levels)
    
    print()
    print("=" * 60)
    print(f"✓ Created {len(stats)} mixed audio files in: {args.output_dir}")
    
    # Save statistics
    if args.stats_file:
        stats_path = args.stats_file
        os.makedirs(os.path.dirname(stats_path), exist_ok=True)
        with open(stats_path, 'w') as f:
            json.dump(stats, f, indent=2)
        print(f"✓ Statistics saved to: {stats_path}")
    
    print("=" * 60)


if __name__ == '__main__':
    main()