"""A clear question about something else gets "I only help with livestock", not "please speak again"; a photo of
something else (no animal, or another kind of animal) gets "please send the right photo". Emergency words win."""

from app import agent, conversation, db, languages
from app.channel import InboundMessage, RecordingChannel
from tests.test_flow import FakeAgent, fresh_db, msg, run, turn  # noqa: F401


def test_off_topic_gets_the_livestock_only_answer(monkeypatch):
    monkeypatch.setattr(agent, "run_turn", FakeAgent([
        turn(language="en", off_topic=True, transcript_en="Who won the cricket match yesterday?"),
        turn(language="en", off_topic=True, transcript_en="Tell me a joke"),
    ]))
    ch = RecordingChannel()
    run(conversation.handle(msg("Who won the cricket match yesterday?"), ch))
    run(conversation.handle(msg("Tell me a joke"), ch))
    said = [m["text"] for m in ch.sent]
    assert said[-1] == said[-2] == languages.phrase("off_topic", "en")
    assert not any(languages.phrase("not_heard", "en") in s for s in said)       # never "speak again"
    assert not db.one("SELECT 1 FROM cases WHERE urgency IS NOT NULL")


def test_emergency_words_beat_off_topic(monkeypatch):
    monkeypatch.setattr(agent, "run_turn", FakeAgent([
        turn(language="en", off_topic=True, transcript_en="my cow cannot stand"),
    ] * 3))
    ch = RecordingChannel()
    run(conversation.handle(msg("my cow cannot stand"), ch))
    assert languages.phrase("off_topic", "en") not in ch.sent[-1]["text"]
    assert db.one("SELECT urgency FROM cases ORDER BY id DESC")["urgency"] == "red"


def _photo(tmp_path):
    p = tmp_path / "pic.jpg"
    p.write_bytes(b"\xff\xd8\xff\xe0" + b"0" * 100)
    return str(p)


def test_photo_of_another_animal_asks_for_the_right_one(monkeypatch, tmp_path):
    monkeypatch.setattr(agent, "run_turn", FakeAgent([
        turn(language="en", action="ask_followup", reply_text="How many days? Is she eating? Please send a photo.",
             animal="cow", symptoms_en=["lumps on skin"]),
        turn(language="en", action="confirm_facts", photo_shows="goat", animal="cow",
             reply_text="You said ... is that right?"),
        turn(language="en", action="confirm_facts", photo_shows="no_animal", animal="cow",
             reply_text="You said ... is that right?"),
    ]))
    ch = RecordingChannel()
    run(conversation.handle(msg("my cow has lumps on her skin"), ch))
    run(conversation.handle(InboundMessage(channel_id="sim:t1", ext_id="p1", kind="image", media_path=_photo(tmp_path)), ch))
    assert ch.sent[-1]["text"] == languages.phrase("wrong_photo", "en")
    run(conversation.handle(InboundMessage(channel_id="sim:t1", ext_id="p2", kind="image", media_path=_photo(tmp_path)), ch))
    assert ch.sent[-1]["text"] == languages.phrase("not_animal_photo", "en")
    conv = db.get_conversation("sim:t1")
    assert conv and conv["stage"] == "gathering"                   # still waiting for the right photo


def test_the_ai_is_told_to_keep_only_the_corrected_words():
    assert "Keep only the" in agent.SYSTEM_PROMPT and "on the thigh" in agent.SYSTEM_PROMPT


def test_photo_check_rules():
    from app.conversation import photo_problem
    t = lambda shows: turn(photo_shows=shows)
    assert photo_problem(t("no_animal"), "cow", True) == "not_relevant"
    assert photo_problem(t("goat"), "cow", True) == "wrong_animal"
    assert photo_problem(t("buffalo"), "cow", True) is None          # look alike
    assert photo_problem(t("cow"), "cow", True) is None
    assert photo_problem(t("dog"), None, True) is None                # nothing named yet
    assert photo_problem(t("goat"), "cow", False) is None             # old photo, new words
