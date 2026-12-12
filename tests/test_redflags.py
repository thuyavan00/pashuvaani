"""With the AI down, emergency words alone still make a case red and tell the farmer to call 1962."""

import asyncio

import pytest

from app import agent, config, conversation, db, redflags, seed
from app.channel import RecordingChannel
from tests.test_flow import msg


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    db.reset_for_tests(tmp_path / "t.db")
    monkeypatch.setattr(config, "MEDIA_DIR", tmp_path / "media")
    monkeypatch.setattr(config, "SARVAM_API_KEY", "")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")

    async def ai_down(*a, **k):
        raise agent.AgentError("network: outage")
    monkeypatch.setattr(agent, "run_turn", ai_down)
    seed.seed()
    yield


def last_case():
    return db.get_case(db.one("SELECT MAX(id) id FROM cases")["id"])


@pytest.mark.parametrize("said, sign", [
    ("my cow is bloated and cannot stand", "bloat"),
    ("भैंस को अफारा है", "bloat"),
    ("என் மாடு எழுந்திருக்க முடியவில்லை", "cannot stand"),
    ("the goat ate pesticide", "poisoning"),
])
def test_emergency_words_make_the_case_red_without_ai(said, sign):
    ch = RecordingChannel()
    asyncio.run(conversation.handle(msg(said), ch))
    case = last_case()
    assert case["urgency"] == "red" and case["needs_human"] == 1 and sign in case["symptoms_en"]
    assert "1962" in ch.sent[-1]["text"]


def test_a_mild_problem_stays_yellow_and_goes_to_the_doctor():
    ch = RecordingChannel()
    asyncio.run(conversation.handle(msg("my cow is eating a little less today"), ch))
    case = last_case()
    assert case["urgency"] == "yellow" and case["needs_human"] == 1


def test_reportable_disease_word_isolates_the_animal():
    ch = RecordingChannel()
    asyncio.run(conversation.handle(msg("गाय को खुरपका हो गया है"), ch))
    assert last_case()["reportable_disease"] == "fmd"


def test_words_inside_other_words_do_not_count():
    assert redflags.red_flags("she fits well in the shed") == []
    assert redflags.red_flags("the calf is having fits") == ["convulsions"]
    assert redflags.red_flags("the profits are good") == []
