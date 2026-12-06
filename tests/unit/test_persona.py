import pytest
from core.persona import load_system_prompt, get_persona_prompt


def test_load_system_prompt():
    """Verify that the new AIKO system prompt template loads cleanly without old conflicting directives."""
    prompt = load_system_prompt()
    assert "# AIKO" in prompt
    assert "## Who she is" in prompt
    assert "## Guests" in prompt
    assert "<emotion>" in prompt
    assert "<system_initialization>" not in prompt


def test_get_persona_prompt_master():
    """Verify that the full persona prompt renders for Omax without guest overrides."""
    prompt = get_persona_prompt(is_master=True)
    assert "# AIKO" in prompt
    assert "CURRENT CONTEXT" in prompt
    assert "[SESSION ROLE]" not in prompt


def test_get_persona_prompt_guest():
    """Verify that the full persona prompt renders cleanly for guest sessions."""
    prompt = get_persona_prompt(is_master=False)
    assert "# AIKO" in prompt
    assert "CURRENT CONTEXT" in prompt
    assert "[SESSION ROLE]" in prompt
