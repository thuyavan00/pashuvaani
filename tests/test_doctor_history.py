"""A doctor's own case history on Telegram ("🗂 All my cases"), and check-ins the doctor schedules: PashuVaani
asks the farmer at that time, in their language, and the answer comes back to the doctor."""

import asyncio

from app import agent, conversation, db, doctors, messaging
from app.channel import InboundMessage
from tests.test_doctor_bot import fake, fresh_db, msg, run, tap  # noqa: F401
from tests.test_flow import FakeAgent, turn
from tests.test_lifecycle import doctor_on, farmer_with_case, two_doctors


def test_all_my_cases_lists_every_case_short_with_reminder_buttons(fake):
    a, b = two_doctors()
    f1, c1 = farmer_with_case("Ashwini", 777)
    f2, c2 = farmer_with_case("Lakshmi", 888)
    doctor_on(c1, a, b)

    async def go():
        bot = messaging.telegram
        doctors.case_ready(c2)
        await asyncio.gather(*list(doctors._tasks))
        await bot.handle_update(tap(555, 20, f"acc:{c2}"))
        await bot.handle_update(tap(555, 21, f"close:{c1}:referred", 3))
        await bot.handle_update(msg(555, 22, text="🗂 All my cases"))

    run(go())
    out = fake.to(555)[-1]
    text = out["text"]
    assert "🗂 Your cases (2 most recent · 1 open)" in text
    assert f"#{c1} · Ashwini (cow)" in text and "Closed: referred to a clinic" in text
    assert f"#{c2} · Lakshmi (cow)" in text and "Open" in text
    assert len(text.splitlines()) <= 6                                      # short: one line a case
    assert {f"fu:{c1}", f"fu:{c2}"} <= {x["callback_data"] for row in out["reply_markup"]["inline_keyboard"] for x in row}


def test_slash_history_works_too():
    assert doctors.command_of("/history")[0] == "history"
    assert doctors.command_of("all my cases")[0] == "history"
    assert doctors.command_of("my cases")[0] == "mine"                       # open cases, as before
    assert doctors.command_of("🗂 All my cases", on_case=True)[0] == "history"


def test_doctor_sets_a_check_in_and_only_on_their_own_cases(fake):
    a, b = two_doctors()
    farmer, cid = farmer_with_case()
    doctor_on(cid, a, b)

    async def go():
        bot = messaging.telegram
        await bot.handle_update(tap(555, 30, f"fu:{cid}", 4))
        when = fake.to(555)[-1]
        assert f"fuat:{cid}:1d" in str(when["reply_markup"])
        await bot.handle_update(tap(555, 31, f"fuat:{cid}:1d", 5))
        await bot.handle_update(tap(666, 32, f"fuat:{cid}:1h", 6))             # Dr. Meera: not her case

    run(go())
    at = db.get_case(cid)["doctor_followup_at"]
    assert abs(at - (db.now() + 86400)) < 60
    assert any("Naveen" in m.get("text", "") and "Their answer comes to you here" in m.get("text", "")
               for m in fake.to(555, "editMessageText"))
    assert any("not one of yours" in m["text"] for m in fake.to(666))


def test_the_check_in_goes_out_on_time_and_the_answer_reaches_the_doctor(fake, monkeypatch):
    a, b = two_doctors()
    farmer, cid = farmer_with_case()
    doctor_on(cid, a, b)
    run(messaging.telegram.handle_update(tap(555, 40, f"close:{cid}:recovered", 7)))
    db.execute("UPDATE cases SET doctor_followup_at=?, doctor_followup_by=? WHERE id=?", (db.now() - 1, a["id"], cid))
    ai = FakeAgent([turn(language="en", action="followup_update", followup_outcome="worse", urgency="yellow",
                         reply_text="Please take her to the vet today.", first_aid=["Keep her in shade"])])
    monkeypatch.setattr(agent, "run_turn", ai)

    async def go():
        bot = messaging.telegram
        assert await conversation.send_doctor_followups(bot, prefix="tg:") == 1
        assert await conversation.send_doctor_followups(bot, prefix="tg:") == 0     # only once
        await asyncio.gather(*list(doctors._tasks))
        await conversation.handle(InboundMessage(channel_id="tg:777", ext_id="tg:777:41", kind="text",
                                                 text="she is worse, not eating again"), bot)
        await asyncio.gather(*list(doctors._tasks))

    run(go())
    asked = [m["text"] for m in fake.to(777)]
    assert any("asked me to check: how is Ashwini now?" in t for t in asked)
    doc = " ".join(m["text"] for m in fake.to(555))
    assert "⏰ PashuVaani just asked Naveen" in doc and "worse, not eating again" in doc
    c = db.get_case(cid)
    assert c["status"] == "closed" and c["outcome"] == "worse" and c["doctor_followup_at"] is None
