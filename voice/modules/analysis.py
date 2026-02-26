"""
analysis.py
-----------
Generates two output files inside the session directory:

1. analysis.json              — compact per-question verdict table (unchanged schema)
2. full_interview_analysis.json — complete audit trail with:
     • baseline_metrics  (from Question 0 / Intro)
     • session_history   list with one entry per question
     • summary           flag aggregation across all questions
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Any


# ── Thresholds ─────────────────────────────────────────────────────────────

THRESH_WPM_DELTA      = 0.50    # ±50% of baseline WPM → "Fluency Anomaly"
THRESH_PITCH_DROP     = -40.0   # % below baseline pitch var → "Monotone/Reading"
THRESH_THINKING_TIME  = 12.0    # seconds before speaking → suspicious
THRESH_PITCH_VARIANCE = 70.0    # scaled pitch var → spike (audio playback)
MIN_WORDS_FOR_ANSWER  = 5       # fewer words → murmur flag
MIN_VOLUME_FOR_ANSWER = 0.005   # near-silent → murmur flag


# ══════════════════════════════════════════════════════════════════════════════
#  FULL INTERVIEW REPORT  (new canonical output)
# ══════════════════════════════════════════════════════════════════════════════

def generate_full_report(session_data: dict) -> dict[str, Any]:
    """
    Build the complete ``full_interview_analysis.json`` report.

    Layout
    ------
    {
      "session_id":       "...",
      "baseline_metrics": { wpm, pitch_variance, silence_ratio, thinking_time },
      "questions": [
          { q_num: 0, role: "baseline", ...raw metrics..., flags: [], verdict: "BASELINE" },
          { q_num: 1, ...raw metrics..., wpm_delta_pct, pitch_var_delta_pct,
            flags, integrity_status, verdict },
          ...
      ],
      "summary": {
          "total_questions":           6,
          "total_suspicious_activities": 3,
          "suspicious_q_nums":         [2, 3, 5],
          "overall_verdict":           "REVIEW RECOMMENDED" | "PASS"
      }
    }
    """
    history: list[dict] = session_data.get("interview_history", [])
    session_id = session_data.get("session_id", "unknown")

    if not history:
        return _empty_full_report(session_id)

    # ── Step 1: Build session_history list (one pass) ──────────────────────
    session_history: list[dict] = []
    baseline_metrics: dict      = {}

    for loop_idx, entry in enumerate(history):
        q_num       = loop_idx               # 0-based display (0 = Intro/Baseline)
        transcript  = entry.get("answer_text") or ""
        word_count  = len(transcript.split()) if transcript.strip() else 0
        duration    = max(entry.get("duration_seconds", 0.0), 0.0)
        silence_s   = entry.get("total_silence_s", 0.0)
        speed_wps   = entry.get("speaking_speed", 0.0)
        onset       = entry.get("response_start_delay", 0.0)
        pitch_zcr   = entry.get("pitch_variation", 0.0)
        avg_volume  = entry.get("average_volume", 0.0)

        wpm            = round(speed_wps * 60.0, 1)
        pitch_variance = round(pitch_zcr * 1000.0, 1)
        silence_ratio  = round(silence_s / duration, 3) if duration > 0 else 0.0
        thinking_time  = round(onset, 1)

        # ── Raw metrics shared by all questions ────────────────────────────
        raw = {
            "wpm":           wpm,
            "pitch_variance": pitch_variance,
            "silence_ratio": silence_ratio,
            "thinking_time": thinking_time,
            "word_count":    word_count,
            "avg_volume":    avg_volume,
            "duration_s":    round(duration, 2),
            "transcript":    transcript or "(no speech detected)",
        }

        # ── Q0: lock baseline ──────────────────────────────────────────────
        if q_num == 0:
            baseline_metrics = {
                "wpm":           wpm,
                "pitch_variance": pitch_variance,
                "silence_ratio": silence_ratio,
                "thinking_time": thinking_time,
            }
            q_entry = {
                "q_num":   0,
                "role":    "baseline",
                "flags":   [],
                "verdict": "BASELINE",
            }
            q_entry.update(raw)

        # ── Q1–N: compare against baseline ────────────────────────────────
        else:
            base_wpm   = baseline_metrics.get("wpm", 0.0)
            base_pitch = baseline_metrics.get("pitch_variance", 0.0)

            # Delta percentages
            wpm_delta_pct = (
                round(((wpm - base_wpm) / base_wpm) * 100.0, 1)
                if base_wpm > 0 else 0.0
            )
            pitch_var_delta_pct = (
                round(((pitch_variance - base_pitch) / base_pitch) * 100.0, 1)
                if base_pitch > 0 else 0.0
            )

            # Also pull in live BaselineManager flags saved by session_manager
            stored_flags  = entry.get("integrity_flags", [])
            stored_status = entry.get("integrity_status", None)

            # Build final flag list (merge stored + post-hoc analysis flags)
            flags: list[str] = list(stored_flags)

            if abs(wpm_delta_pct) > (THRESH_WPM_DELTA * 100) and wpm > 0:
                if "Fluency Anomaly" not in flags:
                    flags.append("Fluency Anomaly")

            if pitch_var_delta_pct < THRESH_PITCH_DROP:
                if "Monotone/Reading Detected" not in flags:
                    flags.append("Monotone/Reading Detected")

            if thinking_time > THRESH_THINKING_TIME:
                if "Long Thinking Pause" not in flags:
                    flags.append("Long Thinking Pause")

            murmur = (
                word_count < MIN_WORDS_FOR_ANSWER
                or avg_volume < MIN_VOLUME_FOR_ANSWER
            )
            if murmur and "Murmur / Low Audio" not in flags:
                flags.append("Murmur / Low Audio")

            integrity_status = stored_status or ("SUSPICIOUS" if flags else "Consistent")
            verdict          = "SUSPICIOUS" if flags else "CLEAN"

            q_entry = {
                "q_num":               q_num,
                "role":                "question",
                "wpm_delta_pct":       wpm_delta_pct,
                "pitch_var_delta_pct": pitch_var_delta_pct,
                "flags":               flags,
                "integrity_status":    integrity_status,
                "verdict":             verdict,
                "murmur_detected":     murmur,
            }
            q_entry.update(raw)

        session_history.append(q_entry)

    # ── Step 2: Aggregate summary ──────────────────────────────────────────
    suspicious_q_nums = [
        e["q_num"] for e in session_history
        if e.get("verdict") == "SUSPICIOUS"
    ]
    total_flags = sum(len(e.get("flags", [])) for e in session_history)
    total_questions = len(session_history)
    overall_verdict = (
        "REVIEW RECOMMENDED" if suspicious_q_nums else "PASS"
    )

    summary = {
        "total_questions":             total_questions,
        "total_suspicious_activities": len(suspicious_q_nums),
        "total_flags_raised":          total_flags,
        "suspicious_q_nums":           suspicious_q_nums,
        "overall_verdict":             overall_verdict,
    }

    return {
        "session_id":       session_id,
        "baseline_metrics": baseline_metrics,
        "questions":        session_history,
        "summary":          summary,
    }


# ══════════════════════════════════════════════════════════════════════════════
#  COMPACT VERDICT TABLE  (legacy analysis.json — kept for backward compat)
# ══════════════════════════════════════════════════════════════════════════════

def analyse_session(session_data: dict) -> dict[str, Any]:
    """Compact analysis.json report (baseline + per-question verdict table)."""
    history: list[dict] = session_data.get("interview_history", [])

    if not history:
        return _empty_report()

    rows: list[dict]     = []
    answered_speeds:  list[float] = []
    answered_pitches: list[float] = []

    for raw_idx, entry in enumerate(history):
        q_num       = raw_idx + 1
        transcript  = entry.get("answer_text") or ""
        word_count  = len(transcript.split()) if transcript.strip() else 0
        duration    = max(entry.get("duration_seconds", 0.0), 0.0)
        speed_wps   = entry.get("speaking_speed", 0.0)
        onset       = entry.get("response_start_delay", 0.0)
        pitch_zcr   = entry.get("pitch_variation", 0.0)
        avg_volume  = entry.get("average_volume", 0.0)

        wpm_delta_pct       = entry.get("wpm_delta_pct",       None)
        pitch_var_delta_pct = entry.get("pitch_var_delta_pct", None)
        integrity_flags     = entry.get("integrity_flags",     [])
        integrity_status    = entry.get("integrity_status",    None)

        wpm            = speed_wps * 60.0
        pitch_variance = round(pitch_zcr * 1000.0, 1)

        rows.append({
            "q_num": q_num, "wpm": round(wpm, 1),
            "pitch_variance": pitch_variance,
            "thinking_time": round(onset, 1),
            "word_count": word_count, "avg_volume": avg_volume,
            "duration": duration,
            "wpm_delta_pct": wpm_delta_pct,
            "pitch_var_delta_pct": pitch_var_delta_pct,
            "integrity_flags": integrity_flags,
            "integrity_status": integrity_status,
        })

        if word_count >= MIN_WORDS_FOR_ANSWER:
            answered_speeds.append(wpm)
            answered_pitches.append(pitch_variance)

    baseline_wpm   = _median(answered_speeds)  if answered_speeds  else 0.0
    baseline_pitch = _median(answered_pitches) if answered_pitches else 0.0
    filler_ratio   = (len(history) - len(answered_speeds)) / len(history)

    baseline = {
        "wpm": round(baseline_wpm, 1),
        "pitch_variance": round(baseline_pitch, 1),
        "filler_ratio": round(filler_ratio, 3),
    }

    questions: list[dict] = []
    for row in rows:
        wpm = row["wpm"]
        flags = []
        wpm_delta = ((wpm - baseline_wpm) / baseline_wpm) if baseline_wpm > 0 else 0.0
        if abs(wpm_delta) > THRESH_WPM_DELTA and wpm > 0:
            flags.append("wpm_outlier")
        if row["thinking_time"] > THRESH_THINKING_TIME:
            flags.append("long_pause")
        if row["pitch_variance"] > THRESH_PITCH_VARIANCE:
            flags.append("pitch_spike")
        murmur = row["word_count"] < MIN_WORDS_FOR_ANSWER or row["avg_volume"] < MIN_VOLUME_FOR_ANSWER
        if murmur:
            flags.append("murmur")
        verdict = "SUSPICIOUS" if flags else "CLEAN"

        q_entry: dict = {
            "q_num": row["q_num"], "wpm": row["wpm"],
            "wpm_delta": round(wpm_delta, 3),
            "pitch_variance": row["pitch_variance"],
            "thinking_time": row["thinking_time"],
            "murmur_detected": murmur, "verdict": verdict,
        }
        if row["wpm_delta_pct"] is not None:
            q_entry["wpm_delta_pct"]       = row["wpm_delta_pct"]
            q_entry["pitch_var_delta_pct"] = row["pitch_var_delta_pct"]
            q_entry["integrity_flags"]     = row["integrity_flags"]
            q_entry["integrity_status"]    = row["integrity_status"]
        questions.append(q_entry)

    return {"baseline": baseline, "questions": questions}


# ── File-level runner ──────────────────────────────────────────────────────

def run_analysis_for_session(session_dir: Path | str) -> dict | None:
    """
    Reads session.json, writes BOTH output files, returns the full report.

    Files written
    -------------
    sessions/<id>/analysis.json                 — compact verdict table
    sessions/<id>/full_interview_analysis.json  — complete audit trail
    """
    s_dir        = Path(session_dir)
    session_file = s_dir / "session.json"

    if not session_file.exists():
        return None

    with open(session_file, "r", encoding="utf-8") as f:
        session_data = json.load(f)

    # 1 ─ Compact analysis.json
    compact = analyse_session(session_data)
    with open(s_dir / "analysis.json", "w", encoding="utf-8") as f:
        json.dump(compact, f, indent=2, ensure_ascii=False)

    # 2 ─ Full audit trail
    full = generate_full_report(session_data)
    with open(s_dir / "full_interview_analysis.json", "w", encoding="utf-8") as f:
        json.dump(full, f, indent=2, ensure_ascii=False)

    # Print summary banner
    s = full["summary"]
    print(f"\n  [REPORT] full_interview_analysis.json written.")
    print(f"           Questions: {s['total_questions']}  |  "
          f"Suspicious: {s['total_suspicious_activities']}  |  "
          f"Verdict: {s['overall_verdict']}\n")

    return full


# ── Helpers ────────────────────────────────────────────────────────────────

def _empty_full_report(session_id: str = "unknown") -> dict:
    return {
        "session_id":       session_id,
        "baseline_metrics": {},
        "questions":        [],
        "summary": {
            "total_questions": 0,
            "total_suspicious_activities": 0,
            "total_flags_raised": 0,
            "suspicious_q_nums": [],
            "overall_verdict": "PASS",
        },
    }


def _empty_report() -> dict:
    return {"baseline": {"wpm": 0.0, "pitch_variance": 0.0, "filler_ratio": 1.0}, "questions": []}


def _median(values: list[float]) -> float:
    return statistics.median(values) if values else 0.0


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        result = run_analysis_for_session(sys.argv[1])
        if result:
            print(json.dumps(result, indent=2))
