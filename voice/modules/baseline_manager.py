"""
baseline_manager.py
-------------------
Captures Q0 (Intro) audio features as the behavioural baseline and
compares every subsequent question against it in real-time.

Key behaviours
--------------
• Dynamic threshold : suspicious WPM ceiling = baseline_wpm × 1.5
  → a naturally fast 150 WPM speaker won't be flagged unless they hit 225 WPM
• Live baseline print : after locking (or re-locking), prints
  "New Baseline successfully set to [X] WPM"
• If baseline WPM is 0, the caller must re-run Q0 (validation lives in session_manager)

Terminal output
---------------
  [SYSTEM] Baseline Locked: 135 WPM, 18.7 Pitch Var.
  [SYSTEM] New Baseline successfully set to 135 WPM
           Suspicious threshold set to: 202 WPM  (baseline × 1.5)

  [ANALYSIS] Q2 — Current WPM: 140 (Delta: +3%). Status: Consistent.
  [ALERT]    Q3 — Current WPM: 210 (Delta: +55%). Status: SUSPICIOUS.
"""

from __future__ import annotations

# Pitch monotone threshold is still fixed (% below baseline pitch var)
PITCH_MONOTONE_THRESHOLD = -40.0


class BaselineManager:
    """
    Stores Q0 behavioural features and evaluates every subsequent
    question for statistical anomalies using a *dynamic* WPM threshold.

    The suspicious WPM ceiling is always:  baseline_wpm * 1.5
    This means naturally fast speakers are judged against their own pace,
    not an arbitrary global constant.

    Usage
    -----
    mgr = BaselineManager()

    # After Q0 — only if wpm > 0:
    mgr.lock_baseline(wpm=135.0, pitch_avg=42.1, pitch_var=18.7)

    # After Q1, Q2 … :
    report = mgr.calculate_integrity_deltas(q_num=1, wpm=210.0, pitch_var=8.0)
    """

    def __init__(self) -> None:
        self.baseline_stats: dict = {}   # populated after Q0
        self._locked: bool = False
        self._wpm_ceiling: float = 0.0  # dynamic = baseline_wpm * 1.5

    # ── Lock / update baseline ─────────────────────────────────────────────

    def lock_baseline(
        self,
        wpm: float,
        pitch_avg: float,
        pitch_var: float,
    ) -> None:
        """
        Store features as the behavioural baseline and compute the
        dynamic suspicious WPM ceiling (baseline × 1.5).
        Prints the lock confirmation + live ceiling to the terminal.
        """
        self.baseline_stats = {
            "wpm":       wpm,
            "pitch_avg": pitch_avg,
            "pitch_var": pitch_var,
        }
        self._locked      = True
        self._wpm_ceiling = wpm * 1.5   # dynamic threshold

        print(f"\n  [SYSTEM] Baseline Locked: {wpm:.0f} WPM, {pitch_var:.1f} Pitch Var.")
        print(f"  [SYSTEM] New Baseline successfully set to {wpm:.0f} WPM")
        print(f"           Suspicious threshold set to: {self._wpm_ceiling:.0f} WPM"
              f"  (baseline × 1.5)\n")

    # ── Compare Q1+ against baseline ──────────────────────────────────────

    def calculate_integrity_deltas(
        self,
        q_num: int,
        wpm: float,
        pitch_var: float,
    ) -> dict:
        """
        Compare *wpm* and *pitch_var* against the stored baseline.

        Suspicious condition (WPM):  wpm > baseline_wpm * 1.5
        Suspicious condition (Pitch): pitch_var_delta < -40%

        Returns a dict with keys:
            wpm_delta_pct       float
            pitch_var_delta_pct float
            integrity_flags     list[str]
            integrity_status    str
        """
        if not self._locked:
            return _neutral_report()

        base_wpm       = self.baseline_stats["wpm"]
        base_pitch_var = self.baseline_stats["pitch_var"]

        # ── WPM delta ──────────────────────────────────────────────────────
        if base_wpm > 0:
            wpm_delta_pct = ((wpm - base_wpm) / base_wpm) * 100.0
        else:
            wpm_delta_pct = 0.0

        # ── Pitch variance delta ───────────────────────────────────────────
        if base_pitch_var > 0:
            pitch_var_delta_pct = ((pitch_var - base_pitch_var) / base_pitch_var) * 100.0
        else:
            pitch_var_delta_pct = 0.0

        # ── Flag evaluation (dynamic WPM ceiling) ──────────────────────────
        flags: list[str] = []

        # Use dynamic ceiling: flag only if wpm exceeds baseline × 1.5
        if self._wpm_ceiling > 0 and wpm > self._wpm_ceiling:
            flags.append("Fluency Anomaly")
        elif base_wpm > 0 and wpm < base_wpm * 0.5 and wpm > 0:
            # Also flag if drastically slower (possible whispering from notes)
            flags.append("Fluency Anomaly")

        if pitch_var_delta_pct < PITCH_MONOTONE_THRESHOLD:
            flags.append("Monotone/Reading Detected")

        status = "SUSPICIOUS" if flags else "Consistent"

        # ── Terminal vibe-check ────────────────────────────────────────────
        wpm_sign = "+" if wpm_delta_pct >= 0 else ""
        tag      = "[ALERT]   " if status == "SUSPICIOUS" else "[ANALYSIS]"
        ceiling_note = f" | Ceiling: {self._wpm_ceiling:.0f} WPM" if base_wpm > 0 else ""

        print(
            f"\n  {tag} Q{q_num} — "
            f"Current WPM: {wpm:.0f} (Delta: {wpm_sign}{wpm_delta_pct:.0f}%"
            f"{ceiling_note}). "
            f"Status: {status}."
        )
        if flags:
            print(f"            Flags: {', '.join(flags)}")
        print()

        return {
            "wpm_delta_pct":       round(wpm_delta_pct, 1),
            "pitch_var_delta_pct": round(pitch_var_delta_pct, 1),
            "integrity_flags":     flags,
            "integrity_status":    status,
        }

    # ── Convenience ───────────────────────────────────────────────────────

    @property
    def is_locked(self) -> bool:
        """True once the baseline has been captured from Q0."""
        return self._locked

    @property
    def baseline_wpm(self) -> float:
        """The locked baseline WPM (0.0 if not yet locked)."""
        return self.baseline_stats.get("wpm", 0.0)


# ── Helpers ────────────────────────────────────────────────────────────────

def _neutral_report() -> dict:
    return {
        "wpm_delta_pct":       0.0,
        "pitch_var_delta_pct": 0.0,
        "integrity_flags":     [],
        "integrity_status":    "Baseline Not Set",
    }
