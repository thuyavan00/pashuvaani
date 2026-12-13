"""Telegram and WhatsApp channels, against fake Telegram / Meta servers (no network, no real bot)."""

import asyncio
import hashlib
import hmac
import json

import httpx
import pytest

from app import agent, config, conversation, db, messaging, qr, seed, telegram, whatsapp
from tests.test_flow import FakeAgent, turn


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    db.reset_for_tests(tmp_path / "t.db")
    monkeypatch.setattr(config, "MEDIA_DIR", tmp_path / "media")
    monkeypatch.setattr(config, "SARVAM_API_KEY", "")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    seed.seed()
    yield


class FakeTelegram:
    """Answers like api.telegram.org and records every call."""

    def __init__(self):
        self.calls = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[-1]
        if "/file/" in request.url.path:
            return httpx.Response(200, content=b"OggS fake voice")
        body = json.loads(request.content) if request.headers.get("content-type") == "application/json" else {}
        self.calls.append((method, body))
        result = {"getMe": {"id": 1, "username": "PashuVaaniBot", "first_name": "PashuVaani"},
                  "getFile": {"file_path": "voice/file_7.oga"},
                  "sendVoice": {"message_id": 77}}.get(method, True)
        return httpx.Response(200, json={"ok": True, "result": result})

    def sent(self, method="sendMessage"):
        return [b for m, b in self.calls if m == method]


def bot(fake):
    return telegram.TelegramChannel(token="123:abc", client=httpx.AsyncClient(transport=httpx.MockTransport(fake)))


def update(n, **msg):
    base = {"message_id": n, "chat": {"id": 555, "type": "private", "first_name": "Murugan"},
            "from": {"id": 555, "language_code": "ta"}}
    return {"update_id": n, "message": {**base, **msg}}


def test_start_asks_the_language_then_welcomes_in_it():
    fake = FakeTelegram()
    b = bot(fake)
    asyncio.run(b.handle_update(update(1, text="/start")))
    ask = fake.sent()[0]
    codes = [x["callback_data"] for x in ask["reply_markup"]["inline_keyboard"][0]]
    assert codes == ["lang:ta", "lang:hi"] and "வணக்கம்" in ask["text"] and "नमस्ते" in ask["text"]
    tap = {"update_id": 2, "callback_query": {"id": "c1", "data": "lang:ta",
                                              "message": {"message_id": 5, "chat": {"id": 555, "type": "private"}}}}
    asyncio.run(b.handle_update(tap))
    welcome = fake.sent()[-1]   # no voice in tests (no Sarvam key), so the welcome arrives as text
    assert "பசுவாணி" in welcome["text"]
    buttons = welcome["reply_markup"]["keyboard"][0]
    assert {"request_contact", "request_location"} <= {k for x in buttons for k in x}
    farmer = db.one("SELECT * FROM farmers WHERE channel_id='tg:555'")
    assert farmer["name"] == "Murugan" and farmer["language"] == "ta"


def test_qr_in_a_profile_links_the_telegram_chat_to_that_farmer(monkeypatch):
    fake = FakeTelegram()
    b = bot(fake)
    monkeypatch.setattr(messaging, "telegram", b)
    naveen = db.one("SELECT * FROM farmers WHERE channel_id='app:naveen'")
    code = telegram.link_code(naveen["id"])
    asyncio.run(b.handle_update(update(1, text=f"/start p{code}")))
    assert telegram.farmer_channel("tg:555") == "app:naveen"
    assert db.one("SELECT COUNT(*) n FROM farmers WHERE channel_id='tg:555'")["n"] == 0   # no second farmer
    # what Naveen says in Telegram lands in his own profile
    seen = {}

    async def fake_handle(msg, ch):
        seen["cid"] = msg.channel_id
        await ch.send_text(msg.channel_id, "reply")
    monkeypatch.setattr(conversation, "handle", fake_handle)
    asyncio.run(b.handle_update(update(2, text="my cow is coughing")))
    assert seen["cid"] == "app:naveen" and fake.sent()[-1]["chat_id"] == "555"
    # and the doctor's reply reaches his Telegram
    assert messaging.is_chat_app("app:naveen")
    assert asyncio.run(messaging.deliver(naveen, "Keep her warm.", None, header="Dr. Sanjeevi:"))
    assert fake.sent()[-1]["text"] == "Dr. Sanjeevi:\nKeep her warm."


def test_text_goes_through_the_same_triage_and_the_reply_comes_back_in_the_chat(monkeypatch):
    monkeypatch.setattr(agent, "run_turn", FakeAgent([turn(language="ta", action="ask_followup",
                                                           reply_text="எத்தனை நாட்களாக?")]))
    fake = FakeTelegram()
    asyncio.run(bot(fake).handle_update(update(2, text="என் மாடு சாப்பிடவில்லை")))
    assert any("எத்தனை" in m["text"] for m in fake.sent())
    farmer = db.one("SELECT * FROM farmers WHERE channel_id='tg:555'")
    case = db.one("SELECT * FROM cases WHERE farmer_id=?", (farmer["id"],))
    assert case is not None                                    # the doctor sees it like any other case
    # the same Telegram message delivered twice is handled once
    asyncio.run(bot(fake).handle_update(update(2, text="என் மாடு சாப்பிடவில்லை")))
    assert db.one("SELECT COUNT(*) n FROM messages WHERE direction='in' AND farmer_id=?", (farmer["id"],))["n"] == 1


def test_voice_note_is_downloaded_as_ogg_and_handled(monkeypatch):
    seen = {}

    async def fake_handle(msg, ch):
        seen.update(kind=msg.kind, path=msg.media_path)
    monkeypatch.setattr(conversation, "handle", fake_handle)
    fake = FakeTelegram()
    asyncio.run(bot(fake).handle_update(update(3, voice={"file_id": "F1", "duration": 4})))
    assert seen["kind"] == "audio" and seen["path"].suffix == ".ogg" and seen["path"].read_bytes().startswith(b"OggS")
    assert fake.sent("sendChatAction")[0]["action"] == "record_voice"   # "recording a voice message..."


def test_own_phone_number_is_saved_but_not_a_forwarded_contact():
    fake = FakeTelegram()
    asyncio.run(bot(fake).handle_update(update(4, contact={"phone_number": "+911234", "user_id": 999})))
    assert not db.one("SELECT phone FROM farmers WHERE channel_id='tg:555'")["phone"]
    asyncio.run(bot(fake).handle_update(update(5, contact={"phone_number": "+919876", "user_id": 555})))
    assert db.one("SELECT phone FROM farmers WHERE channel_id='tg:555'")["phone"] == "+919876"


def test_group_chats_are_ignored():
    upd = update(6, text="hi")
    upd["message"]["chat"]["type"] = "group"
    assert telegram.parse(upd) is None


def test_doctor_reply_reaches_a_telegram_farmer(monkeypatch):
    fake = FakeTelegram()
    monkeypatch.setattr(messaging, "telegram", bot(fake))
    farmer = db.get_or_create_farmer("tg:555", "Murugan")
    assert asyncio.run(messaging.deliver(farmer, "Give her warm water.", None, header="Dr. Meera:"))
    assert fake.sent()[0]["text"] == "Dr. Meera:\nGive her warm water."


def test_whatsapp_parse_signature_and_routing(monkeypatch):
    payload = {"entry": [{"changes": [{"value": {
        "contacts": [{"wa_id": "919876543210", "profile": {"name": "Selvi"}}],
        "messages": [{"from": "919876543210", "id": "wamid.1", "type": "audio", "audio": {"id": "M1"}},
                     {"from": "919876543210", "id": "wamid.2", "type": "location",
                      "location": {"latitude": 12.8, "longitude": 79.7}}]}}]}]}
    items = whatsapp.parse(payload)
    assert [i["kind"] for i in items] == ["audio", "location"]
    assert items[0]["channel_id"] == "wa:919876543210" and items[0]["phone"] == "+919876543210"
    monkeypatch.setattr(config, "WHATSAPP_APP_SECRET", "s3cret")
    body = json.dumps(payload).encode()
    good = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    assert whatsapp.verify_signature(body, good) and not whatsapp.verify_signature(body, "sha256=00")
    assert messaging.channel_for("app:naveen").name == "app"


def test_qr_code_is_a_valid_svg():
    svg = qr.svg("https://t.me/PashuVaaniBot")
    assert svg.startswith("<svg") and "path" in svg
    g = qr.matrix("https://t.me/PashuVaaniBot")
    assert len(g) == 25 and all(g[r][c] for r, c in ((0, 0), (0, 24), (24, 0)))   # version 2, three finder corners


def test_chat_app_links_and_qr_endpoint(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setattr(messaging, "telegram", bot(FakeTelegram()))
    c = TestClient(main.app)
    assert c.get("/api/chat-apps").json()["telegram"]["link"] == "https://t.me/PashuVaaniBot"
    r = c.get("/api/chat-apps/telegram/qr.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg")
    assert c.get("/api/chat-apps/whatsapp/qr.svg").status_code == 404


def test_replies_are_voice_only_with_the_words_one_tap_away(tmp_path):
    fake = FakeTelegram()
    b = bot(fake)
    db.get_or_create_farmer("tg:555", "Murugan")
    ogg = tmp_path / "r.ogg"
    ogg.write_bytes(b"OggS")

    async def go():
        await b.send_voice("tg:555", ogg)
        await b.send_text("tg:555", "YELLOW: see a vet within 24 hours")
    asyncio.run(go())
    assert fake.sent() == []                                  # no second message with the words
    button = fake.sent("editMessageReplyMarkup")[0]["reply_markup"]["inline_keyboard"][0][0]
    assert button["text"].startswith("📝")
    # the farmer taps it: the words arrive, as a reply to that voice note
    tap = {"update_id": 9, "callback_query": {"id": "cb1", "data": button["callback_data"],
                                              "message": {"message_id": 77, "chat": {"id": 555, "type": "private"}}}}
    asyncio.run(b.handle_update(tap))
    assert fake.sent()[0]["text"] == "YELLOW: see a vet within 24 hours"
    assert fake.sent()[0]["reply_parameters"]["message_id"] == 77
    # /text sends the last answer again
    asyncio.run(b.handle_update(update(10, text="/text")))
    assert fake.sent()[-1]["text"] == "YELLOW: see a vet within 24 hours"


def test_asks_once_for_a_photo_before_reading_the_facts_back(monkeypatch):
    from app.channel import RecordingChannel
    from tests.test_flow import msg
    monkeypatch.setattr(config, "ASK_FOR_PHOTO", True)
    readback = turn(action="confirm_facts", language="ta", reply_text="நீங்கள் சொன்னது: மாடு சாப்பிடவில்லை. சரியா?")
    monkeypatch.setattr(agent, "run_turn", FakeAgent([readback, readback]))
    ch = RecordingChannel()
    asyncio.run(conversation.handle(msg("என் மாடு சாப்பிடவில்லை", cid="app:naveen"), ch))
    assert "புகைப்பட" in ch.sent[-1]["text"]                      # asked for a photo, in Tamil
    assert db.get_conversation("app:naveen")["stage"] == "gathering"
    asyncio.run(conversation.handle(msg("போட்டோ இல்லை", cid="app:naveen"), ch))   # "no photo"
    assert "சரியா" in ch.sent[-1]["text"]                         # now the read-back
    assert db.get_conversation("app:naveen")["stage"] == "confirming"


def test_no_photo_request_in_an_emergency(monkeypatch):
    from app.channel import RecordingChannel
    from tests.test_flow import msg
    monkeypatch.setattr(config, "ASK_FOR_PHOTO", True)
    monkeypatch.setattr(agent, "run_turn", FakeAgent([turn(language="en", action="confirm_facts", urgency="red", reply_text="Bloated, cannot stand. Right?")]))
    ch = RecordingChannel()
    asyncio.run(conversation.handle(msg("my cow is bloated and cannot stand", cid="app:naveen"), ch))
    # no photo request and no read-back: an emergency goes to the officer and the doctors at once
    assert "emergency" in ch.sent[-1]["text"] and "1962" in ch.sent[-1]["text"]
    assert not any("photo" in m["text"].lower() for m in ch.sent)
