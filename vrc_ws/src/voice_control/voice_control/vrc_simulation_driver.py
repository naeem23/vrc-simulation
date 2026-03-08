#!/usr/bin/env python3
"""
vrc_simulation_driver.py
────────────────────────
THE BRIDGE NODE — reads WAV test files, optionally enhances them,
runs Vosk ASR, and publishes results to /voice/raw_result so the
safety layer can consume them and drive the robot.

This node replaces the microphone in the Docker environment.

Architecture:
    test_data/*.wav
        → (optional) audio_enhancer.enhance_audio()
        → Vosk ASR
        → /voice/raw_result  (JSON: text, confidence, snr_db, noise_type, filename)
        → /voice/recognized_text  (plain String, for compatibility)

Parameters:
    test_data_dir        (str)   — folder containing noisy WAV files
    manifest_file        (str)   — JSON manifest from batch_test_asr (optional)
    model_path           (str)   — path to Vosk model directory
    delay_between_cmds   (float) — seconds to wait between files (default 3.0)
    enable_enhancement   (bool)  — apply audio_enhancer before ASR (default True)
    mode                 (str)   — 'baseline' | 'enhanced' | 'full'
                                   baseline: no enhancement, publish direct to /cmd_vel bypass
                                   enhanced: enhancement only, publish to /voice/raw_result
                                   full:     enhancement + safety layer (default)
    loop                 (bool)  — loop through files forever (default False)
    file_pattern         (str)   — glob pattern to filter WAV files (default '*.wav')

Publishes:
    /voice/raw_result        (std_msgs/String) — JSON payload for safety layer
    /voice/recognized_text   (std_msgs/String) — plain text for compatibility
    /voice/driver_status     (std_msgs/String) — progress / status messages

In 'baseline' mode, also publishes directly to:
    /cmd_vel  (geometry_msgs/Twist) — bypasses safety layer entirely

Author: VRC Group 2
Date: March 2026
"""

import os
import sys
import json
import wave
import glob
import time
import re
import threading
from pathlib import Path
from typing import Optional, List, Dict, Tuple

import numpy as np

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

try:
    from geometry_msgs.msg import Twist
    HAS_GEOMETRY = True
except ImportError:
    HAS_GEOMETRY = False

# ── Vosk ──────────────────────────────────────────────────────────────────────
try:
    from vosk import Model, KaldiRecognizer
    HAS_VOSK = True
except ImportError:
    HAS_VOSK = False
    print("[WARN] Vosk not installed — ASR will be unavailable.")

# ── audio_enhancer (from noise_simulator package) ─────────────────────────────
try:
    # Try importing from the installed ROS 2 package first
    from noise_simulator.audio_enhancer import enhance_audio, load_wav
    HAS_ENHANCER = True
except ImportError:
    try:
        # Fallback: try importing from Python path directly
        sys.path.insert(0, '/root/vrc_ws/src/noise_simulator')
        from noise_simulator.audio_enhancer import enhance_audio, load_wav
        HAS_ENHANCER = True
    except ImportError:
        try:
            # Last resort: load from absolute path
            import importlib.util
            _spec = importlib.util.spec_from_file_location(
                "audio_enhancer",
                "/root/vrc_ws/src/noise_simulator/noise_simulator/audio_enhancer.py"
            )
            _mod = importlib.util.load_from_spec(_spec)
            _spec.loader.exec_module(_mod)
            enhance_audio = _mod.enhance_audio
            load_wav = _mod.load_wav
            HAS_ENHANCER = True
        except Exception:
            HAS_ENHANCER = False
            print("[WARN] audio_enhancer not found — enhancement disabled.")

# ── Command velocity mapping (baseline mode) ──────────────────────────────────
COMMAND_VELOCITIES = {
    "forward":     ( 0.20,  0.00),
    "go forward":  ( 0.20,  0.00),
    "backward":    (-0.20,  0.00),
    "go backward": (-0.20,  0.00),
    "left":        ( 0.00,  0.50),
    "turn left":   ( 0.00,  0.50),
    "right":       ( 0.00, -0.50),
    "turn right":  ( 0.00, -0.50),
    "stop":        ( 0.00,  0.00),
}

COMMAND_DURATION_SEC = 0.5   # how long to hold velocity before stopping


def parse_filename_metadata(filename: str) -> Dict:
    """
    Extract SNR level and noise type from a filename like:
        forward_1_office_snr10db.wav
        left_2_street_snr-5db.wav
        stop_3_clean.wav
    Returns dict with keys: command, take, noise_type, snr_db (or None)
    """
    stem = Path(filename).stem  # strip .wav
    meta = {"command": None, "take": None, "noise_type": None, "snr_db": None}

    # SNR pattern: snr10db, snr-5db, snr0db
    snr_match = re.search(r'snr(-?\d+)db', stem, re.IGNORECASE)
    if snr_match:
        meta["snr_db"] = int(snr_match.group(1))
        stem = stem[:snr_match.start()].rstrip('_')

    # Known noise types
    noise_types = ["office", "street", "machine", "crowd", "clean"]
    for nt in noise_types:
        if nt in stem.lower():
            meta["noise_type"] = nt
            stem = stem.lower().replace(nt, "").strip("_")
            break

    # Take number (last numeric segment)
    take_match = re.search(r'_(\d+)$', stem)
    if take_match:
        meta["take"] = int(take_match.group(1))
        stem = stem[:take_match.start()]

    # Remaining part is the command
    # Normalise underscores/spaces
    meta["command"] = stem.replace("_", " ").strip()

    return meta


class VRCSimulationDriver(Node):
    """
    Bridge node that feeds WAV files through the full VRC pipeline.
    """

    def __init__(self):
        super().__init__("vrc_simulation_driver")

        # ── declare parameters ────────────────────────────────────────────
        self.declare_parameter("test_data_dir",        "/root/vrc_ws/data/test_data")
        self.declare_parameter("manifest_file",        "")
        self.declare_parameter("model_path",           "/root/vosk-models/vosk-model-small-en-us-0.15")
        self.declare_parameter("delay_between_cmds",   3.0)
        self.declare_parameter("enable_enhancement",   True)
        self.declare_parameter("mode",                 "full")
        self.declare_parameter("loop",                 False)
        self.declare_parameter("file_pattern",         "*.wav")
        self.declare_parameter("enhanced_output_dir",  "/root/vrc_ws/data/enhanced_data")
        self.declare_parameter("save_enhanced",        True)

        # ── read parameters ────────────────────────────────────────────────
        self.test_data_dir    = self.get_parameter("test_data_dir").value
        self.manifest_file    = self.get_parameter("manifest_file").value
        self.model_path       = self.get_parameter("model_path").value
        self.delay            = self.get_parameter("delay_between_cmds").value
        self.enable_enh       = self.get_parameter("enable_enhancement").value
        self.mode             = self.get_parameter("mode").value.lower()
        self.loop             = self.get_parameter("loop").value
        self.file_pattern     = self.get_parameter("file_pattern").value
        self.enhanced_out_dir = self.get_parameter("enhanced_output_dir").value
        self.save_enhanced    = self.get_parameter("save_enhanced").value

        # Validate mode
        if self.mode not in ("baseline", "enhanced", "full"):
            self.get_logger().warn(
                f"Unknown mode '{self.mode}' — defaulting to 'full'."
            )
            self.mode = "full"

        # In baseline mode, enhancement is off by definition
        if self.mode == "baseline":
            self.enable_enh = False

        # Create enhanced output directory if needed
        if self.enable_enh and self.save_enhanced:
            os.makedirs(self.enhanced_out_dir, exist_ok=True)

        # ── publishers ────────────────────────────────────────────────────
        self.pub_raw    = self.create_publisher(String, "/voice/raw_result",      10)
        self.pub_text   = self.create_publisher(String, "/voice/recognized_text", 10)
        self.pub_status = self.create_publisher(String, "/voice/driver_status",   10)

        # Baseline mode: publish directly to /cmd_vel (bypass safety layer)
        if self.mode == "baseline" and HAS_GEOMETRY:
            self.pub_cmdvel = self.create_publisher(Twist, "/cmd_vel", 10)
        else:
            self.pub_cmdvel = None

        # ── load Vosk model ────────────────────────────────────────────────
        self.vosk_model = None
        if HAS_VOSK:
            self._load_vosk_model()
        else:
            self.get_logger().error("Vosk unavailable — cannot run ASR.")

        # ── collect WAV files ──────────────────────────────────────────────
        self.wav_files: List[str] = self._collect_wav_files()

        if not self.wav_files:
            self.get_logger().error(
                f"No WAV files found in '{self.test_data_dir}' "
                f"matching '{self.file_pattern}'. "
                f"Check the path and run noise_simulator first."
            )

        # ── metrics ───────────────────────────────────────────────────────
        self._total_processed = 0
        self._total_correct   = 0
        self._session_start   = time.time()

        # ── start processing in a background thread ────────────────────────
        self._processing_thread = threading.Thread(
            target=self._processing_loop, daemon=True
        )
        self._processing_thread.start()

        self.get_logger().info("=" * 60)
        self.get_logger().info("  VRC Simulation Driver — Bridge Node")
        self.get_logger().info("=" * 60)
        self.get_logger().info(f"  Mode:         {self.mode.upper()}")
        self.get_logger().info(f"  Enhancement:  {'ON' if self.enable_enh else 'OFF'}")
        self.get_logger().info(f"  Save enhanced:{'ON  → ' + self.enhanced_out_dir if self.enable_enh and self.save_enhanced else 'OFF'}")
        self.get_logger().info(f"  WAV files:    {len(self.wav_files)}")
        self.get_logger().info(f"  Delay:        {self.delay}s between commands")
        self.get_logger().info(f"  Loop:         {self.loop}")
        self.get_logger().info(f"  Vosk model:   {self.model_path}")
        self.get_logger().info("=" * 60)

    # ─────────────────────────────────────────────────────────────────────
    # Vosk model loading
    # ─────────────────────────────────────────────────────────────────────

    def _load_vosk_model(self):
        if not os.path.exists(self.model_path):
            self.get_logger().error(
                f"Vosk model not found at '{self.model_path}'. "
                f"Download it and update the model_path parameter."
            )
            return
        try:
            self.get_logger().info(f"Loading Vosk model from: {self.model_path}")
            self.vosk_model = Model(self.model_path)
            self.get_logger().info("✓ Vosk model loaded successfully.")
        except Exception as e:
            self.get_logger().error(f"Failed to load Vosk model: {e}")

    # ─────────────────────────────────────────────────────────────────────
    # File collection
    # ─────────────────────────────────────────────────────────────────────

    def _collect_wav_files(self) -> List[str]:
        """
        Collect WAV files either from manifest or by scanning test_data_dir.
        Returns a sorted list of absolute file paths.
        """
        files = []

        # If a manifest is provided, use its file list
        if self.manifest_file and os.path.exists(self.manifest_file):
            try:
                with open(self.manifest_file) as f:
                    manifest = json.load(f)
                # Manifest produced by batch_test_asr has key "test_files"
                # with list of dicts containing "audio_file" paths
                for entry in manifest.get("test_files", []):
                    fp = entry.get("audio_file", "")
                    if fp and os.path.exists(fp):
                        files.append(fp)
                self.get_logger().info(
                    f"Loaded {len(files)} files from manifest: {self.manifest_file}"
                )
                return sorted(files)
            except Exception as e:
                self.get_logger().warn(
                    f"Could not read manifest '{self.manifest_file}': {e}. "
                    f"Falling back to directory scan."
                )

        # Scan directory
        if not os.path.exists(self.test_data_dir):
            return []

        pattern = os.path.join(self.test_data_dir, "**", self.file_pattern)
        files = sorted(glob.glob(pattern, recursive=True))

        # Also try non-recursive if nothing found
        if not files:
            pattern = os.path.join(self.test_data_dir, self.file_pattern)
            files = sorted(glob.glob(pattern))

        return files

    # ─────────────────────────────────────────────────────────────────────
    # Audio loading + enhancement
    # ─────────────────────────────────────────────────────────────────────

    def _load_and_enhance(self, filepath: str) -> Tuple[Optional[np.ndarray], int]:
        """
        Load a WAV file and optionally apply noise enhancement.
        If save_enhanced=True, writes the enhanced file to enhanced_output_dir.
        Returns (audio_array_float32, sample_rate) or (None, 0) on error.
        """
        try:
            if HAS_ENHANCER:
                sr, audio = load_wav(filepath)
            else:
                import wave as wave_mod
                with wave_mod.open(filepath, "rb") as wf:
                    sr = wf.getframerate()
                    n_frames = wf.getnframes()
                    raw = wf.readframes(n_frames)
                    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0

            if self.enable_enh and HAS_ENHANCER:
                enhanced = enhance_audio(audio, sr)

                # Save enhanced file if requested
                if self.save_enhanced:
                    from noise_simulator.audio_enhancer import save_wav as _save_wav
                    filename     = os.path.basename(filepath)
                    stem, ext    = os.path.splitext(filename)
                    out_filename = f"{stem}_enhanced{ext}"
                    out_path     = os.path.join(self.enhanced_out_dir, out_filename)
                    _save_wav(out_path, sr, enhanced)

                return enhanced, sr

            return audio, sr

        except Exception as e:
            self.get_logger().error(f"Error loading '{filepath}': {e}")
            return None, 0

    # ─────────────────────────────────────────────────────────────────────
    # Vosk ASR on numpy array
    # ─────────────────────────────────────────────────────────────────────

    def _run_asr(self, audio: np.ndarray, sr: int) -> Tuple[str, float]:
        """
        Run Vosk ASR on a float32 audio array.
        Returns (recognized_text, confidence_score).
        confidence_score is in [0, 1]; 0.0 if unavailable.
        """
        if self.vosk_model is None:
            return "", 0.0

        try:
            # Vosk needs int16 bytes
            audio_int16 = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)
            recognizer  = KaldiRecognizer(self.vosk_model, sr)
            recognizer.SetWords(True)   # enables per-word confidence

            chunk_size = 4000
            for i in range(0, len(audio_int16), chunk_size):
                chunk = audio_int16[i:i + chunk_size].tobytes()
                recognizer.AcceptWaveform(chunk)

            result = json.loads(recognizer.FinalResult())
            text   = result.get("text", "").strip().lower()

            # Extract confidence from word-level results if available
            confidence = 0.0
            words = result.get("result", [])
            if words:
                confs = [w.get("conf", 0.0) for w in words]
                confidence = float(np.mean(confs))
            elif text:
                # Vosk without SetWords gives no per-word conf
                # Use a heuristic: if text matches a known command, give 0.75
                known = set(COMMAND_VELOCITIES.keys())
                confidence = 0.75 if text in known else 0.40

            return text, confidence

        except Exception as e:
            self.get_logger().error(f"ASR error: {e}")
            return "", 0.0

    # ─────────────────────────────────────────────────────────────────────
    # Publish helpers
    # ─────────────────────────────────────────────────────────────────────

    def _publish_result(self, text: str, confidence: float,
                        meta: Dict, filename: str):
        """
        Publish recognized result to /voice/raw_result (JSON) and
        /voice/recognized_text (plain String).
        In baseline mode, also publish directly to /cmd_vel.
        """
        payload = {
            "text":         text,
            "confidence":   round(confidence, 4),
            "snr_db":       meta.get("snr_db"),
            "noise_type":   meta.get("noise_type"),
            "audio_file":   filename,
            "ground_truth": meta.get("command"),
            "mode":         self.mode,
            "enhanced":     self.enable_enh,
        }

        # /voice/raw_result — consumed by confidence_checker (safety layer)
        self.pub_raw.publish(String(data=json.dumps(payload)))

        # /voice/recognized_text — plain text for backward compatibility
        if text:
            self.pub_text.publish(String(data=text))

        # Baseline mode: send velocity directly, bypassing safety layer
        if self.mode == "baseline" and self.pub_cmdvel is not None and HAS_GEOMETRY:
            self._send_baseline_velocity(text)

    def _send_baseline_velocity(self, command: str):
        """
        Directly publish /cmd_vel for baseline mode (no safety layer).
        Sends the command velocity, then stops after COMMAND_DURATION_SEC.
        """
        if command not in COMMAND_VELOCITIES:
            self.get_logger().warn(f"[baseline] Unknown command: '{command}'")
            return

        lin, ang = COMMAND_VELOCITIES[command]
        twist = Twist()
        twist.linear.x  = lin
        twist.angular.z = ang
        self.pub_cmdvel.publish(twist)
        self.get_logger().info(
            f"[baseline] /cmd_vel → lin={lin} ang={ang} ('{command}')"
        )

        # Schedule stop
        if lin != 0.0 or ang != 0.0:
            def _stop():
                time.sleep(COMMAND_DURATION_SEC)
                stop_twist = Twist()
                self.pub_cmdvel.publish(stop_twist)
            threading.Thread(target=_stop, daemon=True).start()

    def _publish_status(self, message: str):
        self.pub_status.publish(String(data=message))
        self.get_logger().info(message)

    # ─────────────────────────────────────────────────────────────────────
    # Main processing loop (runs in background thread)
    # ─────────────────────────────────────────────────────────────────────

    def _processing_loop(self):
        """
        Iterate through WAV files, process each one, publish results,
        then wait `delay` seconds before the next file.
        """
        # Wait for all nodes (confidence_checker, safety_monitor, command_validator)
        # to finish startup and subscribe to topics before publishing the first result.
        startup_wait = 2.0 if self.mode == "baseline" else 5.0
        self.get_logger().info(
            f"Waiting {startup_wait}s for safety layer nodes to be ready..."
        )
        time.sleep(startup_wait)

        if not self.wav_files:
            self.get_logger().error("No WAV files to process. Exiting driver loop.")
            return

        if self.vosk_model is None:
            self.get_logger().error("Vosk model not loaded. Exiting driver loop.")
            return

        iteration = 0
        while rclpy.ok():
            iteration += 1
            self._publish_status(
                f"── Starting {'loop ' + str(iteration) + ' — ' if self.loop else ''}"
                f"{len(self.wav_files)} files ──"
            )

            for idx, filepath in enumerate(self.wav_files):
                if not rclpy.ok():
                    break

                filename = os.path.basename(filepath)
                meta     = parse_filename_metadata(filename)

                self.get_logger().info(
                    f"[{idx + 1}/{len(self.wav_files)}] Processing: {filename}"
                )
                self.get_logger().info(
                    f"  → ground_truth='{meta['command']}' "
                    f"snr={meta['snr_db']}dB "
                    f"noise={meta['noise_type']}"
                )

                # ── load + enhance ────────────────────────────────────────
                t0 = time.perf_counter()
                audio, sr = self._load_and_enhance(filepath)
                if audio is None:
                    continue
                enhance_ms = (time.perf_counter() - t0) * 1000

                # ── ASR ───────────────────────────────────────────────────
                t1 = time.perf_counter()
                text, confidence = self._run_asr(audio, sr)
                asr_ms = (time.perf_counter() - t1) * 1000

                # ── metrics ───────────────────────────────────────────────
                self._total_processed += 1
                correct = (text == meta.get("command", ""))
                if correct:
                    self._total_correct += 1

                result_icon = "✓" if correct else "✗"
                self.get_logger().info(
                    f"  {result_icon} ASR: '{text}' "
                    f"(conf={confidence:.3f}) "
                    f"| enhance={enhance_ms:.0f}ms asr={asr_ms:.0f}ms"
                )

                # ── publish ───────────────────────────────────────────────
                self._publish_result(text, confidence, meta, filename)

                # ── wait before next command ──────────────────────────────
                if idx < len(self.wav_files) - 1:
                    time.sleep(self.delay)

            # ── end of file list ──────────────────────────────────────────
            self._log_session_summary()

            if not self.loop:
                break

            # If looping, wait one full delay before repeating
            time.sleep(self.delay)

        self._publish_status("VRC Simulation Driver — finished processing all files.")

    # ─────────────────────────────────────────────────────────────────────
    # Session summary
    # ─────────────────────────────────────────────────────────────────────

    def _log_session_summary(self):
        if self._total_processed == 0:
            return
        accuracy   = self._total_correct / self._total_processed * 100
        elapsed    = time.time() - self._session_start
        self.get_logger().info(
            "\n" +
            "=" * 50 + "\n" +
            "  DRIVER SESSION SUMMARY\n" +
            "=" * 50 + "\n" +
            f"  Mode:       {self.mode.upper()}\n" +
            f"  Enhanced:   {self.enable_enh}\n" +
            f"  Processed:  {self._total_processed} files\n" +
            f"  Correct:    {self._total_correct}\n" +
            f"  Accuracy:   {accuracy:.1f}%\n" +
            f"  Elapsed:    {elapsed:.1f}s\n" +
            "=" * 50
        )


def main(args=None):
    rclpy.init(args=args)
    node = VRCSimulationDriver()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()