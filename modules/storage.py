"""
storage.py
----------
Persists all interview session data as structured JSON.

Session file layout
-------------------
sessions/
  <session_id>/
    session.json          ← full session record (schema below)
    audio/
      q1_answer.wav
      q2_answer.wav
      ...

session.json schema
-------------------
{
  "session_id":   "...",
  "created_at":   "2026-02-25T05:36:05+00:00",
  "updated_at":   "...",
  "finalised_at": "...",        # only present when complete
  "status":       "in_progress" | "completed" | "interrupted",
  "total_questions": 10,
  "interview_history": [
    {
      "question_number": 1,
      "question_text":   "Tell me about yourself...",
      "answer_text":     "I am a software engineer...",
      "audio_file_path": "sessions/<id>/audio/q1_answer.wav",
      "timestamp":       "2026-02-25T05:36:10+00:00",
      "audio_metrics": { ... }   # optional, added by listen.py
    },
    ...
  ]
}

A global index file `sessions/session_history.json` keeps a lightweight
registry of all sessions for quick listing without loading individual files.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ── Paths ──────────────────────────────────────────────────────────────────
BASE_DIR     = Path(__file__).resolve().parent.parent / "sessions"
HISTORY_FILE = BASE_DIR / "session_history.json"


# ── SessionStorage ─────────────────────────────────────────────────────────

class SessionStorage:
    """
    Manages all file I/O for a single interview session.

    Each answer entry uses the canonical schema:
        question_text    – exact question string presented to the candidate
        answer_text      – transcript of the spoken answer
        audio_file       – absolute path to the saved WAV file
        timestamp        – ISO-8601 UTC time the answer was recorded
    """

    def __init__(self, session_id: str, total_questions: int = 0):
        self.session_id      = session_id
        self.session_dir     = BASE_DIR / session_id
        self.audio_dir       = self.session_dir / "audio"
        self.session_path    = self.session_dir / "session.json"

        self.audio_dir.mkdir(parents=True, exist_ok=True)

        # Load existing session or initialise a fresh one
        if self.session_path.exists():
            self._data = self._load()
        else:
            self._data: dict[str, Any] = {
                "session_id":        session_id,
                "created_at":        _utcnow(),
                "updated_at":        _utcnow(),
                "status":            "in_progress",
                "total_questions":   total_questions,
                "interview_history": [],
            }
            self._save()
            _register_session(session_id)

    # ── Core write API ─────────────────────────────────────────────────────

    def save_answer(
        self,
        question_index:    int,
        question_text:     str,
        transcript:        str,
        audio_source_path: str | Path | None = None,
        extra:             dict | None = None,
    ) -> dict:
        """
        Append one Q&A entry to the session's interview_history.

        The entry always contains the four required fields:
            question_text, answer_text, audio_file, timestamp

        Any dict passed via *extra* (e.g. audio_metrics) is merged in.

        Parameters
        ----------
        question_index    : 0-based index.
        question_text     : The question that was asked.
        transcript        : The candidate's spoken answer (text).
        audio_source_path : Path to the recorded WAV; copied into session dir.
        extra             : Additional fields to embed in the entry.

        Returns
        -------
        The saved entry dict.
        """
        # ── Copy WAV into session storage ──────────────────────────────────
        audio_file_path: str | None = None
        if audio_source_path is not None:
            src = Path(audio_source_path)
            if src.exists():
                dest_name       = f"q{question_index + 1}_answer.wav"
                dest            = self.audio_dir / dest_name
                shutil.copy2(src, dest)
                audio_file_path = str(dest.resolve())

        # ── Build canonical entry ──────────────────────────────────────────
        entry: dict[str, Any] = {
            "question_number":  question_index,
            "question_text":    question_text,
            "answer_text":      transcript,
            "audio_file":       audio_file_path,
            "timestamp":        _utcnow(),
        }

        # Merge any extra fields
        if extra:
            entry.update(extra)

        # ── Persist ────────────────────────────────────────────────────────
        self._data["interview_history"].append(entry)
        self._data["updated_at"] = _utcnow()
        self._save()

        return entry

    def finalise(self, status: str = "completed") -> None:
        """Mark the session as done and record the final timestamp."""
        self._data["status"]       = status
        self._data["updated_at"]   = _utcnow()
        self._data["finalised_at"] = _utcnow()
        self._save()
        _update_session_registry(self.session_id, status)

    # ── Read helpers ───────────────────────────────────────────────────────

    def get_session(self) -> dict:
        """Return a deep copy of the full session document."""
        return json.loads(json.dumps(self._data))

    # Keep backwards-compatible name used by session_manager.py
    def get_metadata(self) -> dict:
        return self.get_session()

    def answers(self) -> list[dict]:
        """Return the full interview_history list."""
        return list(self._data.get("interview_history", []))

    def audio_path(self, question_index: int) -> Path | None:
        """Absolute path to the stored WAV for question *question_index* (0-based)."""
        p = self.audio_dir / f"q{question_index + 1}_answer.wav"
        return p if p.exists() else None

    def summary(self) -> str:
        d = self._data
        answered = len(d.get("interview_history", []))
        lines = [
            f"  Session ID  : {d['session_id']}",
            f"  Status      : {d['status']}",
            f"  Created     : {d['created_at']}",
            f"  Answered    : {answered} / {d.get('total_questions', '?')}",
            f"  File        : {self.session_path}",
        ]
        return "\n".join(lines)

    # ── IO helpers ─────────────────────────────────────────────────────────

    def _save(self) -> None:
        with open(self.session_path, "w", encoding="utf-8") as fh:
            json.dump(self._data, fh, indent=2, ensure_ascii=False)

    def _load(self) -> dict:
        with open(self.session_path, "r", encoding="utf-8") as fh:
            return json.load(fh)


# ── Global session history index ───────────────────────────────────────────

def _load_history() -> list[dict]:
    if not HISTORY_FILE.exists():
        return []
    with open(HISTORY_FILE, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _save_history(records: list[dict]) -> None:
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    with open(HISTORY_FILE, "w", encoding="utf-8") as fh:
        json.dump(records, fh, indent=2, ensure_ascii=False)


def _register_session(session_id: str) -> None:
    """Add a new session entry to the global history index."""
    records = _load_history()
    records.append({
        "session_id": session_id,
        "created_at": _utcnow(),
        "status":     "in_progress",
    })
    _save_history(records)


def _update_session_registry(session_id: str, status: str) -> None:
    """Update the status of an existing session in the history index."""
    records = _load_history()
    for rec in records:
        if rec["session_id"] == session_id:
            rec["status"]       = status
            rec["finalised_at"] = _utcnow()
            break
    _save_history(records)


# ── Public utility functions ────────────────────────────────────────────────

def list_sessions() -> list[str]:
    """Return all session IDs, newest first."""
    if not BASE_DIR.exists():
        return []
    return sorted(
        (p.name for p in BASE_DIR.iterdir() if p.is_dir()),
        reverse=True,
    )


def load_session(session_id: str) -> dict | None:
    """Load the full session.json for *session_id*, or None if not found."""
    path = BASE_DIR / session_id / "session.json"
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


# Backwards-compatible alias
def load_session_metadata(session_id: str) -> dict | None:
    return load_session(session_id)


def load_all_sessions() -> list[dict]:
    """Load and return every session document, newest first."""
    results = []
    for sid in list_sessions():
        doc = load_session(sid)
        if doc:
            results.append(doc)
    return results


# ── Internal ───────────────────────────────────────────────────────────────

def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
