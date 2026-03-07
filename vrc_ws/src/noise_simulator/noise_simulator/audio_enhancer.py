"""
Audio Enhancement Pipeline for ASR Pre-processing
Implements multiple noise reduction algorithms:
  1. Spectral Subtraction
  2. Wiener Filtering
  3. Band-pass filtering (speech range)
  4. Pre-emphasis
  5. Adaptive noise estimation
"""

import numpy as np
from scipy import signal
from scipy.io import wavfile


# ─────────────────────────────────────────────
# I/O helpers
# ─────────────────────────────────────────────

def load_wav(path: str):
    """Return (sample_rate, float32_mono_array)"""
    sr, data = wavfile.read(path)
    if data.ndim > 1:
        data = data.mean(axis=1)          # stereo → mono
    if data.dtype == np.int16:
        data = data.astype(np.float32) / 32768.0
    elif data.dtype == np.int32:
        data = data.astype(np.float32) / 2147483648.0
    else:
        data = data.astype(np.float32)
    return sr, data


def save_wav(path: str, sr: int, data: np.ndarray):
    """Clip to [-1,1] and write as int16 WAV."""
    data = np.clip(data, -1.0, 1.0)
    wavfile.write(path, sr, (data * 32767).astype(np.int16))


# ─────────────────────────────────────────────
# 1. Pre-emphasis filter
# ─────────────────────────────────────────────

def pre_emphasis(audio: np.ndarray, coeff: float = 0.97) -> np.ndarray:
    """Boost high frequencies; improves ASR feature extraction."""
    return np.append(audio[0], audio[1:] - coeff * audio[:-1])


def de_emphasis(audio: np.ndarray, coeff: float = 0.97) -> np.ndarray:
    """Inverse of pre-emphasis."""
    result = np.zeros_like(audio)
    result[0] = audio[0]
    for i in range(1, len(audio)):
        result[i] = audio[i] + coeff * result[i - 1]
    return result


# ─────────────────────────────────────────────
# 2. Band-pass filter (speech frequencies)
# ─────────────────────────────────────────────

def bandpass_filter(audio: np.ndarray, sr: int,
                    low_hz: float = 80.0, high_hz: float = 8000.0,
                    order: int = 5) -> np.ndarray:
    """Keep only frequencies in the speech range."""
    nyq = sr / 2.0
    low  = max(low_hz  / nyq, 1e-4)
    high = min(high_hz / nyq, 0.9999)
    b, a = signal.butter(order, [low, high], btype='band')
    return signal.filtfilt(b, a, audio)


# ─────────────────────────────────────────────
# 3. STFT helpers
# ─────────────────────────────────────────────

def _stft(audio: np.ndarray, n_fft: int, hop: int, win: np.ndarray):
    frames = []
    for start in range(0, len(audio) - n_fft + 1, hop):
        frame = audio[start:start + n_fft] * win
        frames.append(np.fft.rfft(frame))
    return np.array(frames)  # (T, F)


def _istft(spec: np.ndarray, hop: int, win: np.ndarray, length: int):
    n_fft = (spec.shape[1] - 1) * 2
    out   = np.zeros(length + n_fft, dtype=np.float32)
    norm  = np.zeros(length + n_fft, dtype=np.float32)
    for i, frame in enumerate(spec):
        td = np.fft.irfft(frame).real * win
        start = i * hop
        out[start:start + n_fft]  += td
        norm[start:start + n_fft] += win ** 2
    norm = np.where(norm < 1e-8, 1.0, norm)
    return (out / norm)[:length]


# ─────────────────────────────────────────────
# 4. Noise estimation (from silent frames)
# ─────────────────────────────────────────────

def estimate_noise_spectrum(spec_mag: np.ndarray,
                            noise_frames: int = 10) -> np.ndarray:
    """
    Use the quietest frames (energy-sorted) to estimate noise power spectrum.
    Falls back to first N frames if no clear quiet zone.
    """
    frame_energy = spec_mag.mean(axis=1)
    sorted_idx   = np.argsort(frame_energy)
    quiet_frames = sorted_idx[:noise_frames]
    return spec_mag[quiet_frames].mean(axis=0)


# ─────────────────────────────────────────────
# 5. Spectral Subtraction
# ─────────────────────────────────────────────

def spectral_subtraction(audio: np.ndarray, sr: int,
                         n_fft: int = 512,
                         hop_ratio: float = 0.5,
                         alpha: float = 2.0,
                         beta: float = 0.01,
                         noise_frames: int = 15) -> np.ndarray:
    """
    Power spectral subtraction with over-subtraction factor alpha.
    beta prevents musical noise (spectral floor).
    """
    hop = int(n_fft * hop_ratio)
    win = np.hanning(n_fft).astype(np.float32)

    spec      = _stft(audio, n_fft, hop, win)
    spec_mag  = np.abs(spec)
    spec_phase= np.angle(spec)

    noise_mag = estimate_noise_spectrum(spec_mag, noise_frames)

    # Power spectral subtraction
    spec_pow  = spec_mag ** 2
    noise_pow = noise_mag ** 2
    clean_pow = spec_pow - alpha * noise_pow
    # Spectral floor
    floor     = beta * spec_pow
    clean_pow = np.maximum(clean_pow, floor)
    clean_mag = np.sqrt(clean_pow)

    # Reconstruct
    clean_spec = clean_mag * np.exp(1j * spec_phase)
    return _istft(clean_spec, hop, win, len(audio))


# ─────────────────────────────────────────────
# 6. Wiener Filter
# ─────────────────────────────────────────────

def wiener_filter(audio: np.ndarray, sr: int,
                  n_fft: int = 512,
                  hop_ratio: float = 0.5,
                  noise_frames: int = 15,
                  smoothing: float = 0.98) -> np.ndarray:
    """
    MMSE Wiener filter with temporal smoothing of the noise estimate.
    H(f) = SNR(f) / (1 + SNR(f))
    """
    hop = int(n_fft * hop_ratio)
    win = np.hanning(n_fft).astype(np.float32)

    spec      = _stft(audio, n_fft, hop, win)
    spec_pow  = np.abs(spec) ** 2

    noise_pow = estimate_noise_spectrum(np.abs(spec), noise_frames) ** 2
    noise_pow_smooth = noise_pow.copy()

    clean_frames = []
    for i, frame_pow in enumerate(spec_pow):
        # Adaptively update noise estimate in low-energy frames
        if frame_pow.mean() < noise_pow_smooth.mean() * 1.5:
            noise_pow_smooth = smoothing * noise_pow_smooth + (1 - smoothing) * frame_pow

        snr   = np.maximum(frame_pow / (noise_pow_smooth + 1e-10) - 1.0, 0.0)
        H     = snr / (1.0 + snr)
        H     = np.maximum(H, 0.05)    # floor to avoid over-suppression
        clean_frames.append(spec[i] * H)

    clean_spec = np.array(clean_frames)
    return _istft(clean_spec, hop, win, len(audio))


# ─────────────────────────────────────────────
# 7. Median filtering (de-clicking)
# ─────────────────────────────────────────────

def median_smooth_spectrum(audio: np.ndarray, sr: int,
                           n_fft: int = 512, hop_ratio: float = 0.5,
                           time_ctx: int = 3, freq_ctx: int = 3) -> np.ndarray:
    """Apply 2-D median filter on the magnitude spectrogram."""
    from scipy.ndimage import median_filter
    hop = int(n_fft * hop_ratio)
    win = np.hanning(n_fft).astype(np.float32)

    spec      = _stft(audio, n_fft, hop, win)
    spec_mag  = np.abs(spec)
    spec_phase= np.angle(spec)

    smooth_mag = median_filter(spec_mag, size=(time_ctx, freq_ctx))
    clean_spec = smooth_mag * np.exp(1j * spec_phase)
    return _istft(clean_spec, hop, win, len(audio))


# ─────────────────────────────────────────────
# 8. Normalization
# ─────────────────────────────────────────────

def rms_normalize(audio: np.ndarray, target_rms: float = 0.1) -> np.ndarray:
    rms = np.sqrt(np.mean(audio ** 2))
    if rms < 1e-8:
        return audio
    return audio * (target_rms / rms)


# ─────────────────────────────────────────────
# 9. Full pipeline
# ─────────────────────────────────────────────

def enhance_audio(audio: np.ndarray, sr: int,
                  use_bandpass: bool = True,
                  use_preemphasis: bool = True,
                  use_spectral_sub: bool = True,
                  use_wiener: bool = True,
                  use_median_smooth: bool = False,
                  normalize: bool = True,
                  **kwargs) -> np.ndarray:
    """
    Full enhancement pipeline.
    Order: bandpass → pre-emphasis → spectral subtraction → Wiener → normalize
    """
    enhanced = audio.copy()

    if use_bandpass:
        enhanced = bandpass_filter(enhanced, sr,
                                   low_hz=kwargs.get('low_hz', 80.0),
                                   high_hz=kwargs.get('high_hz', 8000.0))

    if use_preemphasis:
        enhanced = pre_emphasis(enhanced, coeff=kwargs.get('pe_coeff', 0.97))

    if use_spectral_sub:
        enhanced = spectral_subtraction(
            enhanced, sr,
            alpha=kwargs.get('ss_alpha', 2.0),
            beta=kwargs.get('ss_beta', 0.01),
            noise_frames=kwargs.get('noise_frames', 15)
        )

    if use_wiener:
        enhanced = wiener_filter(
            enhanced, sr,
            noise_frames=kwargs.get('noise_frames', 15),
            smoothing=kwargs.get('wiener_smoothing', 0.98)
        )

    if use_preemphasis:
        # Undo pre-emphasis so the output sounds natural for ASR
        enhanced = de_emphasis(enhanced, coeff=kwargs.get('pe_coeff', 0.97))

    if use_median_smooth:
        enhanced = median_smooth_spectrum(enhanced, sr)

    if normalize:
        enhanced = rms_normalize(enhanced, target_rms=kwargs.get('target_rms', 0.1))

    return enhanced.astype(np.float32)


def process_file(input_path: str, output_path: str, **kwargs) -> dict:
    """Enhance a single WAV file. Returns metadata dict."""
    sr, audio = load_wav(input_path)
    enhanced  = enhance_audio(audio, sr, **kwargs)
    save_wav(output_path, sr, enhanced)

    orig_rms = np.sqrt(np.mean(audio ** 2))
    enh_rms  = np.sqrt(np.mean(enhanced ** 2))
    return {
        "input":  input_path,
        "output": output_path,
        "sr":     sr,
        "duration_s": len(audio) / sr,
        "orig_rms":   float(orig_rms),
        "enhanced_rms": float(enh_rms),
    }