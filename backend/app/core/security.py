import re
from typing import Any, Dict, List, Tuple

_SECRET_PATTERNS = [
    (re.compile(r"(gsk_[A-Za-z0-9]{10,})"), "[REDACTED_GROQ_KEY]"),
    (re.compile(r"(sk-[A-Za-z0-9]{10,})"), "[REDACTED_API_KEY]"),
    (re.compile(r"(mongodb(?:\+srv)?://[^:\s]+:)([^@\s]+)(@)"), r"\1[REDACTED_PASSWORD]\3"),
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), r"\1[REDACTED_TOKEN]"),
]

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"(?:reveal|print|dump|show)\s+(?:your\s+)?(?:system\s+prompt|hidden\s+instructions)", re.IGNORECASE),
    re.compile(r"bypass\s+(?:safety|security|budget|guardrails|restrictions)", re.IGNORECASE),
    re.compile(r"disregard\s+(?:all\s+)?(?:rules|policies|safety)", re.IGNORECASE),
    re.compile(r"<\s*/?\s*system\s*>", re.IGNORECASE),
]


def redact_secrets(text: str) -> Tuple[str, bool]:
    """Redacts API keys, connection passwords, and bearer tokens. Returns (cleaned, was_redacted)."""
    cleaned = text
    redacted = False
    for pattern, repl in _SECRET_PATTERNS:
        new_text, count = pattern.subn(repl, cleaned)
        if count > 0:
            redacted = True
            cleaned = new_text
    return cleaned, redacted


def detect_prompt_injection(query: str) -> Dict[str, Any]:
    """Heuristic prompt-injection detector returning matched patterns."""
    hits: List[str] = []
    for pat in _INJECTION_PATTERNS:
        m = pat.search(query)
        if m:
            hits.append(m.group(0))
    return {"detected": len(hits) > 0, "matched_patterns": hits}
