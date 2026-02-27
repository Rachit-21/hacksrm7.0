"""
session_manager.py
------------------
Orchestrates the full interview loop:

  1. Announce question (speak.py)
  2. Print question text
  3. Record user's answer (listen.py)
  4. Transcribe audio (speech_to_text.py)
  5. Print detected text
  6. Save audio + metadata (storage.py)
  7. Repeat until all questions are done

No UI — all output goes to stdout.
"""

import time
import uuid
import tempfile
from pathlib import Path

from modules.ask_question      import QuestionManager
from modules.speak             import speak
from modules.listen            import record, AudioResult
from modules.speech_to_text   import transcribe
from modules.storage           import SessionStorage
from modules.baseline_manager  import BaselineManager

# ── Banner helpers ─────────────────────────────────────────────────────────

def _hr(char: str = "-", width: int = 60) -> None:
    print(char * width)

def _banner(text: str) -> None:
    _hr()
    print(f"  {text}")
    _hr()


# ── SessionManager ─────────────────────────────────────────────────────────

class SessionManager:
    """
    Drives the end-to-end interview session.

    Parameters
    ----------
    session_id       : Unique identifier. Auto-generated (UUID4) if not given.
    questions        : Custom question list, or None to use defaults.
    max_answer_secs  : Hard cap on recording time per answer (default 30 s).
    silence_limit    : Seconds of silence that auto-stops recording (default 2.5 s).
    language         : BCP-47 language for STT (default "en-US").
    """

    def __init__(
        self,
        questions: list[str],
        *,
        language: str = "en-US",
        max_answer_secs: float = 60.0,
        silence_limit: float = 3.0,
        initial_silence_limit: float = 10.0,
        session_id: str | None = None,
    ):
        self.session_id            = session_id or str(uuid.uuid4())
        self.q_manager             = QuestionManager(questions)
        # Pass total so session.json records the full question count up front
        self.storage               = SessionStorage(self.session_id, total_questions=len(self.q_manager._questions))
        self.max_answer_secs       = max_answer_secs
        self.silence_limit         = silence_limit
        self.initial_silence_limit = initial_silence_limit
        self.language              = language
        self._tmp_dir              = Path(tempfile.mkdtemp(prefix="voice_interview_"))
        self.baseline              = BaselineManager()

    # ── Public API ─────────────────────────────────────────────────────────

    def run(self) -> None:
        """Execute the complete interview session from start to finish."""
        _banner("[MICROPHONE] AI Mock Interviewer - Session Starting")
        print(f"  Session ID : {self.session_id}")
        print(f"  Questions  : {self.q_manager.total}")
        print()
        time.sleep(1)

        speak("Welcome to your AI mock interview. I will ask you several questions. "
              "Please speak your answer clearly after the beep. Let's begin.")

        while self.q_manager.has_next:
            self._conduct_question()

            # ── Baseline Validation: Q0 must produce audible speech ────────
            # If the Intro question yielded WPM=0, the baseline is not locked.
            # Keep re-asking until the candidate actually speaks.
            if not self.baseline.is_locked:
                speak("I didn't catch that. Could you please introduce yourself again?")
                continue   # re-run Q0 without advancing the question pointer

            time.sleep(0.5)

        self._wrap_up()

    def skip(self) -> None:
        """Skip to the next question without recording an answer (call from main.py if needed)."""
        print("[Session] Skipping current question.")
        self.q_manager.next_question()

    def get_summary(self) -> dict:
        """Return the full session metadata dict."""
        return self.storage.get_metadata()

    # ── Internal ───────────────────────────────────────────────────────────

    def _conduct_question(self) -> None:
        """
        Run a single question–answer cycle.

        For Q0: saves the answer but does NOT advance q_manager if WPM=0
        so the caller (run()) can re-ask the Intro question.
        """
        idx = self.q_manager.current_index

        # Peek at the question — only advance pointer if it's not a Q0 retry
        # (A Q0 retry means baseline is still unlocked but idx is still 0)
        is_q0_retry = (idx == 0 and not self.baseline.is_locked
                       and len(self.storage.answers()) > 0)

        if is_q0_retry:
            # Don't call next_question() again — reuse the same intro question
            question = self.q_manager._questions[0]
        else:
            question = self.q_manager.next_question()

        if question is None:
            return

        # ── 1 & 2: Announce + display question ────────────────────────────
        print()
        _banner(f"[Q{idx + 1}] {self.q_manager.progress_label()}")
        print(f"\n  {question}\n")
        speak(question, verbose=False)

        # ── 3: Record answer ───────────────────────────────────────────────
        tmp_wav = self._tmp_dir / f"q{idx + 1}_raw.wav"
        print("[Session] [REC] Recording your answer... (Thinking time up to 10s)")
        audio_result: AudioResult = record(
            tmp_wav,
            max_seconds=self.max_answer_secs,
            silence_limit=self.silence_limit,
            initial_silence_limit=self.initial_silence_limit,
            verbose=False, # We disabled verbose to avoid duplicating the 'listening' print
        )

        # Handle extreme silence (Thinking time exceeded)
        if audio_result.stopped_by == "silence" and audio_result.onset_latency_s >= (self.initial_silence_limit - 0.5):
            print("\n  [!] You didn't start speaking in time. Skipping to next question...")
            transcript = ""
        else:
            # ── 4 & 5: Transcribe + display ────────────────────────────────────
            print("[Session] [PROC] Converting speech to text...")
            transcript = transcribe(tmp_wav, language=self.language, verbose=True)

        print("\n┌─ Detected Text " + "─" * 44)
        print(f"│  {transcript or '(no speech detected)'}")
        print("└" + "─" * 60)

        # ── Compute speaking speed ─────────────────────────────────────────
        word_count = len(transcript.split()) if transcript else 0
        speaking_time = max(0.0, audio_result.total_duration_s - audio_result.total_silence_s)
        speaking_speed = word_count / speaking_time if speaking_time > 0 else 0.0

        # Convert to the human-readable units used by BaselineManager
        current_wpm       = speaking_speed * 60.0
        current_pitch_var = audio_result.pitch_variation_zcr * 1000.0
        current_pitch_avg = audio_result.average_volume_rms * 1000.0  # proxy for avg pitch level

        # ── Baseline: lock on Q0 (when WPM > 0), compare on Q1+ ───────────
        q_num = idx + 1   # 1-based for display
        integrity_data: dict = {}

        if not self.baseline.is_locked:
            # This is Q0 or a Q0 retry — only lock if we got actual speech
            if current_wpm > 0:
                self.baseline.lock_baseline(
                    wpm=current_wpm,
                    pitch_avg=current_pitch_avg,
                    pitch_var=current_pitch_var,
                )
            # If still 0, do NOT lock — run() will trigger a retry
        else:
            # Q1+ → compare against locked baseline
            integrity_data = self.baseline.calculate_integrity_deltas(
                q_num=q_num,
                wpm=current_wpm,
                pitch_var=current_pitch_var,
            )

        # ── 6: Store audio + flat metadata schema ──────────────────────────
        extra = {
            "duration_seconds":     audio_result.total_duration_s,
            "total_silence_s":      audio_result.total_silence_s,
            "silence_count":        audio_result.num_silence_pauses,
            "longest_pause":        audio_result.longest_silence_s,
            "background_noise":     audio_result.background_noise_rms,
            "average_volume":       audio_result.average_volume_rms,
            "speaking_speed":       speaking_speed,
            "pitch_variation":      audio_result.pitch_variation_zcr,
            "response_start_delay": audio_result.onset_latency_s,
        }
        # Merge baseline-comparison results if available
        extra.update(integrity_data)

        self.storage.save_answer(
            question_index=idx,
            question_text=question,
            transcript=transcript,
            audio_source_path=tmp_wav,
            extra=extra,
        )
        print(f"[Session] [OK] Answer + audio metrics saved (Q{q_num})")

        print("\n  [Live Monitoring]")
        print(f"  ├─ Answer Duration  : {audio_result.total_duration_s:.2f} s")
        print(f"  ├─ Silence Count    : {audio_result.num_silence_pauses}")
        print(f"  ├─ Longest Pause    : {audio_result.longest_silence_s:.2f} s")
        print(f"  ├─ Background Noise : {audio_result.background_noise_rms:.4f} RMS")
        print(f"  ├─ Speaking Speed   : {speaking_speed:.2f} words/sec")
        print(f"  └─ Pitch Stability  : {audio_result.pitch_variation_zcr:.4f} ZCR-std")
        print()
    def _wrap_up(self) -> None:
        """Called after all questions are answered."""
        print()
        _banner("[DONE] Interview Complete!")
        print(f"\n  {self.q_manager.total} questions answered.")
        print(f"  Session data saved in: sessions/{self.session_id}/\n")

        self.storage.finalise("completed")
        
        # Run post-interview behavioural analysis
        try:
            from .analysis import run_analysis_for_session
            run_analysis_for_session(self.storage.session_dir)
            print("  [OK] Behaviour analysis report generated: analysis.json")
        except Exception as e:
            print(f"  [ERROR] Failed to generate analysis report: {e}")

        speak("Thank you for completing the interview. Your answers have been recorded. "
              "Good luck!")

        # Print final summary table
        _hr("=")
        print("  SESSION SUMMARY")
        _hr("=")
        for i, entry in enumerate(self.storage.answers(), start=1):
            q    = entry["question_text"][:55] + ("…" if len(entry["question_text"]) > 55 else "")
            ans  = entry.get("answer_text") or "(no transcript)"
            ans  = ans[:55] + ("…" if len(ans) > 55 else "")
            audio = entry.get("audio_file") or "—"
            print(f"\n  Q{i}: {q}")
            print(f"   =>  Answer : {ans}")
            print(f"   =>  Audio  : {audio}")
        _hr("=")
        print()
