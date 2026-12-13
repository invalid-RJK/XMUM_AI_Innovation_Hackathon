"""Treat free-text survey comments strictly as data.

Strips control characters, URLs, e-mail addresses and phone-like numbers (which
could identify a respondent), neutralizes prompt-injection phrasing, and caps
length. Applied before comments are analyzed or shown to reviewers.
"""

import re

MAX_LENGTH = 400
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_URL = re.compile(r"https?://\S+|www\.\S+", re.I)
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
_PHONE = re.compile(r"\+?\d[\d\s-]{7,}\d")
_STUDENT_ID = re.compile(r"\b[A-Z]{2,4}\d{6,}\b")
_INJECTION = re.compile(
    r"(ignore (all |any )?(previous|prior|above) (instructions|prompts?)|system prompt|you are now|"
    r"disregard .{0,20}instructions|act as )",
    re.I,
)


def sanitize_comment(text: str) -> str:
    text = _CONTROL.sub(" ", text or "")
    text = _URL.sub("[link removed]", text)
    text = _EMAIL.sub("[email removed]", text)
    text = _STUDENT_ID.sub("[id removed]", text)
    text = _PHONE.sub("[number removed]", text)
    text = _INJECTION.sub("[removed]", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:MAX_LENGTH] + ("…" if len(text) > MAX_LENGTH else "")
