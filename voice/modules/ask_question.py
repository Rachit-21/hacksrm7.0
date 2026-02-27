"""
ask_question.py
---------------
Manages the interview question bank and tracks progress through the session.
"""

# ── Question bank ──────────────────────────────────────────────────────────
QUESTIONS = [
    "Tell me about yourself and your professional background.",
    "What is your greatest professional strength, and how have you applied it?",
    "Describe a challenging situation you faced at work and how you overcame it.",
    "Where do you see yourself professionally in the next five years?",
    "Why are you interested in this role and our company?",
    "Walk me through a project you are particularly proud of.",
    "How do you handle tight deadlines and high-pressure situations?",
    "Describe a time when you had to collaborate with a difficult team member.",
    "What motivates you to perform your best at work?",
    "Do you have any questions you would like to ask us?",
]


class QuestionManager:
    """Iterates through the question bank and tracks the current state."""

    def __init__(self, questions: list[str] | None = None):
        self._questions = questions if questions is not None else QUESTIONS
        self._index = 0

    # ── Public API ─────────────────────────────────────────────────────────

    @property
    def total(self) -> int:
        return len(self._questions)

    @property
    def current_index(self) -> int:
        return self._index

    @property
    def has_next(self) -> bool:
        return self._index < len(self._questions)

    def current_question(self) -> str | None:
        """Return the current question text without advancing."""
        if self.has_next:
            return self._questions[self._index]
        return None

    def next_question(self) -> str | None:
        """Return and advance to the next question. Returns None when exhausted."""
        if self.has_next:
            q = self._questions[self._index]
            self._index += 1
            return q
        return None

    def reset(self) -> None:
        """Reset iteration to the beginning."""
        self._index = 0

    def progress_label(self) -> str:
        """Human-readable progress, e.g. 'Question 3 of 10'."""
        displayed = min(self._index, self.total)
        return f"Question {displayed} of {self.total}"
