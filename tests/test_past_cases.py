"""The farmer asks about an earlier case ("what happened to my goat?"): PashuVaani answers from that case,
asks when it is unclear, and never starts a new triage for a question. A new sickness is still a new case,
and emergency words still go straight to the emergency path."""

import asyncio

from app import agent, conversation, db, doctors, lifecycle, messaging
from app.channel import InboundMessage
from tests.test_doctor_bot import fake, fresh_db, run, tap  # noqa: F401
from tests.test_flow import FakeAgent, turn


def goat_case_closed():
    farmer = db.get_or_create_farmer("tg:777", "Naveen")
    db.update_farmer(farmer["id"], language="en", phone="+919999")
    aid = db.execute("INSERT INTO animals(farmer_id, name, name_en, species, created_at) VALUES(?,?,?,'goat',?)",
                     (farmer["id"], "Megarajan", "Megarajan", db.now()))
    cid = db.create_case(farmer, None)
    db.update_case(cid, status="escalated", urgency="red", species="goat", animal_id=aid,
                   condition_en="Bleeding from ear", facts_en="Goat Megarajan bleeding from the ear")
    db.add_message(case_id=cid, farmer_id=farmer["id"], direction="out", kind="text", sender="doctor",
                   transcript="Sending ambulance now", translation_en="Sending ambulance now")
    lifecycle.close(cid, "referred")
    return db.one("SELECT * FROM farmers WHERE id=?", (farmer["id"],)), cid, aid


def ask(text, n):
    return InboundMessage(channel_id="tg:777", ext_id=f"tg:777:{n}", kind="text", text=text)


def test_what_happened_to_my_goat_is_answered_from_the_closed_case_not_triaged(fake, monkeypatch):
    farmer, old, _ = goat_case_closed()
    ai = FakeAgent([turn(language="en", action="about_past_case", past_case_id=old,
                         reply_text="Dr. Sanjeevi closed Megarajan's case; he sent an ambulance. Any new problem?")])
    monkeypatch.setattr(agent, "run_turn", ai)
    run(conversation.handle(ask("What happened to my goat Megarajan?", 1), messaging.telegram))

    ctx = ai.contexts[0]
    past = ctx["recent_cases"][0]
    assert past["case_id"] == old and past["problem"] == "Bleeding from ear" and past["status"] == "ended"
    assert past["how_it_ended"] == "Referred to a clinic" and past["doctor_last_words"] == ["Sending ambulance now"]
    assert "about_past_case" in ctx["allowed_actions"]
    asked = db.one("SELECT * FROM cases WHERE id!=? ORDER BY id DESC LIMIT 1", (old,))
    assert asked["status"] == "info"                                  # not a new case on the doctors' lists
    assert db.get_conversation("tg:777") is None
    assert db.get_case(old)["status"] == "closed"                     # never reopened
    assert not db.query("SELECT 1 AS x FROM case_offers")             # no doctor was offered anything
    assert any("ambulance" in m["text"] for m in fake.to(777))


def test_a_case_number_that_is_not_the_farmers_is_rejected(fake, monkeypatch):
    farmer, old, _ = goat_case_closed()
    ai = FakeAgent([turn(language="en", action="about_past_case", past_case_id=999, reply_text="made up"),
                    turn(language="en", action="about_past_case", past_case_id=old, reply_text="It was referred.")])
    monkeypatch.setattr(agent, "run_turn", ai)
    run(conversation.handle(ask("what about my goat", 2), messaging.telegram))
    assert "past_case_id must be one of recent_cases" in ai.contexts[1]["correction"]
    assert not any("made up" in m["text"] for m in fake.to(777))


def test_unclear_asks_with_buttons_and_each_button_does_the_right_thing(fake, monkeypatch):
    farmer, old, _ = goat_case_closed()
    ai = FakeAgent([
        turn(language="en", action="ask_if_past_case", past_case_id=old,
             reply_text="Are you asking about Megarajan's ear bleeding, or is this a new problem?"),
        turn(language="en", action="ask_followup", reply_text="What signs do you see?"),
    ])
    monkeypatch.setattr(agent, "run_turn", ai)

    async def go():
        bot = messaging.telegram
        await conversation.handle(ask("my goat Megarajan", 3), bot)
        buttons = [m for m in fake.to(777) if "past:new" in str(m.get("reply_markup"))]
        assert buttons and f"past:case:{old}" in str(buttons[0]["reply_markup"])
        assert "Megarajan" in str(buttons[0]["reply_markup"])
        await bot.handle_update(tap(777, 60, "past:new", 1))

    run(go())
    second = ai.contexts[1]
    assert "about_past_case" not in second["allowed_actions"]              # "new problem": straight to triage
    assert db.get_conversation("tg:777")["followups_asked"] == 1


def test_that_case_button_makes_the_ai_answer_about_it(fake, monkeypatch):
    farmer, old, _ = goat_case_closed()
    ai = FakeAgent([
        turn(language="en", action="ask_if_past_case", past_case_id=old, reply_text="That case, or new?"),
        turn(language="en", action="about_past_case", past_case_id=old, reply_text="It was referred to a clinic."),
    ])
    monkeypatch.setattr(agent, "run_turn", ai)

    async def go():
        bot = messaging.telegram
        await conversation.handle(ask("my goat", 4), bot)
        await bot.handle_update(tap(777, 61, f"past:case:{old}", 1))

    run(go())
    assert ai.contexts[1]["allowed_actions"] == ["about_past_case"]
    assert any("referred to a clinic" in m["text"] for m in fake.to(777))
    assert db.get_conversation("tg:777") is None


def test_emergency_words_never_get_the_past_case_answer(fake, monkeypatch):
    farmer, old, _ = goat_case_closed()
    ai = FakeAgent([turn(language="en", action="confirm_facts", urgency="red", reply_text="Bleeding from nose?",
                         facts_readback_en="Megarajan bleeding from the nose", condition_en="Bleeding")])
    monkeypatch.setattr(agent, "run_turn", ai)
    run(conversation.handle(ask("Megarajan is bleeding from his nose again", 5), messaging.telegram))
    assert "about_past_case" not in ai.contexts[0]["allowed_actions"]


def test_a_new_sickness_of_the_same_animal_shows_the_old_case_to_the_doctor(fake):
    farmer, old, aid = goat_case_closed()
    cid = db.create_case(farmer, None)
    db.update_case(cid, status="advised", urgency="yellow", species="goat", animal_id=aid, condition_en="Diarrhoea")
    card = doctors.summary(doctors._case(cid))
    assert f"🔁 Same animal: #{old} Bleeding from ear (red), referred to a clinic" in card
