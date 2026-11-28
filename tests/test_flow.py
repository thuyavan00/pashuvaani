import asyncio
import json

import pytest

from app import agent, config, conversation, db, geo, glossary, safety, seed, webapi
from app.channel import InboundMessage, RecordingChannel, normalize_update


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    db.reset_for_tests(tmp_path / "t.db")
    monkeypatch.setattr(config, "SARVAM_API_KEY", "")  # no TTS in tests -> text only
    seed.seed()
    yield


def turn(**kw) -> agent.TriageTurn:
    base = dict(language="hi", understood=True, transcript_en="", animal="buffalo", animals_affected=1,
                symptoms_en=[], duration_days=0, photo_quality="none", photo_findings_en="",
                farmer_confirmed="not_applicable", action="ask_followup", reply_text="", facts_readback_en="",
                condition_local="", condition_en="", urgency="none", first_aid=[], reportable_disease="none",
                followup_outcome="not_applicable", summary_text="")
    base.update(kw)
    return agent.TriageTurn(**base)


class FakeAgent:
    def __init__(self, turns):
        self.turns = list(turns)
        self.contexts = []

    async def __call__(self, ctx, text, photos):
        self.contexts.append(json.loads(json.dumps(ctx, default=str)))
        return self.turns.pop(0)


def msg(text, cid="sim:t1", kind="text", **kw):
    import uuid
    return InboundMessage(channel_id=cid, ext_id=uuid.uuid4().hex, kind=kind, text=text, sender_name="Test", **kw)


def run(coro):
    return asyncio.run(coro)


def test_full_flow_followup_confirm_advise(monkeypatch):
    fake = FakeAgent([
        turn(action="ask_followup", reply_text="कितने दिन से? बुखार है?"),
        turn(action="confirm_facts", reply_text="आपने कहा भैंस दो दिन से नहीं खा रही और मुँह में छाले हैं। सही है?",
             facts_readback_en="Buffalo not eating 2 days, mouth blisters", symptoms_en=["not eating", "mouth blisters"]),
        turn(action="give_advice", farmer_confirmed="yes", urgency="yellow", reportable_disease="fmd",
             reply_text="यह खुरपका-मुँहपका हो सकता है।", condition_en="Possible FMD", condition_local="खुरपका हो सकता है",
             first_aid=["भैंस को अलग रखें", "नरम चारा दें"], summary_text="खुरपका हो सकता है"),
    ])
    monkeypatch.setattr(agent, "run_turn", fake)
    ch = RecordingChannel()
    run(conversation.handle(msg(None, kind="location", lat=20.07, lon=74.10), ch))
    run(conversation.handle(msg("भैंस खाना नहीं खा रही, मुँह से झाग"), ch))
    assert db.get_conversation("sim:t1")["followups_asked"] == 1
    run(conversation.handle(msg("दो दिन से, बुखार है"), ch))
    conv = db.get_conversation("sim:t1")
    assert conv["stage"] == "confirming" and conv["confirm_attempts"] == 1
    run(conversation.handle(msg("हाँ सही है"), ch))
    assert db.get_conversation("sim:t1") is None
    farmer = db.one("SELECT * FROM farmers WHERE channel_id='sim:t1'")
    case = db.decode_case(db.one("SELECT * FROM cases WHERE farmer_id=? ORDER BY id DESC", (farmer["id"],)))
    assert case["urgency"] == "yellow" and case["reportable_disease"] == "fmd" and case["status"] == "advised"
    assert case["followup_due"] > db.now()
    final = ch.sent[-1]["text"]
    assert "पशु डॉक्टर से ज़रूर पुष्टि" in final           # fixed "confirm with a vet" line
    assert "Niphad" in final                                # nearest vet hospital from shared location
    assert "अलग रखें" in final                              # isolation instruction (reportable)
    # 4th FMD case near Niphad -> joins the outbreak alert
    alert = db.one("SELECT * FROM outbreak_alerts WHERE disease='fmd'")
    assert case["id"] in json.loads(alert["case_ids"])


def test_two_failed_readbacks_escalate_to_human(monkeypatch):
    fake = FakeAgent([
        turn(action="confirm_facts", reply_text="readback 1"),
        turn(action="confirm_facts", farmer_confirmed="corrected", reply_text="readback 2"),
        turn(action="escalate_to_human", farmer_confirmed="corrected"),
    ])
    monkeypatch.setattr(agent, "run_turn", fake)
    ch = RecordingChannel()
    for t in ["गाय बीमार है", "नहीं, बकरी है", "नहीं नहीं"]:
        run(conversation.handle(msg(t, cid="sim:t2"), ch))
    assert fake.contexts[2]["allowed_actions"] == ["give_advice", "escalate_to_human"]
    case = db.one("SELECT * FROM cases c JOIN farmers f ON f.id=c.farmer_id WHERE f.channel_id='sim:t2'")
    assert case["status"] == "escalated" and case["urgency"] == "yellow" and case["needs_human"] == 1
    assert "1962" in ch.sent[-1]["text"]


def test_advice_before_confirmation_is_rejected(monkeypatch):
    bad = turn(action="give_advice", farmer_confirmed="not_applicable", urgency="green", reply_text="ok")
    fake = FakeAgent([bad, bad])
    monkeypatch.setattr(agent, "run_turn", fake)
    ch = RecordingChannel()
    run(conversation.handle(msg("गाय को खांसी", cid="sim:t3"), ch))
    assert "rejected" in fake.contexts[1]["correction"]
    case = db.one("SELECT c.* FROM cases c JOIN farmers f ON f.id=c.farmer_id WHERE f.channel_id='sim:t3'")
    assert case["status"] == "escalated"   # never sends unconfirmed advice


def test_drug_dose_in_reply_is_blocked(monkeypatch):
    unsafe = turn(action="give_advice", farmer_confirmed="yes", urgency="yellow",
                  reply_text="Give oxytetracycline 10 ml injection.", first_aid=["inject 10 ml"])
    fake = FakeAgent([turn(action="confirm_facts", reply_text="right?"), unsafe, unsafe])
    monkeypatch.setattr(agent, "run_turn", fake)
    ch = RecordingChannel()
    run(conversation.handle(msg("cow fever", cid="sim:t4"), ch))
    run(conversation.handle(msg("yes", cid="sim:t4"), ch))
    assert all("oxytetracycline" not in m.get("text", "") for m in ch.sent)
    assert "safety" in fake.contexts[-1]["correction"]


def test_not_understood_asks_to_repeat(monkeypatch):
    monkeypatch.setattr(agent, "run_turn", FakeAgent([turn(understood=False, language="kn")]))
    ch = RecordingChannel()
    run(conversation.handle(msg("ಅ...", cid="sim:t5"), ch))
    assert "ಸ್ಪಷ್ಟವಾಗಿ ಕೇಳಿಸಲಿಲ್ಲ" in ch.sent[-1]["text"]


def test_followup_checkin(monkeypatch):
    fake = FakeAgent([
        turn(action="confirm_facts", reply_text="right?"),
        turn(action="give_advice", farmer_confirmed="yes", urgency="green", reply_text="घर पर देखभाल",
             first_aid=["छाँव में रखें"], summary_text="हल्की बीमारी"),
        turn(action="followup_update", followup_outcome="worse", urgency="red", reply_text="हालत बिगड़ी है"),
    ])
    monkeypatch.setattr(agent, "run_turn", fake)
    ch = RecordingChannel()
    run(conversation.handle(msg("गाय सुस्त है", cid="sim:t6"), ch))
    run(conversation.handle(msg("हाँ", cid="sim:t6"), ch))
    db.execute("UPDATE cases SET followup_due=0 WHERE status='advised' AND farmer_id IN"
               " (SELECT id FROM farmers WHERE channel_id='sim:t6')")
    assert run(conversation.send_due_followups(ch, prefix="sim:")) == 1
    assert "अब आपका पशु कैसा है" in ch.sent[-1]["text"]
    run(conversation.handle(msg("और खराब हो गई", cid="sim:t6"), ch))
    case = db.one("SELECT c.* FROM cases c JOIN farmers f ON f.id=c.farmer_id WHERE f.channel_id='sim:t6'")
    assert case["outcome"] == "worse" and case["urgency"] == "red" and case["needs_human"] == 1
    assert "1962" in ch.sent[-1]["text"]


def test_seed_has_fmd_cluster_alert():
    assert db.one("SELECT COUNT(*) AS n FROM cases")["n"] == 15
    assert len({c["district"] for c in db.query("SELECT district FROM cases")}) == 3
    alert = db.one("SELECT * FROM outbreak_alerts WHERE disease='fmd'")
    assert alert and len(json.loads(alert["case_ids"])) == 4
    assert db.one("SELECT 1 AS x FROM outbreak_alerts WHERE disease!='fmd'") is None


def test_glossary_maps_local_terms():
    hits = {h["standard"] for h in glossary.find_terms("भैंस को खुरपका हो गया, मुँह से झाग")}
    assert "foot-and-mouth disease (FMD)" in hits and "buffalo" in hits and "foaming at the mouth" in hits
    assert glossary.find_terms("whatsapps") == []


def test_safety_filter():
    assert safety.violations("Give 5 ml of oxytetracycline")
    assert safety.violations("सुई लगा दो")
    assert not safety.violations("Do not give any injection or medicine yourself.")
    assert not safety.violations("पशु को छाँव में रखें और साफ़ पानी दें।")


def test_telegram_normalize():
    up = {"update_id": 1, "message": {"message_id": 7, "chat": {"id": 42, "type": "private", "first_name": "Savita"},
                                      "from": {"id": 42}, "voice": {"file_id": "abc", "duration": 5}}}
    m = normalize_update(up)
    assert m.kind == "audio" and m.channel_id == "tg:42" and m.media_file_id == "abc" and m.sender_name == "Savita"
    up["message"] = {"message_id": 8, "chat": {"id": 42, "type": "private"}, "from": {"id": 42},
                     "contact": {"phone_number": "+919", "user_id": 99}}
    assert normalize_update(up).kind == "unsupported"  # someone else's contact card


def test_web_fallback_commands():
    c = webapi.fallback_parse("show red cases this week")
    assert (c.intent, c.urgency, c.period_days) == ("list_cases", "red", 7)
    c = webapi.fallback_parse("show Lakshmi's cases")
    assert c.intent == "show_farmer" and webapi.find_farmer(c.farmer_name)["name"] == "Lakshmi Patil"
    assert webapi.fallback_parse("play the farmer's last voice note").intent == "play_last_voice_note"


def test_nearest_vet():
    v = geo.nearest_hospital(16.23, 74.60)
    assert "Hukkeri" in v["name"] and v["distance_km"] < 1
