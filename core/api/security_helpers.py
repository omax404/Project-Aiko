"""
core/api/security_helpers.py
────────────────────────────
Credential redaction, DPAPI/Fernet tree encryption, and prompt-injection
input sanitization helpers shared across HTTP and WebSocket API layers.
"""
import re
from core.security import policy_engine
from core.structured_logger import system_logger

# Comprehensive sensitive key patterns for automatic redaction
_REDACTED_KEY_PATTERNS = {
    "API_KEY", "DEEPSEEK_API_KEY", "GEMINI_API_KEY", "DISCORD_TOKEN",
    "TELEGRAM_TOKEN", "TWITCH_TOKEN", "SPOTIFY_CLIENT_SECRET", "TTS_KEY",
    "STT_KEY", "IMAGE_GEN_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY",
    "MISTRAL_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "EMAIL_PASSWORD",
    "SECRET_KEY", "AIKO_SECRET_KEY", "AIKO_MASTER_SECRET", "JWT_SECRET",
    "AUTH_TOKEN", "ACCESS_TOKEN", "REFRESH_TOKEN", "DEEPCRAWL_API_KEY", "DEEPCRAWL_KEY",
}
_SENSITIVE_SUBSTRINGS = ("SECRET", "TOKEN", "PASSWORD", "PASSWD", "CREDENTIAL", "PRIVATE")

# `_redact_secrets` masks secrets as "<up-to-4-char preview>...***". Anything the
# client echoes back in that shape is the mask, not a real new value, so the
# settings merge must keep the stored credential instead of overwriting it.
_MASK_SUFFIX = "***"
_SECRET_VALUE_RE = re.compile(
    r'(?i)(sk-[A-Za-z0-9_\-]{16,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}'
    r'|xox[baprs]-[A-Za-z0-9\-]{10,}|AIza[0-9A-Za-z_\-]{20,}|AKIA[0-9A-Z]{16})'
)


def _mask_secret(value) -> str:
    """Mask a scalar secret while keeping a short troubleshooting preview."""
    if not value:
        return ""
    text = str(value)
    return f"{text[:4]}...***"


def _mask_embedded_secrets(text: str) -> str:
    """Mask credential-shaped substrings inside otherwise non-sensitive values."""
    return _SECRET_VALUE_RE.sub(lambda m: _mask_secret(m.group(0)), text)


def _is_masked_value(value) -> bool:
    """True when a settings value is a redaction mask rather than real input."""
    return (
        isinstance(value, str)
        and value.endswith(_MASK_SUFFIX)
        and len(value) <= 64
    )


def _encrypt_settings_tree(value, key: str = ""):
    """Encrypt secret fields before settings reach persistent JSON storage."""
    if isinstance(value, dict):
        return {name: _encrypt_settings_tree(item, str(name)) for name, item in value.items()}
    if isinstance(value, list):
        return [_encrypt_settings_tree(item, key) for item in value]
    if isinstance(value, str) and value and not _is_masked_value(value):
        key_upper = key.upper()
        sensitive = (
            "SECRET" in key_upper or "TOKEN" in key_upper or "PASSWORD" in key_upper
            or "API_KEY" in key_upper or key_upper.endswith(("_KEY", "_CREDENTIAL"))
        )
        if sensitive and not value.startswith(("dpapi:v2:", "fernet:v2:", "enc:")):
            from core.config_manager import encrypt_string
            return encrypt_string(value)
    return value


def _redact_secrets(data: dict) -> dict:
    """Recursively redact sensitive credentials in configuration payloads."""
    safe = {}
    for k, v in data.items():
        k_upper = str(k).upper()
        is_sensitive = (
            k_upper in _REDACTED_KEY_PATTERNS
            or any(sub in k_upper for sub in _SENSITIVE_SUBSTRINGS)
            or k_upper.endswith(("_API_KEY", "_SECRET_KEY", "_PRIVATE_KEY", "_AUTH_KEY"))
        )
        if is_sensitive:
            # Never stringify whole containers: their repr can leak values that
            # the key-name heuristic alone would have hidden.
            safe[k] = "***" if isinstance(v, (dict, list)) else _mask_secret(v)
        elif isinstance(v, dict):
            safe[k] = _redact_secrets(v)
        elif isinstance(v, list):
            safe[k] = [
                _redact_secrets(item) if isinstance(item, dict)
                else _mask_embedded_secrets(item) if isinstance(item, str)
                else item
                for item in v
            ]
        elif isinstance(v, str):
            safe[k] = _mask_embedded_secrets(v)
        else:
            safe[k] = v
    return safe


def _sanitize_input(text: str) -> tuple[str, bool, str]:
    """
    Sanitize and validate user input before it reaches the brain.

    Returns:
        (sanitized_text, is_safe, rejection_reason)
    """
    # Strip null bytes and control characters
    cleaned = text.replace('\x00', '').strip()
    cleaned = ''.join(c for c in cleaned if c == '\n' or ord(c) >= 32)

    # Length cap (match API contract max_length=50000)
    if len(cleaned) > 50000:
        system_logger.info(f"Input truncated: length {len(cleaned)} exceeds 50000 chars")
        cleaned = cleaned[:50000]

    # Injection detection
    is_blocked, confidence = policy_engine.detect_injection(cleaned)
    if is_blocked:
        system_logger.warning(
            f"SECURITY: Blocked injection attempt (confidence={confidence:.2f}): "
            f"'{cleaned[:80]}...'"
        )
        return cleaned, False, "Message rejected by security policy."

    return cleaned, True, ""
