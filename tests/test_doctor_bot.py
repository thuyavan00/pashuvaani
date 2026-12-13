"""Doctors on Telegram: a case is offered to every linked doctor, the first to accept takes it, the others
are told, nobody accepting in time sends a red-case farmer to 1962, and the doctor's words reach the farmer."""

import asyncio

import httpx
import pytest

from app import agent, config, db, doctors, messaging, seed, telegram


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    db.reset_for_tests(tmp_path / "t.db")
    monkeypatch.setattr(config, "MEDIA_DIR", tmp_path / "media")
    monkeypatch.setattr(config, "SARVAM_API_KEY", "")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    seed.seed()

    async def english(texts):
        return list(texts)
    monkeypatch.setattr(agent, "translate_to_english", english)
    yield


class FakeTelegram:
    def __init__(self):
        self.calls, self.n = [], 100

    def __call__(self, request: httpx.Request) -> httpx.Response:
        import json
        method = request.url.path.rsplit("/", 1)[-1]
        body = json.loads(request.content) if request.headers.get("content-type") == "application/json" else {}
        self.calls.append((method, body))
        self.n += 1
        result = {"getMe": {"id": 1, "username": "PashuVaaniBot"}}.get(method, {"message_id": self.n})
        return httpx.Response(200, json={"ok": True, "result": result})

    def to(self, chat, method="sendMessage"):
        return [b for m, b in self.calls if m == method and str(b.get("chat_id")) == str(chat)]


@pytest.fixture
def fake(monkeypatch):
    f = FakeTelegram()
    bot = telegram.TelegramChannel(token="123:abc", client=httpx.AsyncClient(transport=httpx.MockTransport(f)))
    monkeypatch.setattr(messaging, "telegram", bot)
    return f


def msg(chat, n, **m):
    return {"update_id": n, "message": {"message_id": n, "chat": {"id": chat, "type": "private", "first_name": "Doc"},
                                        "from": {"id": chat, "language_code": "en"}, **m}}


def tap(chat, n, data, message_id=0):
    return {"update_id": n, "callback_query": {"id": f"cb{n}", "data": data,
                                               "message": {"message_id": message_id, "chat": {"id": chat}}}}


def run(coro):
    return asyncio.run(coro)


def two_doctors():
    a = db.one("SELECT * FROM vet_hospitals ORDER BY id LIMIT 1")
    b_id = db.execute("INSERT INTO vet_hospitals(name, doctor_name) VALUES('Clinic B', 'Dr. Meera')")
    return a, db.one("SELECT * FROM vet_hospitals WHERE id=?", (b_id,))


def red_case():
    farmer = db.get_or_create_farmer("tg:777", "Naveen")
    db.update_farmer(farmer["id"], language="ta", phone="+919999")
    cid = db.create_case(farmer, None)
    db.update_case(cid, status="advised", urgency="red", species="cow", condition_en="Bloat",
                   symptoms_en=["swollen belly", "not eating"])
    return cid


async def link_both(bot, a, b):
    await bot.handle_update(msg(555, 1, text=f"/start d{doctors.link_code(a['id'])}"))
    await bot.handle_update(msg(666, 2, text=f"/start d{doctors.link_code(b['id'])}"))


async def offer(cid):
    doctors.case_ready(cid)
    await asyncio.gather(*list(doctors._tasks))


def test_doctor_qr_links_the_chat_and_never_makes_a_farmer(fake):
    a, b = two_doctors()
    run(link_both(messaging.telegram, a, b))
    assert doctors.doctor_for_chat("tg:555")["id"] == a["id"]
    assert doctors.doctor_for_chat("tg:666")["id"] == b["id"]
    assert db.one("SELECT 1 AS x FROM farmers WHERE channel_id IN ('tg:555','tg:666')") is None
    assert "Welcome" in fake.to(555)[0]["text"]


def test_case_goes_to_every_doctor_and_the_first_accept_wins(fake):
    a, b = two_doctors()
    cid = red_case()

    async def go():
        bot = messaging.telegram
        await link_both(bot, a, b)
        await offer(cid)
        offers = {o["vet_id"]: o for o in db.query("SELECT * FROM case_offers WHERE case_id=?", (cid,))}
        assert set(offers) == {a["id"], b["id"]}
        card = fake.to(555)[-1]
        assert "Bloat" in card["text"] and "+919999" not in card["text"]   # no phone before accepting
        assert card["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == f"acc:{cid}"

        await bot.handle_update(tap(555, 10, f"acc:{cid}", offers[a["id"]]["message_id"]))
        await bot.handle_update(tap(666, 11, f"acc:{cid}", offers[b["id"]]["message_id"]))
        return offers

    offers = run(go())
    case = db.get_case(cid)
    assert case["claimed_by"] == a["id"] and case["vet_hospital_id"] == a["id"]
    # Dr. Meera's card now says who took it, and her late tap is told so
    edits = [e for e in fake.to(666, "editMessageText") if e["message_id"] == offers[b["id"]]["message_id"]]
    assert "Taken by Dr. Sanjeevi" in edits[-1]["text"]
    late = [body for m, body in fake.calls if m == "answerCallbackQuery" and body["callback_query_id"] == "cb11"][0]
    assert late["show_alert"] and "already working" in late["text"]
    # the winner gets the full case with the phone number; the farmer is told a doctor is on it (in Tamil)
    assert any("+919999" in m["text"] for m in fake.to(555))
    assert any("மருத்துவர்" in m["text"] for m in fake.to(777))


def test_nobody_accepts_in_time_red_case_farmer_is_told_to_call_1962(fake):
    a, b = two_doctors()
    cid = red_case()

    async def go():
        await link_both(messaging.telegram, a, b)
        await offer(cid)
        db.update_case(cid, offer_expires_at=db.now() - 1)
        assert await doctors.expire_due() == 1
        assert await doctors.expire_due() == 0   # only once

    run(go())
    assert db.get_case(cid)["offer_state"] == "expired"
    assert any("1962" in m["text"] for m in fake.to(777))
    assert any("No doctor accepted" in e["text"] for e in fake.to(555, "editMessageText"))


def test_a_late_accept_after_expiry_still_works(fake):
    a, b = two_doctors()
    cid = red_case()

    async def go():
        await link_both(messaging.telegram, a, b)
        await offer(cid)
        db.update_case(cid, offer_expires_at=db.now() - 1)
        await doctors.expire_due()
        await messaging.telegram.handle_update(msg(666, 20, text="accept"))

    run(go())
    assert db.get_case(cid)["claimed_by"] == b["id"]


def test_after_accepting_the_doctors_words_reach_the_farmer_in_their_language(fake, monkeypatch):
    a, b = two_doctors()
    cid = red_case()

    async def translate(text, lang):
        assert lang == "ta"
        return agent.DoctorReply(doctor_language="en", text_for_farmer="வயிற்றை மெதுவாக தடவுங்கள்.",
                                 text_en=text)
    monkeypatch.setattr(agent, "doctor_reply_for_farmer", translate)

    async def go():
        bot = messaging.telegram
        await link_both(bot, a, b)
        await offer(cid)
        await bot.handle_update(tap(555, 10, f"acc:{cid}"))
        await bot.handle_update(msg(555, 30, text="Massage the left side of the belly gently and walk her slowly"))

    run(go())
    out = db.one("SELECT * FROM messages WHERE case_id=? AND sender='doctor'", (cid,))
    assert out["transcript"] == "வயிற்றை மெதுவாக தடவுங்கள்." and out["translation_en"].startswith("Massage")
    assert any("வயிற்றை" in m["text"] for m in fake.to(777))
    assert any(m["text"].startswith("✅ Sent to Naveen") for m in fake.to(555))


def test_doctor_asks_for_cases_and_gets_the_waiting_list(fake):
    a, b = two_doctors()
    cid = red_case()

    async def go():
        await link_both(messaging.telegram, a, b)
        await offer(cid)
        await messaging.telegram.handle_update(msg(555, 40, text="Is there any case available?"))

    run(go())
    last = fake.to(555)[-1]
    assert "waiting" in last["text"] and f"acc:{cid}" == last["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    assert db.get_case(cid)["claimed_by"] is None   # asking never sends anything to a farmer


def test_without_an_accepted_case_the_doctors_words_go_nowhere(fake):
    a, b = two_doctors()
    run(link_both(messaging.telegram, a, b))
    run(messaging.telegram.handle_update(msg(555, 50, text="Give her lukewarm water with a little salt today")))
    assert "not sent to anyone" in fake.to(555)[-1]["text"]
    assert db.one("SELECT 1 AS x FROM messages WHERE sender='doctor'") is None


def test_demo_cases_and_telegram_off_are_never_offered(fake, monkeypatch):
    a, b = two_doctors()
    run(link_both(messaging.telegram, a, b))
    demo = db.get_or_create_farmer("demo:1", "Murugan")
    cid = db.create_case(demo, None)
    run(offer(cid))
    assert db.get_case(cid)["offer_state"] is None
    monkeypatch.setattr(messaging.telegram, "token", "")
    cid2 = red_case()
    doctors.case_ready(cid2)
    assert db.get_case(cid2)["offer_state"] is None


@pytest.mark.parametrize("said,intent", [
    ("Is there any case available?", "list"), ("any cases", "list"), ("📋 Available cases", "list"),
    ("கேஸ் இருக்கா", "list"), ("accept", "accept"), ("I'll take it", "accept"), ("✅ Done with this case", "done"),
    ("🩺 My case", "mine"), ("case 12", "switch"),
    ("Give her warm water twice a day and keep her in the shade", None),
    ("Is she eating?", None), ("Check if the belly is still swollen", None),
])
def test_doctor_commands(said, intent):
    assert doctors.command_of(said)[0] == intent


@pytest.mark.parametrize("said", ["Take it to the clinic now", "Have you done the massage?",
                                  "Send photo for details", "Is she eating?"])
def test_on_a_case_sentences_with_command_words_are_advice(said):
    assert doctors.command_of(said, on_case=True)[0] is None


@pytest.mark.parametrize("said,intent", [("✅ Done with this case", "done"), ("accept 12", "accept"),
                                         ("📋 Available cases", "list"), ("case 7", "switch")])
def test_on_a_case_exact_commands_still_work(said, intent):
    assert doctors.command_of(said, on_case=True)[0] == intent


def test_second_doctor_speaking_after_the_case_was_taken_is_told_who_has_it(fake):
    a, b = two_doctors()
    cid = red_case()

    async def go():
        bot = messaging.telegram
        await link_both(bot, a, b)
        await offer(cid)
        await bot.handle_update(tap(555, 10, f"acc:{cid}"))
        await bot.handle_update(msg(666, 60, text="accept"))
        await bot.handle_update(msg(666, 61, text="Give her water and keep her standing"))

    run(go())
    said = [m["text"] for m in fake.to(666)][-2:]
    assert all("Dr. Sanjeevi is already working on case" in s for s in said)
    assert db.one("SELECT 1 AS x FROM messages WHERE sender='doctor'") is None


def test_while_the_doctor_talks_the_farmers_answer_goes_to_the_doctor_not_pashuvaani(fake, monkeypatch):
    from app import conversation
    from app.channel import InboundMessage
    a, b = two_doctors()
    cid = red_case()

    async def translate(text, lang):
        return agent.DoctorReply(doctor_language="en", text_for_farmer="அவள் சாப்பிடுகிறாளா?", text_en=text)
    monkeypatch.setattr(agent, "doctor_reply_for_farmer", translate)

    async def no_triage(*a, **k):
        raise AssertionError("PashuVaani must not answer while the doctor is talking")
    monkeypatch.setattr(conversation, "run_agent_turn", no_triage)

    async def go():
        bot = messaging.telegram
        await link_both(bot, a, b)
        await offer(cid)
        await bot.handle_update(tap(555, 10, f"acc:{cid}"))
        await bot.handle_update(msg(555, 70, text="Is she eating?"))
        await conversation.handle(InboundMessage(channel_id="tg:777", ext_id="tg:777:900", kind="text",
                                                 text="இல்லை, சாப்பிடவில்லை"), bot)
        await asyncio.gather(*list(doctors._tasks))

    run(go())
    assert any("இல்லை, சாப்பிடவில்லை" in m["text"] for m in fake.to(555))   # forwarded to the doctor
    assert any("மருத்துவருக்கு அனுப்பப்பட்டது" in m["text"] for m in fake.to(777))


# ---------------------------------------------------------------- bugs found in the first phone test

def _keyboards(fake, chat):
    return [m["reply_markup"] for m in fake.to(chat) if "keyboard" in (m.get("reply_markup") or {})]


def _has_done(kb):
    return any("Close case" in b["text"] for row in kb["keyboard"] for b in row)


def test_done_button_shows_only_while_the_doctor_has_a_case(fake):
    a, b = two_doctors()
    cid = red_case()

    async def go():
        bot = messaging.telegram
        await link_both(bot, a, b)
        assert not _has_done(_keyboards(fake, 555)[-1])            # just linked: nothing to finish
        await offer(cid)
        await bot.handle_update(tap(555, 10, f"acc:{cid}"))
        assert _has_done(_keyboards(fake, 555)[-1])                # on a case: Done appears
        await bot.handle_update(msg(555, 40, text="✅ Close case"))
        assert any(f"close:{cid}:recovered" in str(m.get("reply_markup")) for m in fake.to(555))  # asks how it ended
        await bot.handle_update(tap(555, 41, f"close:{cid}:recovered", 999))
        assert not _has_done(_keyboards(fake, 555)[-1])            # closed: the button goes away again

    run(go())


def _audio(tmp, name, case_id, farmer_id, said, ago):
    p = tmp / f"{name}.ogg"
    p.write_bytes(b"OggS")
    mid = db.add_message(case_id=case_id, farmer_id=farmer_id, direction="in", kind="audio", media_path=str(p),
                         transcript=said, translation_en=said)
    db.execute("UPDATE messages SET created_at=? WHERE id=?", (db.now() - ago, mid))
    return p


def test_case_details_are_a_short_card_and_the_voice_is_the_complaint_not_the_yes(fake, tmp_path):
    a, b = two_doctors()
    cid = red_case()
    farmer = db.one("SELECT * FROM farmers WHERE channel_id='tg:777'")
    complaint = _audio(tmp_path, "complaint", cid, farmer["id"],
                       "My cow Ashwini is bleeding from her nose, please help quickly, I am scared", 300)
    db.add_message(case_id=cid, farmer_id=farmer["id"], direction="out", kind="text",
                   transcript="You said your cow is bleeding from the nose. Is that right?")
    _audio(tmp_path, "yes", cid, farmer["id"], "Yes, that is correct.", 100)
    db.update_case(cid, facts_en="You said your cow Ashwini is bleeding from the nose. Is that right?")

    async def go():
        bot = messaging.telegram
        await link_both(bot, a, b)
        await offer(cid)
        await bot.handle_update(tap(555, 10, f"acc:{cid}"))
        card = next(m for m in fake.to(555) if "📝" in m.get("text", ""))
        assert "Their cow Ashwini is bleeding from the nose." in card["text"]
        assert "Is that right" not in card["text"] and "Farmer:" not in card["text"]   # no transcript dump
        buttons = [x["callback_data"] for x in card["reply_markup"]["inline_keyboard"][0]]
        assert buttons == [f"chat:{cid}", f"hear:{cid}"]
        assert not [c for c in fake.calls if c[0] == "sendVoice"]      # the voice only when asked
        n = len(fake.calls)
        await bot.handle_update(tap(555, 11, f"hear:{cid}"))
        await bot.handle_update(tap(555, 12, f"chat:{cid}"))
        return n

    n = run(go())
    assert db.get_case(cid)["claimed_by"] == a["id"]                 # the extra buttons never accept anything
    assert doctors.complaint_voice(db.query("SELECT * FROM messages WHERE case_id=?", (cid,))) == str(complaint)
    assert [c[0] for c in fake.calls[n:]].count("sendVoice") == 1
    assert any(m["text"].startswith("📜") and "Farmer:" in m["text"] for m in fake.to(555))


def test_photo_sent_after_advice_reaches_the_doctor_who_asked_for_it(fake, tmp_path, monkeypatch):
    """Case 22: the doctor asked for a photo; the farmer had already started a new conversation, so the photo
    went to a new case and PashuVaani described it to the farmer instead."""
    from app import conversation
    from app.channel import InboundMessage
    a, b = two_doctors()
    cid = red_case()

    async def translate(text, lang):
        return agent.DoctorReply(doctor_language="en", text_for_farmer="படம் அனுப்புங்கள்", text_en=text)
    monkeypatch.setattr(agent, "doctor_reply_for_farmer", translate)

    async def no_triage(*a, **k):
        raise AssertionError("PashuVaani must not answer the photo the doctor asked for")
    monkeypatch.setattr(conversation, "run_agent_turn", no_triage)
    farmer = db.one("SELECT * FROM farmers WHERE channel_id='tg:777'")
    other = db.create_case(farmer, None)   # the farmer said something else after the advice: a new conversation
    db.save_conversation({"channel_id": "tg:777", "case_id": other, "stage": "gathering", "followups_asked": 0,
                          "confirm_attempts": 0, "history": [{"role": "farmer", "text": "send it to the doctor"}],
                          "photo_paths": []})
    photo = tmp_path / "cow.jpg"
    photo.write_bytes(b"\xff\xd8jpeg")

    async def go():
        bot = messaging.telegram
        await link_both(bot, a, b)
        await offer(cid)
        await bot.handle_update(tap(555, 10, f"acc:{cid}"))
        await bot.handle_update(msg(555, 80, text="I need images of the cow"))
        n = len(fake.calls)
        await conversation.handle(InboundMessage(channel_id="tg:777", ext_id="tg:777:901", kind="image",
                                                 media_path=photo), bot)
        await asyncio.gather(*list(doctors._tasks))
        return n

    n = run(go())
    assert db.one("SELECT case_id FROM messages WHERE kind='image'")["case_id"] == cid
    assert "sendPhoto" in [c[0] for c in fake.calls[n:]]
    assert any("மருத்துவருக்கு அனுப்பப்பட்டது" in m["text"] for m in fake.to(777))


def test_an_emergency_reaches_the_officer_and_doctors_without_a_read_back(fake, monkeypatch):
    """A severe bleeding case: no "is this correct?"; the officer gets the phone number now and calls."""
    from app import conversation, officials
    from app.channel import InboundMessage
    from tests.test_flow import FakeAgent, turn
    a, b = two_doctors()
    off = officials.default_official()
    second = db.execute("INSERT INTO officials(name, link_code, created_at) VALUES('1962 desk','desk1',?)", (db.now(),))
    monkeypatch.setattr(agent, "run_turn", FakeAgent([turn(
        language="ta", action="confirm_facts", urgency="red", animal="cow", condition_en="Severe nose bleeding",
        transcript_en="My cow is bleeding heavily from her nose", facts_readback_en="Your cow is bleeding heavily. Is that right?",
        reply_text="உங்கள் மாட்டுக்கு மூக்கில் இரத்தம் வருகிறது. சரியா?")]))
    farmer = db.get_or_create_farmer("tg:777", "Naveen")
    db.update_farmer(farmer["id"], language="ta", phone="+919999")

    async def go():
        bot = messaging.telegram
        await link_both(bot, a, b)
        await bot.handle_update(msg(888, 3, text=f"/start o{officials.link_code(off['id'])}"))
        await bot.handle_update(msg(999, 4, text="/start odesk1"))
        await conversation.handle(InboundMessage(channel_id="tg:777", ext_id="tg:777:950", kind="text",
                                                 text="என் மாட்டுக்கு மூக்கில் இருந்து நிறைய இரத்தம் வருகிறது"), bot)
        await asyncio.gather(*list(doctors._tasks))
        cid = db.one("SELECT MAX(id) id FROM cases")["id"]
        await bot.handle_update(tap(888, 20, f"call:{cid}"))
        await bot.handle_update(tap(999, 21, f"call:{cid}"))
        return cid

    cid = run(go())
    case = db.get_case(cid)
    assert case["status"] == "escalated" and case["urgency"] == "red" and case["official_id"] == off["id"]
    told = [m["text"] for m in fake.to(777)]
    assert not any("சரியா?" in t for t in told)                          # no read-back
    assert any("1962" in t and "அவசர" in t for t in told)                # emergency, help coming, call 1962
    assert any("District Veterinary Officer" in t for t in told)        # who is calling
    alert = next(m for m in fake.to(888) if "EMERGENCY" in m.get("text", ""))
    assert "+919999" in alert["text"] and "Severe nose bleeding" in alert["text"]
    assert any("EMERGENCY" in m.get("text", "") for m in fake.to(999))
    assert any(f"acc:{cid}" in str(m.get("reply_markup")) for m in fake.to(555))   # the doctors have it too
    late = [body for m, body in fake.calls if m == "answerCallbackQuery" and body["callback_query_id"] == "cb21"][0]
    assert late["show_alert"] and "already calling" in late["text"]
    assert second


def test_a_photo_is_asked_for_even_after_a_yellow_sign_earlier_in_the_chat(monkeypatch):
    """Case 22: "bleeding" earlier in the chat stopped the photo request for the face spots."""
    from app import conversation
    from app.channel import RecordingChannel
    from tests.test_flow import FakeAgent, msg as fmsg, turn
    monkeypatch.setattr(config, "ASK_FOR_PHOTO", True)
    monkeypatch.setattr(agent, "run_turn", FakeAgent([
        turn(language="en", action="ask_followup", urgency="yellow", reply_text="How long?"),
        turn(language="en", action="confirm_facts", urgency="yellow", reply_text="Spots on her face for a week. Right?")]))
    ch = RecordingChannel()
    run(conversation.handle(fmsg("there was a little bleeding from a cut on her leg", cid="app:naveen"), ch))
    run(conversation.handle(fmsg("and now my cow has spots on her face for a week", cid="app:naveen"), ch))
    assert "photo" in ch.sent[-1]["text"].lower()


@pytest.mark.parametrize("said", ["my cow Ashwini is bleeding from her nose", "blood is coming from her mouth",
                                  "என் மாட்டுக்கு மூக்கில் இருந்து நிறைய இரத்தம் வருகிறது", "मेरी गाय की नाक से खून आ रहा है"])
def test_bleeding_from_the_nose_or_mouth_is_always_red(said):
    from app import redflags
    assert redflags.minimum_urgency(redflags.red_flags(said)) == "red"


def test_a_small_cut_or_denied_bleeding_is_not_red():
    from app import redflags
    assert redflags.minimum_urgency(redflags.red_flags("a little bleeding from a cut on her leg")) == "yellow"
    assert redflags.red_flags("there is no bleeding from the nose") == []


def test_a_doctor_who_forgets_done_does_not_cut_the_farmer_off_forever(fake):
    a, b = two_doctors()
    cid = red_case()

    async def go():
        await link_both(messaging.telegram, a, b)
        await offer(cid)
        await messaging.telegram.handle_update(tap(555, 10, f"acc:{cid}"))

    run(go())
    farmer = db.one("SELECT * FROM farmers WHERE channel_id='tg:777'")
    assert doctors.talking_case(farmer["id"]) == cid
    db.update_case(cid, claimed_at=db.now() - config.CONVERSATION_TIMEOUT_SECONDS - 60)
    assert doctors.talking_case(farmer["id"]) is None      # a day later the farmer talks to PashuVaani again
    db.update_case(cid, claimed_at=db.now(), status="closed")
    assert doctors.talking_case(farmer["id"]) is None      # a closed case never takes the farmer's messages


def test_an_official_can_reach_a_farmer_with_no_phone_through_the_chat(fake, monkeypatch):
    from app import conversation, officials
    from app.channel import InboundMessage
    cid = red_case()
    db.execute("UPDATE farmers SET phone=NULL WHERE channel_id='tg:777'")
    off = officials.default_official()

    async def translate(text, lang):
        return agent.DoctorReply(doctor_language="en", text_for_farmer="மாட்டை நிழலில் கட்டுங்கள்", text_en=text)
    monkeypatch.setattr(agent, "doctor_reply_for_farmer", translate)

    async def no_triage(*a, **k):
        raise AssertionError("PashuVaani must not answer while the official is talking")
    monkeypatch.setattr(conversation, "run_agent_turn", no_triage)

    async def go():
        bot = messaging.telegram
        await bot.handle_update(msg(888, 3, text=f"/start o{officials.link_code(off['id'])}"))
        officials.alert(cid)
        await asyncio.gather(*list(doctors._tasks))
        card = next(m for m in fake.to(888) if "EMERGENCY" in m.get("text", ""))
        assert "No phone number" in card["text"] and "I will handle it" in str(card["reply_markup"])
        await bot.handle_update(tap(888, 20, f"call:{cid}"))
        await bot.handle_update(msg(888, 21, text="Tie the cow in the shade and keep her calm, I am coming"))
        await conversation.handle(InboundMessage(channel_id="tg:777", ext_id="tg:777:990", kind="text",
                                                 text="சரி, கட்டிவிட்டேன்"), bot)
        await asyncio.gather(*list(doctors._tasks))

    run(go())
    assert any("மாட்டை நிழலில்" in m["text"] for m in fake.to(777))              # the official's words, in Tamil
    assert any("District Veterinary Officer" in m["text"] for m in fake.to(777))
    assert any("சரி, கட்டிவிட்டேன்" in m["text"] for m in fake.to(888))          # the farmer's answer comes back
