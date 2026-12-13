"""The life of a case: one animal, one problem, one number. A new animal never slips into a case a doctor is
working on; a doctor can hold two cases and answer each with Telegram's Reply; closed cases stay closed."""

import asyncio

from app import agent, conversation, config, db, doctors, lifecycle, messaging
from app.channel import InboundMessage
from tests.test_doctor_bot import fake, fresh_db, link_both, msg, offer, tap, two_doctors, run  # noqa: F401


def farmer_with_case(animal="Ashwini", chat=777):
    farmer = db.get_or_create_farmer(f"tg:{chat}", "Naveen")
    db.update_farmer(farmer["id"], language="en", phone="+919999")
    aid = db.execute("INSERT INTO animals(farmer_id, name, name_en, species, created_at) VALUES(?,?,?, 'cow', ?)",
                     (farmer["id"], animal, animal, db.now()))
    cid = db.create_case(farmer, None)
    db.update_case(cid, status="advised", urgency="yellow", species="cow", animal_id=aid,
                   condition_en="Skin lumps", symptoms_en=["lumps on face"])
    return db.one("SELECT * FROM farmers WHERE id=?", (farmer["id"],)), cid


def said(text, n):
    return InboundMessage(channel_id="tg:777", ext_id=f"tg:777:{n}", kind="text", text=text)


def doctor_on(cid, a, b):
    async def go():
        bot = messaging.telegram
        await link_both(bot, a, b)
        await offer(cid)
        await bot.handle_update(tap(555, 10, f"acc:{cid}"))
    run(go())


def _quiet(cid, seconds):
    db.execute("UPDATE messages SET created_at=created_at-? WHERE case_id=?", (seconds, cid))
    db.execute("UPDATE cases SET claimed_at=claimed_at-? WHERE id=?", (seconds, cid))


def test_a_new_cow_while_the_doctor_is_on_the_old_case_is_asked_about_then_gets_its_own_case(fake, monkeypatch):
    """The phone test: Deepak's sores went to Dr. Sanjeevi under Ashwini's case number. Not any more."""
    a, b = two_doctors()
    farmer, old = farmer_with_case()
    doctor_on(old, a, b)
    _quiet(old, 2 * config.REPLY_WINDOW_SECONDS)          # an hour later
    turns = []

    async def triage(ch, farmer, conv, text, *a, **k):
        turns.append((conv["case_id"], text))
    monkeypatch.setattr(conversation, "run_agent_turn", triage)
    before = len(fake.to(555))

    async def go():
        bot = messaging.telegram
        await conversation.handle(said("my cow Deepak has sores all over its face", 1), bot)
        assert conversation._pending["tg:777"]["case_id"] == old            # asked, not forwarded
        assert any("Ashwini, or a new animal" in m["text"] for m in fake.to(777))
        buttons = [m for m in fake.to(777) if "which:new" in str(m.get("reply_markup"))]
        assert buttons
        await bot.handle_update(tap(777, 50, "which:new", 1))
        await asyncio.gather(*list(doctors._tasks))

    run(go())
    assert len(fake.to(555)) == before                                      # the doctor got nothing
    new_case, text = turns[0]
    assert new_case != old and "Deepak" in text                             # PashuVaani asks its questions
    assert db.one("SELECT case_id FROM messages WHERE transcript LIKE '%Deepak%'")["case_id"] == new_case


def test_same_animal_button_sends_the_message_to_the_doctor(fake, monkeypatch):
    a, b = two_doctors()
    farmer, old = farmer_with_case()
    doctor_on(old, a, b)
    _quiet(old, 2 * config.REPLY_WINDOW_SECONDS)

    async def no_triage(*a, **k):
        raise AssertionError("this was for the doctor")
    monkeypatch.setattr(conversation, "run_agent_turn", no_triage)

    async def go():
        bot = messaging.telegram
        await conversation.handle(said("she has a fever now", 2), bot)
        await bot.handle_update(tap(777, 51, f"which:case:{old}", 1))
        await asyncio.gather(*list(doctors._tasks))

    run(go())
    assert any("she has a fever now" in m["text"] for m in fake.to(555))
    assert any(f"#{old}" in m["text"] for m in fake.to(555) if "fever" in m["text"])   # labelled with the case


def test_a_quick_answer_or_naming_the_animal_goes_straight_to_the_doctor(fake, monkeypatch):
    a, b = two_doctors()
    farmer, old = farmer_with_case()
    doctor_on(old, a, b)

    async def no_triage(*a, **k):
        raise AssertionError("this was for the doctor")
    monkeypatch.setattr(conversation, "run_agent_turn", no_triage)

    async def go():
        bot = messaging.telegram
        await conversation.handle(said("no, not eating", 3), bot)          # right after the doctor: an answer
        _quiet(old, 2 * config.REPLY_WINDOW_SECONDS)
        await conversation.handle(said("Ashwini is a bit better", 4), bot)  # names this case's animal
        await asyncio.gather(*list(doctors._tasks))

    run(go())
    texts = " ".join(m["text"] for m in fake.to(555))
    assert "not eating" in texts and "a bit better" in texts
    assert "tg:777" not in conversation._pending


def test_one_doctor_two_cases_reply_picks_the_case_and_both_farmers_reach_the_doctor(fake, monkeypatch):
    a, b = two_doctors()
    f1, c1 = farmer_with_case("Ashwini", 777)
    f2, c2 = farmer_with_case("Lakshmi", 888)

    async def translate(text, lang):
        return agent.DoctorReply(doctor_language="en", text_for_farmer=text, text_en=text)
    monkeypatch.setattr(agent, "doctor_reply_for_farmer", translate)

    async def no_triage(*a, **k):
        raise AssertionError("this was for the doctor")
    monkeypatch.setattr(conversation, "run_agent_turn", no_triage)

    async def go():
        bot = messaging.telegram
        await link_both(bot, a, b)
        for cid in (c1, c2):
            await offer(cid)
            await bot.handle_update(tap(555, 10 + cid, f"acc:{cid}"))
        assert doctors._vet(a["id"])["active_case_id"] == c2
        # a Reply to a message labelled with case c1 goes to c1's farmer, not the current case
        reply = msg(555, 90, text="Give her warm water")
        reply["message"]["reply_to_message"] = {"message_id": 5, "caption": f"👨‍🌾 #{c1} · Ashwini (cow) · Naveen"}
        await bot.handle_update(reply)
        await asyncio.gather(*list(doctors._tasks))
        await bot.handle_update(tap(555, 92, f"sw:{c2}", 6))                  # back to Lakshmi's case
        assert doctors._vet(a["id"])["active_case_id"] == c2
        # Ashwini's farmer answers: still reaches the doctor, labelled with Ashwini's case
        await conversation.handle(InboundMessage(channel_id="tg:777", ext_id="tg:777:95", kind="text",
                                                 text="she is not eating"), bot)
        await asyncio.gather(*list(doctors._tasks))
        await bot.handle_update(msg(555, 91, text="🩺 My cases"))

    run(go())
    assert any(f"#{c1}" in m["text"] and "not eating" in m["text"] for m in fake.to(555))
    assert [m["case_id"] for m in db.query("SELECT case_id FROM messages WHERE sender='doctor'")] == [c1]
    listing = fake.to(555)[-1]["text"]
    assert f"#{c1}" in listing and f"#{c2}" in listing


def test_closing_a_case_frees_everyone_and_it_stays_closed(fake):
    a, b = two_doctors()
    farmer, cid = farmer_with_case()
    doctor_on(cid, a, b)

    async def go():
        bot = messaging.telegram
        await bot.handle_update(tap(555, 60, f"close:{cid}:referred", 1))
        return await doctors.accept(doctors._vet(b["id"]), cid)

    ok, said_ = run(go())
    c = db.get_case(cid)
    assert c["status"] == "closed" and c["closed_reason"] == "referred"
    assert doctors._vet(a["id"])["active_case_id"] is None
    assert doctors.talking_case(farmer["id"]) is None
    assert not ok and "closed" in said_
    assert any("closed this case" in m["text"] for m in fake.to(777))      # the farmer is told
    assert lifecycle.close(cid, "died") is False                             # never closed twice


def test_silent_cases_close_after_seven_days_but_demo_cases_do_not():
    _, real = farmer_with_case("Ashwini", 777)
    _, demo = farmer_with_case("Gauri", 778)
    _, fresh = farmer_with_case("Nandini", 779)
    db.update_case(demo, demo=1)
    week = (config.CASE_AUTO_CLOSE_DAYS + 1) * 24 * 3600
    for cid in (real, demo):
        db.execute("UPDATE cases SET created_at=created_at-? WHERE id=?", (week, cid))
    assert lifecycle.auto_close_due() == [real]
    assert db.get_case(real)["closed_reason"] == "no_reply"
    assert db.get_case(demo)["status"] != "closed" and db.get_case(fresh)["status"] != "closed"


# ---------------------------------------------------------------- emergency words while a doctor is talking

def test_emergency_words_in_a_reply_to_the_doctor_still_raise_the_alarm(fake, monkeypatch):
    a, b = two_doctors()
    farmer, cid = farmer_with_case()
    doctor_on(cid, a, b)

    async def no_triage(*a, **k):
        raise AssertionError("the doctor is on this case: no new AI turn needed")
    monkeypatch.setattr(conversation, "run_agent_turn", no_triage)

    async def go():
        await conversation.handle(said("she is bleeding from her nose now", 7), messaging.telegram)
        await asyncio.gather(*list(doctors._tasks))

    run(go())
    c = db.get_case(cid)
    assert c["urgency"] == "red" and c["needs_human"] == 1
    assert any("1962" in m["text"] for m in fake.to(777))                     # the farmer is told at once
    doc = " ".join(m["text"] for m in fake.to(555))
    assert "🚨 EMERGENCY" in doc and f"#{cid}" in doc and "bleeding from her nose" in doc
    assert "tg:777" not in conversation._pending                               # no "which animal?" first


def test_emergency_words_about_another_animal_start_an_emergency_case_at_once(fake):
    a, b = two_doctors()
    farmer, old = farmer_with_case()
    doctor_on(old, a, b)
    _quiet(old, 2 * config.REPLY_WINDOW_SECONDS)

    async def go():
        await conversation.handle(said("my bull is bleeding from his nose", 8), messaging.telegram)
        await asyncio.gather(*list(doctors._tasks))

    run(go())
    new = db.one("SELECT * FROM cases WHERE farmer_id=? AND id!=? ORDER BY id DESC", (farmer["id"], old))
    assert new and new["status"] == "escalated" and new["urgency"] == "red"    # emergency path, no read-back
    assert db.one("SELECT case_id FROM messages WHERE transcript LIKE '%bull is bleeding%'")["case_id"] == new["id"]
    assert db.get_case(old)["urgency"] == "yellow"                              # the old cow's case is unchanged
    assert "tg:777" not in conversation._pending
    assert any("1962" in m["text"] for m in fake.to(777))
