"""Claude is the backup brain when every Gemini model is busy (and only when its key is set)."""
import asyncio

import pytest

from app import agent, config, gemini


def _turn():
    return agent.TriageTurn.model_construct(action="ask_followup")


def test_claude_answers_when_gemini_is_busy(monkeypatch):
    monkeypatch.setattr(gemini, "enabled", lambda: True)
    monkeypatch.setattr(agent, "build_user_content", lambda *a, **k: [{"type": "text", "text": "x"}])
    monkeypatch.setattr(agent, "_gemini_parts", lambda c: [{"text": "x"}])

    async def busy(*a, **k):
        raise gemini.GeminiBusy("every model overloaded (503)")
    monkeypatch.setattr(gemini, "generate_json", busy)
    used = {}

    async def claude(ctx, msg, photos, effort=None):
        used["effort"] = effort
        return _turn()
    monkeypatch.setattr(agent, "_claude_turn", claude)

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert asyncio.run(agent.run_turn({}, "my cow is sick", [])).action == "ask_followup"
    assert used["effort"] == config.CLAUDE_FALLBACK_EFFORT

    monkeypatch.setenv("ANTHROPIC_API_KEY", "")          # no Claude key: the farmer hears "busy", as before
    with pytest.raises(agent.AgentBusy):
        asyncio.run(agent.run_turn({}, "my cow is sick", []))

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")  # Claude fails too: still "busy", never worse

    async def claude_down(*a, **k):
        raise agent.AgentError("network: down")
    monkeypatch.setattr(agent, "_claude_turn", claude_down)
    with pytest.raises(agent.AgentBusy):
        asyncio.run(agent.run_turn({}, "my cow is sick", []))
