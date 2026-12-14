"""Treat free-text survey comments strictly as data.

Strips URLs, e-mail addresses, student IDs and phone-like numbers (which could identify a respondent),
then neutralizes prompt injection with the shared rules in `services/llm/prompt_guard.py` (invisible
characters, tag-like markup, role markers, model control tokens, instruction-override phrasing) and caps
length. Applied before comments are analyzed or shown to reviewers.
"""

import re

from app.services.llm.prompt_guard import neutralize

MAX_LENGTH = 400
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_URL = re.compile(r"\b(?:https?|ftp|file|data|javascript):\S+|\bwww\.\S+", re.I)
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
_PHONE = re.compile(r"\+?\d[\d\s-]{7,}\d")
_STUDENT_ID = re.compile(r"\b[A-Z]{2,4}\d{6,}\b")


def sanitize_comment(text: str) -> str:
    text = _CONTROL.sub(" ", text or "")
    text = _URL.sub("[link removed]", text)
    text = _EMAIL.sub("[email removed]", text)
    text = _STUDENT_ID.sub("[id removed]", text)
    text = _PHONE.sub("[number removed]", text)
    return neutralize(text, max_len=MAX_LENGTH)
