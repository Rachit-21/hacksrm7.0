"""
speech_to_text.py
-----------------
Converts a WAV audio file to text using Google's free Web Speech API
via the SpeechRecognition library. Falls back to offline Sphinx if internet
is unavailable (requires pocketsphinx – optional).

Install:
    pip install SpeechRecognition
    # Optional offline engine:
    pip install pocketsphinx
"""

from pathlib import Path
import speech_recognition as sr


# ── Recogniser singleton ───────────────────────────────────────────────────
_recogniser = sr.Recognizer()

# Tune ambient noise sensitivity
_recogniser.energy_threshold        = 300
_recogniser.dynamic_energy_threshold = True
_recogniser.pause_threshold          = 1.0   # seconds of silence = end of phrase


# ── Public API ─────────────────────────────────────────────────────────────

def transcribe(
    audio_path: str | Path,
    *,
    language: str = "en-US",
    verbose: bool = True,
) -> str:
    """
    Transcribe the WAV file at *audio_path* to a text string.

    Uses Google Web Speech API (free, no key required for moderate usage).
    Falls back to offline CMU Sphinx on network failure.

    Parameters
    ----------
    audio_path : Path to a WAV file (16 kHz mono recommended).
    language   : BCP-47 language tag, default "en-US".
    verbose    : Print intermediate status messages.

    Returns
    -------
    Transcribed text, or an empty string on failure.
    """
    audio_path = Path(audio_path)
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    if verbose:
        print(f"\n[STT] 🔄 Transcribing {audio_path.name}...")

    with sr.AudioFile(str(audio_path)) as source:
        _recogniser.adjust_for_ambient_noise(source, duration=0.3)
        audio_data = _recogniser.record(source)

    # ── Attempt Google ────────────────────────────────────────────────────
    try:
        text = _recogniser.recognize_google(audio_data, language=language)
        if verbose:
            print(f"[STT] ✅ Transcript: {text!r}")
        return text

    except sr.UnknownValueError:
        if verbose:
            print("[STT] ⚠️  Speech not understood.")
        return ""

    except sr.RequestError as exc:
        if verbose:
            print(f"[STT] ⚠️  Google API unavailable ({exc}). Trying offline fallback…")
        return _offline_fallback(audio_data, verbose=verbose)


def transcribe_from_microphone(
    *,
    timeout: float = 5.0,
    phrase_limit: float = 30.0,
    language: str = "en-US",
    verbose: bool = True,
) -> str:
    """
    Convenience helper: record directly from mic and return the transcript.
    Useful for quick tests without the listen.py pipeline.

    Parameters
    ----------
    timeout      : Max seconds to wait for speech to start.
    phrase_limit : Max seconds to record a single phrase.
    """
    if verbose:
        print("\n[STT] 🔴 Listening from microphone…")

    with sr.Microphone(sample_rate=16_000) as source:
        _recogniser.adjust_for_ambient_noise(source, duration=0.5)
        try:
            audio_data = _recogniser.listen(
                source, timeout=timeout, phrase_time_limit=phrase_limit
            )
        except sr.WaitTimeoutError:
            if verbose:
                print("[STT] ⏱️  No speech detected within timeout.")
            return ""

    try:
        text = _recogniser.recognize_google(audio_data, language=language)
        if verbose:
            print(f"[STT] ✅ Transcript: {text!r}")
        return text
    except sr.UnknownValueError:
        if verbose:
            print("[STT] ⚠️  Speech not understood.")
        return ""
    except sr.RequestError as exc:
        if verbose:
            print(f"[STT] ⚠️  Google API error: {exc}")
        return ""


# ── Internal ───────────────────────────────────────────────────────────────

def _offline_fallback(audio_data: sr.AudioData, *, verbose: bool) -> str:
    """Attempt CMU Sphinx (offline). Requires pocketsphinx."""
    try:
        text = _recogniser.recognize_sphinx(audio_data)
        if verbose:
            print(f"[STT] ✅ Sphinx transcript: {text!r}")
        return text
    except sr.UnknownValueError:
        if verbose:
            print("[STT] ⚠️  Sphinx could not understand audio.")
        return ""
    except sr.RequestError:
        if verbose:
            print("[STT] ❌ Sphinx not installed. Install pocketsphinx for offline support.")
        return ""
