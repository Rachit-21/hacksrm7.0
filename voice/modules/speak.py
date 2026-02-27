"""
speak.py
--------
Text-to-speech output using pyttsx3 (offline, no API key required).

Install:
    pip install pyttsx3

Windows note
------------
On Windows, pyttsx3 uses the SAPI5 COM engine.  Reusing a single engine
instance across multiple runAndWait() calls can cause the internal event
loop to stall silently (the function returns immediately without producing
any audio).  To avoid this, we create a **fresh engine for every speak()
call** and call engine.stop() + explicit cleanup afterwards.
"""

import subprocess
import sys
import pyttsx3


# ── Public API ─────────────────────────────────────────────────────────────

def speak(text: str, *, verbose: bool = True) -> None:
    """
    Speak *text* aloud and block until finished.

    Parameters
    ----------
    text    : The sentence(s) to speak.
    verbose : If True, print the text to stdout before speaking.
    """
    if verbose:
        print(f"\n[AI] {text}")

    if not text or not text.strip():
        return

    # Primary method: fresh pyttsx3 engine per call
    if _speak_pyttsx3(text):
        return

    # Fallback: Windows built-in SAPI via PowerShell (zero extra deps)
    if sys.platform == "win32":
        _speak_sapi_powershell(text)


def _speak_pyttsx3(text: str) -> bool:
    """
    Create a brand-new pyttsx3 engine, speak the text, then destroy it.
    Returns True on success, False if any exception occurs.
    """
    try:
        engine = pyttsx3.init()
        _configure_engine(engine)
        engine.say(text)
        engine.runAndWait()
        engine.stop()
        return True
    except Exception as exc:
        print(f"[TTS] pyttsx3 error ({type(exc).__name__}: {exc}) — trying fallback…")
        return False


def _configure_engine(engine: pyttsx3.Engine) -> None:
    """Apply sensible defaults for interview-style speech."""
    engine.setProperty("rate", 165)   # words per minute (default ~200)
    engine.setProperty("volume", 1.0)  # 0.0 – 1.0

    # On Windows, voice.languages is often an empty list for SAPI5 voices.
    # Fall back to matching by voice name instead.
    voices = engine.getProperty("voices")
    if not voices:
        return

    # Try to find an English voice by language code first, then by name
    chosen = None
    for v in voices:
        langs = v.languages or []
        # languages can contain bytes (b'en-US') or str ('en-US')
        lang_str = "".join(
            (l.decode("utf-8", errors="ignore") if isinstance(l, bytes) else l)
            for l in langs
        ).lower()
        if "en" in lang_str:
            chosen = v
            break

    if chosen is None:
        # Fallback: pick by name — Windows ships David / Zira (both English)
        for v in voices:
            name_lower = (v.name or "").lower()
            if any(kw in name_lower for kw in ("david", "zira", "english", "en_")):
                chosen = v
                break

    if chosen is not None:
        engine.setProperty("voice", chosen.id)


def _speak_sapi_powershell(text: str) -> None:
    """
    Windows-only fallback: invoke SAPI via a one-liner PowerShell command.
    This works even when pyttsx3's COM initialisation fails.
    """
    try:
        # Escape single quotes in text so the PS string doesn't break
        safe_text = text.replace("'", "''")
        cmd = (
            f"Add-Type -AssemblyName System.Speech; "
            f"$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.Rate = 2; "          # -10 (slowest) to 10 (fastest); 2 ≈ 165 wpm
            f"$s.Volume = 100; "
            f"$s.Speak('{safe_text}'); "
            f"$s.Dispose()"
        )
        subprocess.run(
            ["powershell", "-NonInteractive", "-Command", cmd],
            check=True,
            timeout=60,
        )
    except Exception as exc:
        print(f"[TTS] PowerShell SAPI fallback also failed: {exc}")


# ── Optional helpers (kept for backward-compat) ────────────────────────────

def set_rate(wpm: int) -> None:
    """Change speech rate for the next speak() call (no persistent state now)."""
    # No-op: rate is set per-call in _configure_engine.
    # Keeping the function so external callers don't break.
    pass


def set_voice_by_index(index: int) -> None:
    """Select a TTS voice by its position in the system voice list (informational)."""
    engine = pyttsx3.init()
    voices = engine.getProperty("voices")
    engine.stop()
    if 0 <= index < len(voices):
        print(f"[TTS] Voice {index}: {voices[index].name} ({voices[index].id})")
    else:
        raise IndexError(f"Voice index {index} out of range (0–{len(voices) - 1})")


def list_voices() -> list[dict]:
    """Return a list of available system TTS voices with metadata."""
    engine = pyttsx3.init()
    result = [
        {"index": i, "id": v.id, "name": v.name, "languages": v.languages}
        for i, v in enumerate(engine.getProperty("voices"))
    ]
    engine.stop()
    return result
