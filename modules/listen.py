"""
listen.py
---------
Records audio from the default microphone, saves it as a WAV file, and
returns a rich AudioResult containing cheating-detection metrics.

Metrics captured
----------------
- total_duration_s       : Total recording length in seconds
- total_silence_s        : Cumulative duration of ALL silence segments (seconds)
- num_silence_pauses     : Number of distinct silence segments detected
- longest_silence_s      : Duration of the single longest silence (seconds)
- average_volume_rms     : Mean RMS amplitude of the entire recording (0–1)
- background_noise_rms   : Estimated ambient noise RMS (measured before speech)

Install:
    pip install sounddevice soundfile numpy
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field, asdict
from pathlib import Path

import numpy as np
import sounddevice as sd
import soundfile as sf


# ── Defaults ───────────────────────────────────────────────────────────────
DEFAULT_SAMPLE_RATE    = 16_000   # Hz — good balance for speech recognition
DEFAULT_CHANNELS       = 1        # Mono
DEFAULT_MAX_SECONDS    = 30       # Hard ceiling so we never hang forever
DEFAULT_SILENCE_LIMIT  = 2.5      # Seconds of continuous silence → auto-stop
SILENCE_THRESHOLD      = 0.015    # RMS amplitude below which audio is "silent"
CHUNK_DURATION         = 0.1      # Seconds per analysis chunk


# ── Result dataclass ────────────────────────────────────────────────────────

@dataclass
class AudioResult:
    """
    Container returned by :func:`record` and :func:`record_fixed`.

    Attributes
    ----------
    audio_path            : Absolute path to the saved WAV file.
    total_duration_s      : Total recording length in seconds.
    total_silence_s       : Cumulative duration of ALL silence segments (seconds).
    num_silence_pauses    : Count of distinct silence segments within speech.
    longest_silence_s     : Duration in seconds of the longest single silence.
    average_volume_rms    : Mean RMS amplitude across the whole recording (0–1).
    background_noise_rms  : Estimated pre-speech ambient noise RMS (0–1).
    onset_latency_s       : Time before user first started speaking (seconds).
    volume_fluctuation_rms: Std-deviation of per-chunk RMS — measures loudness variation.
    pitch_variation_zcr   : Std-deviation of per-chunk zero-crossing rate — rough pitch proxy.
    sample_rate           : Sample rate the audio was recorded at.
    stopped_by            : How recording ended: "silence" | "timeout" | "fixed".
    rms_per_chunk         : Per-chunk RMS values (for downstream visualisation).
    """
    audio_path:             Path
    total_duration_s:       float
    total_silence_s:        float
    num_silence_pauses:     int
    longest_silence_s:      float
    average_volume_rms:     float
    background_noise_rms:   float
    onset_latency_s:        float
    volume_fluctuation_rms: float
    pitch_variation_zcr:    float
    sample_rate:            int
    stopped_by:             str                  # "silence" | "timeout" | "fixed"
    rms_per_chunk:          list[float] = field(default_factory=list, repr=False)

    # ── Convenience helpers ────────────────────────────────────────────────

    def to_dict(self) -> dict:
        """Serialisable dict (converts Path to str, drops rms_per_chunk list)."""
        d = asdict(self)
        d["audio_path"] = str(self.audio_path)
        del d["rms_per_chunk"]          # omit the raw array from JSON payloads
        return d

    def summary(self) -> str:
        lines = [
            f"  Duration            : {self.total_duration_s:.2f} s",
            f"  Onset latency       : {self.onset_latency_s:.2f} s",
            f"  Total silence       : {self.total_silence_s:.2f} s",
            f"  Silence pauses      : {self.num_silence_pauses}",
            f"  Longest silence     : {self.longest_silence_s:.2f} s",
            f"  Average volume      : {self.average_volume_rms:.4f} RMS",
            f"  Volume fluctuation  : {self.volume_fluctuation_rms:.4f} RMS-std",
            f"  Pitch variation     : {self.pitch_variation_zcr:.4f} ZCR-std",
            f"  Background noise    : {self.background_noise_rms:.4f} RMS",
            f"  Stopped by          : {self.stopped_by}",
        ]
        return "\n".join(lines)


# ── Internal metric analyser ───────────────────────────────────────────────

class _MetricTracker:
    """
    Tracks per-chunk RMS values during recording and computes all
    cheating-detection metrics on demand.
    """

    def __init__(self, chunk_duration: float, silence_threshold: float,
                 silence_limit_chunks: int, initial_silence_limit_chunks: int):
        self._cd              = chunk_duration
        self._threshold       = silence_threshold
        self._silence_limit   = silence_limit_chunks
        self._initial_silence_limit = initial_silence_limit_chunks

        self.rms_per_chunk:    list[float] = []
        self.started_speaking: bool        = False
        self.silence_counter:  int         = 0   # consecutive silent chunks
        self._silence_runs:    list[int]   = []  # completed silence run lengths (chunks)
        self._pre_speech_chunks: int       = 0   # chunks elapsed before voice detected

    # ── Called per chunk ───────────────────────────────────────────────────

    def update(self, chunk: np.ndarray) -> bool:
        """
        Process one audio chunk.

        Returns True when the auto-stop silence condition is met.
        """
        rms = float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2)))
        self.rms_per_chunk.append(rms)

        if rms > self._threshold:
            # Voice activity — first detection marks end of onset window
            if not self.started_speaking:
                self._pre_speech_chunks = len(self.rms_per_chunk) - 1
            if self.started_speaking and self.silence_counter > 0:
                self._silence_runs.append(self.silence_counter)
            self.started_speaking = True
            self.silence_counter  = 0
        else:
            # Silence
            self.silence_counter += 1
            
            # Apply different limits based on state
            current_limit = self._silence_limit if self.started_speaking else self._initial_silence_limit
            
            if self.silence_counter >= current_limit:
                if self.started_speaking:
                    self._silence_runs.append(self.silence_counter)
                return True       # triggers stop_event

        return False

    # ── Final metrics ──────────────────────────────────────────────────────

    def background_noise_rms(self, bg_chunks: int = 5) -> float:
        """
        Estimate ambient noise from the first *bg_chunks* chunks (pre-speech),
        or from all chunks if the user started speaking immediately.
        """
        if not self.rms_per_chunk:
            return 0.0
        sample = self.rms_per_chunk[:bg_chunks] if len(self.rms_per_chunk) >= bg_chunks \
                 else self.rms_per_chunk
        return float(np.mean(sample))

    def average_volume_rms(self) -> float:
        if not self.rms_per_chunk:
            return 0.0
        return float(np.mean(self.rms_per_chunk))

    def volume_fluctuation_rms(self) -> float:
        """Std-deviation of per-chunk RMS — measures how much volume varies."""
        if len(self.rms_per_chunk) < 2:
            return 0.0
        return float(np.std(self.rms_per_chunk))

    def onset_latency_s(self) -> float:
        """Seconds of silence/noise before the user first spoke."""
        return self._pre_speech_chunks * self._cd

    def num_silence_pauses(self) -> int:
        return len(self._silence_runs)

    def total_silence_s(self) -> float:
        """Sum of all silence segment durations in seconds."""
        return sum(self._silence_runs) * self._cd

    def longest_silence_s(self) -> float:
        if not self._silence_runs:
            return 0.0
        return max(self._silence_runs) * self._cd

    def total_duration_s(self) -> float:
        return len(self.rms_per_chunk) * self._cd


# ── ZCR pitch variation helper ─────────────────────────────────────────────

def _compute_zcr_variation(audio_data: np.ndarray, sample_rate: int) -> float:
    """
    Estimate pitch variation from the zero-crossing rate (ZCR) of the signal.

    ZCR counts how many times the waveform crosses zero per second — higher
    ZCR generally correlates with higher-frequency (higher-pitched) sounds.
    The std-deviation of ZCR across chunks captures how much pitch varies.

    Returns a float from 0.0 (monotone) upward.
    """
    flat = audio_data.flatten().astype(np.float64)
    chunk_len = int(sample_rate * CHUNK_DURATION)
    if len(flat) < chunk_len:
        return 0.0

    zcr_values: list[float] = []
    for start in range(0, len(flat) - chunk_len, chunk_len):
        seg = flat[start : start + chunk_len]
        # Zero-crossing rate: fraction of adjacent pairs with opposite signs
        zcr = float(np.mean(np.abs(np.diff(np.sign(seg)))) / 2.0)
        zcr_values.append(zcr)

    if len(zcr_values) < 2:
        return 0.0
    return float(np.std(zcr_values))


# ── Public API ─────────────────────────────────────────────────────────────

def record(
    output_path: str | Path,
    *,
    max_seconds: float      = DEFAULT_MAX_SECONDS,
    silence_limit: float    = DEFAULT_SILENCE_LIMIT,
    initial_silence_limit: float = 10.0,
    sample_rate: int        = DEFAULT_SAMPLE_RATE,
    channels: int           = DEFAULT_CHANNELS,
    verbose: bool           = True,
) -> AudioResult:
    """
    Record from the microphone until silence is detected or *max_seconds* elapses.

    Saves a WAV to *output_path* and returns an :class:`AudioResult` with
    all five cheating-detection metrics pre-computed.

    Parameters
    ----------
    output_path            : Where to save the WAV file.
    max_seconds            : Maximum recording duration.
    silence_limit          : Continuous silence in seconds that triggers auto-stop mid-sentence.
    initial_silence_limit  : Continuous silence allowed before the user starts speaking (Thinking Time).
    sample_rate            : Audio sample rate in Hz.
    channels               : 1 = mono (recommended for STT).
    verbose                : Print live status to stdout.

    Returns
    -------
    AudioResult
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    chunk_size            = int(sample_rate * CHUNK_DURATION)
    max_chunks            = int(max_seconds / CHUNK_DURATION)
    silence_limit_chunks  = int(silence_limit / CHUNK_DURATION)
    init_silence_limit_chunks = int(initial_silence_limit / CHUNK_DURATION)

    tracker    = _MetricTracker(CHUNK_DURATION, SILENCE_THRESHOLD, silence_limit_chunks, init_silence_limit_chunks)
    frames:    list[np.ndarray] = []
    stop_event = threading.Event()
    stopped_by = "timeout"

    if verbose:
        print("\n[MIC] [REC] Listening... (speak now)")

    def _callback(indata, _frame_count, _time_info, _status):
        nonlocal stopped_by
        chunk = indata.copy()
        frames.append(chunk)

        should_stop = tracker.update(chunk)
        if should_stop:
            stopped_by = "silence"
            stop_event.set()
        elif len(frames) >= max_chunks:
            stopped_by = "timeout"
            stop_event.set()

    with sd.InputStream(
        samplerate=sample_rate,
        channels=channels,
        dtype="float32",
        blocksize=chunk_size,
        callback=_callback,
    ):
        stop_event.wait(timeout=max_seconds + 2)

    # ── Write WAV ─────────────────────────────────────────────────────────
    if frames:
        audio_data = np.concatenate(frames, axis=0)
    else:
        audio_data = np.zeros((sample_rate,), dtype="float32")

    sf.write(str(output_path), audio_data, sample_rate, subtype="PCM_16")

    # ── Build result ───────────────────────────────────────────────────────
    result = AudioResult(
        audio_path             = output_path.resolve(),
        total_duration_s       = tracker.total_duration_s(),
        total_silence_s        = tracker.total_silence_s(),
        num_silence_pauses     = tracker.num_silence_pauses(),
        longest_silence_s      = tracker.longest_silence_s(),
        average_volume_rms     = tracker.average_volume_rms(),
        background_noise_rms   = tracker.background_noise_rms(),
        onset_latency_s        = tracker.onset_latency_s(),
        volume_fluctuation_rms = tracker.volume_fluctuation_rms(),
        pitch_variation_zcr    = _compute_zcr_variation(audio_data, sample_rate),
        sample_rate            = sample_rate,
        stopped_by             = stopped_by,
        rms_per_chunk          = tracker.rms_per_chunk,
    )

    if verbose:
        print(f"[MIC] [OK] Recording stopped ({stopped_by})")
        print(result.summary())

    return result


def record_fixed(
    output_path: str | Path,
    duration: float,
    *,
    sample_rate: int  = DEFAULT_SAMPLE_RATE,
    channels: int     = DEFAULT_CHANNELS,
    verbose: bool     = True,
) -> AudioResult:
    """
    Record for exactly *duration* seconds (no silence detection).
    Returns an :class:`AudioResult` with the same metrics.

    Useful for structured / timed interview formats.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if verbose:
        print(f"\n[MIC] [REC] Recording for {duration}s (fixed)...")

    audio = sd.rec(
        int(duration * sample_rate),
        samplerate=sample_rate,
        channels=channels,
        dtype="float32",
    )
    sd.wait()

    sf.write(str(output_path), audio, sample_rate, subtype="PCM_16")

    # ── Compute metrics from full recording array ──────────────────────────
    flat     = audio.flatten().astype(np.float64)
    n_chunks = max(1, len(flat) // int(sample_rate * CHUNK_DURATION))
    chunks   = np.array_split(flat, n_chunks)
    rms_list = [float(np.sqrt(np.mean(c ** 2))) for c in chunks]

    # Silence detection pass — also track onset
    silence_runs:  list[int] = []
    in_silence     = False
    run_len        = 0
    onset_chunks   = 0
    found_speech   = False
    for rms in rms_list:
        if rms > SILENCE_THRESHOLD:
            if not found_speech:
                found_speech = True
            in_silence = False
            if run_len:
                silence_runs.append(run_len)
                run_len = 0
        else:
            if not found_speech:
                onset_chunks += 1
            in_silence = True
            run_len   += 1
    if in_silence and run_len:
        silence_runs.append(run_len)

    result = AudioResult(
        audio_path             = output_path.resolve(),
        total_duration_s       = duration,
        total_silence_s        = sum(silence_runs) * CHUNK_DURATION,
        num_silence_pauses     = len(silence_runs),
        longest_silence_s      = max(silence_runs) * CHUNK_DURATION if silence_runs else 0.0,
        average_volume_rms     = float(np.mean(rms_list)),
        background_noise_rms   = float(np.mean(rms_list[:5])) if len(rms_list) >= 5 else float(np.mean(rms_list)),
        onset_latency_s        = onset_chunks * CHUNK_DURATION,
        volume_fluctuation_rms = float(np.std(rms_list)) if len(rms_list) >= 2 else 0.0,
        pitch_variation_zcr    = _compute_zcr_variation(flat, sample_rate),
        sample_rate            = sample_rate,
        stopped_by             = "fixed",
        rms_per_chunk          = rms_list,
    )

    if verbose:
        print("[MIC] [OK] Done.")
        print(result.summary())

    return result
