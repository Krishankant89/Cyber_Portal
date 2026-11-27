import re

INJECTION_PATTERNS = [
    r"ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions",
    r"you\s+are\s+now",
    r"disregard\s+(?:all\s+)?(?:previous|prior|your|safety(?:\s+rules)?)",
    r"forget\s+(?:all\s+)?(?:your|the)",
    r"new\s+(?:system\s+)?instructions?:",
    r"act\s+as\s+(?:a\s+)?(?:different|unrestricted|new|dan)",
    r"pretend\s+(?:you\s+are|to\s+be)",
    r"system\s*(?:prompt|instruction)",
    r"<\|(?:im_start|im_end|endoftext)\|>",
    r"jailbreak",
    r"dan\s+mode",
    r"developer\s+mode",
]

MAX_INPUT_LENGTH = 5000


def sanitise_user_input(text: str) -> str:
    """Apply a secondary prompt-injection filter; output remains untrusted."""
    if not text:
        return text

    text = text[:MAX_INPUT_LENGTH]
    for pattern in INJECTION_PATTERNS:
        text = re.sub(pattern, "[FILTERED]", text, flags=re.IGNORECASE)

    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    return text.strip()