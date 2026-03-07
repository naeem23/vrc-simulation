"""
Generate Noise Samples
Creates synthetic background noise for testing (office, street, machine, crowd).

Author: VRC Group 2
Date: February 2026
"""

import numpy as np
from scipy.io import wavfile
import os
import argparse


class NoiseGenerator:
    """Generate different types of background noise"""
    
    def __init__(self, sample_rate=16000, duration=60):
        """
        Args:
            sample_rate: Audio sample rate (Hz)
            duration: Duration of noise clip (seconds)
        """
        self.sample_rate = sample_rate
        self.duration = duration
        self.num_samples = sample_rate * duration
    
    def generate_white_noise(self):
        """Generate white noise (all frequencies equal)"""
        return np.random.randn(self.num_samples) * 0.1
    
    def generate_pink_noise(self):
        """Generate pink noise (1/f noise, more natural)"""
        # Generate white noise
        white = np.random.randn(self.num_samples)
        
        # Apply 1/f filter in frequency domain
        freqs = np.fft.rfftfreq(self.num_samples)
        freqs[0] = 1  # Avoid division by zero
        
        # 1/f spectrum
        spectrum = np.fft.rfft(white) / np.sqrt(freqs)
        
        # Convert back to time domain
        pink = np.fft.irfft(spectrum, n=self.num_samples)
        
        # Normalize
        pink = pink / np.max(np.abs(pink)) * 0.1
        return pink
    
    def generate_office_noise(self):
        """
        Simulate office environment:
        - Low frequency hum (AC, computer fans)
        - Occasional keyboard clicks
        - Distant conversation murmur
        """
        # Base: pink noise (general office ambience)
        noise = self.generate_pink_noise() * 0.3
        
        # Add low-frequency hum (60 Hz AC hum)
        t = np.linspace(0, self.duration, self.num_samples)
        hum = 0.05 * np.sin(2 * np.pi * 60 * t)
        hum += 0.02 * np.sin(2 * np.pi * 120 * t)  # Harmonic
        
        # Add random keyboard clicks
        num_clicks = int(self.duration * 2)  # ~2 clicks per second
        for _ in range(num_clicks):
            click_pos = np.random.randint(0, self.num_samples - 100)
            click = np.random.randn(100) * 0.15
            click *= np.exp(-np.arange(100) / 20)  # Decay
            noise[click_pos:click_pos+100] += click
        
        return noise + hum
    
    def generate_street_noise(self):
        """
        Simulate street environment:
        - Low frequency rumble (traffic)
        - Occasional car passes
        - Wind
        """
        # Base: pink noise (wind, distant sounds)
        noise = self.generate_pink_noise() * 0.4
        
        # Low frequency traffic rumble
        t = np.linspace(0, self.duration, self.num_samples)
        rumble = 0.1 * np.sin(2 * np.pi * 30 * t + np.random.randn(self.num_samples) * 0.5)
        
        # Add car passes (3-5 during the clip)
        num_cars = np.random.randint(3, 6)
        for _ in range(num_cars):
            car_start = np.random.randint(0, self.num_samples - self.sample_rate * 3)
            car_duration = self.sample_rate * 2  # 2 second pass
            
            # Doppler effect simulation (frequency sweep)
            car_freqs = np.linspace(200, 80, car_duration)
            car_t = np.arange(car_duration) / self.sample_rate
            car_sound = 0.2 * np.sin(2 * np.pi * car_freqs * car_t)
            
            # Fade in/out
            envelope = np.concatenate([
                np.linspace(0, 1, car_duration // 4),
                np.ones(car_duration // 2),
                np.linspace(1, 0, car_duration // 4)
            ])
            car_sound *= envelope
            
            noise[car_start:car_start+car_duration] += car_sound[:car_duration]
        
        return noise + rumble
    
    def generate_machine_noise(self):
        """
        Simulate industrial/machine environment:
        - Constant motor hum
        - Mechanical vibrations
        - Occasional clanks
        """
        # Base: white noise (mechanical vibrations)
        noise = self.generate_white_noise() * 0.2
        
        # Motor hum (multiple frequencies)
        t = np.linspace(0, self.duration, self.num_samples)
        motor = 0.15 * np.sin(2 * np.pi * 100 * t)  # Primary motor frequency
        motor += 0.08 * np.sin(2 * np.pi * 200 * t)  # Harmonic
        motor += 0.04 * np.sin(2 * np.pi * 300 * t)  # Second harmonic
        
        # Add random phase modulation (motor not perfectly stable)
        phase_mod = np.cumsum(np.random.randn(self.num_samples) * 0.001)
        motor *= (1 + 0.1 * np.sin(phase_mod))
        
        # Occasional mechanical clanks
        num_clanks = int(self.duration * 0.5)  # ~1 every 2 seconds
        for _ in range(num_clanks):
            clank_pos = np.random.randint(0, self.num_samples - 200)
            clank = np.random.randn(200) * 0.3
            clank *= np.exp(-np.arange(200) / 30)  # Quick decay
            noise[clank_pos:clank_pos+200] += clank
        
        return noise + motor
    
    def generate_crowd_noise(self):
        """
        Simulate crowd environment:
        - Multiple overlapping voices
        - General chatter
        - Occasional laughter
        """
        # Base: pink noise (general crowd murmur)
        noise = self.generate_pink_noise() * 0.5
        
        # Add speech-like formants (simplified)
        t = np.linspace(0, self.duration, self.num_samples)
        
        # Simulate multiple people talking (varying pitch)
        for _ in range(8):  # 8 "speakers"
            pitch = np.random.randint(80, 250)  # Varying fundamental frequency
            voice = 0.08 * np.sin(2 * np.pi * pitch * t)
            
            # Add formants (vowel-like resonances)
            formant1 = 0.05 * np.sin(2 * np.pi * np.random.randint(600, 900) * t)
            formant2 = 0.03 * np.sin(2 * np.pi * np.random.randint(1000, 1400) * t)
            
            # Random amplitude modulation (speech rhythm)
            rhythm = np.abs(np.sin(2 * np.pi * np.random.uniform(2, 5) * t))
            
            noise += (voice + formant1 + formant2) * rhythm
        
        # Add occasional laughter bursts
        num_laughs = np.random.randint(2, 5)
        for _ in range(num_laughs):
            laugh_pos = np.random.randint(0, self.num_samples - self.sample_rate)
            laugh_duration = self.sample_rate // 2  # 0.5 seconds
            laugh = np.random.randn(laugh_duration) * 0.2
            laugh *= np.sin(np.linspace(0, np.pi, laugh_duration))  # Envelope
            noise[laugh_pos:laugh_pos+laugh_duration] += laugh
        
        return noise
    
    def save_noise(self, noise_type, output_dir):
        """Generate and save a noise sample"""
        generators = {
            'white': self.generate_white_noise,
            'pink': self.generate_pink_noise,
            'office': self.generate_office_noise,
            'street': self.generate_street_noise,
            'machine': self.generate_machine_noise,
            'crowd': self.generate_crowd_noise,
        }
        
        if noise_type not in generators:
            raise ValueError(f"Unknown noise type: {noise_type}")
        
        print(f"Generating {noise_type} noise...")
        noise = generators[noise_type]()
        
        # Normalize to prevent clipping
        noise = noise / np.max(np.abs(noise)) * 0.8
        
        # Convert to 16-bit integer
        noise_int16 = (noise * 32767).astype(np.int16)
        
        # Save
        os.makedirs(output_dir, exist_ok=True)
        output_path = os.path.join(output_dir, f'{noise_type}_noise.wav')
        wavfile.write(output_path, self.sample_rate, noise_int16)
        
        print(f"✓ Saved: {output_path}")
        print(f"  Duration: {self.duration}s, Sample rate: {self.sample_rate} Hz")
        return output_path


def main():
    parser = argparse.ArgumentParser(description='Generate background noise samples')
    parser.add_argument('--output-dir', type=str, default='/root/noise_data',
                        help='Output directory for noise files')
    parser.add_argument('--duration', type=int, default=60,
                        help='Duration of each noise clip (seconds)')
    parser.add_argument('--sample-rate', type=int, default=16000,
                        help='Audio sample rate (Hz)')
    parser.add_argument('--types', nargs='+', 
                        default=['office', 'street', 'machine', 'crowd'],
                        help='Noise types to generate')
    
    args = parser.parse_args()
    
    print("=" * 50)
    print("Noise Sample Generator - VRC Project")
    print("=" * 50)
    print()
    
    generator = NoiseGenerator(
        sample_rate=args.sample_rate,
        duration=args.duration
    )
    
    for noise_type in args.types:
        try:
            generator.save_noise(noise_type, args.output_dir)
        except Exception as e:
            print(f"✗ Error generating {noise_type}: {e}")
    
    print()
    print("=" * 50)
    print(f"✓ All noise samples generated in: {args.output_dir}")
    print("=" * 50)


if __name__ == '__main__':
    main()