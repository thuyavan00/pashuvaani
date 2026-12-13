import asyncio
import json

import pytest

from app import agent, config, conversation, db, geo, glossary, safety, seed, webapi
from app.channel import InboundMessage, RecordingChannel


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    db.reset_for_tests(tmp_path / "t.db")
    monkeypatch.setattr(config, "MEDIA_DIR", tmp_path / "media")  # never write into the real app's media
    monkeypatch.setattr(config, "SARVAM_API_KEY", "")  # no TTS in tests -> text only
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")  # never call real AI services from tests
    monkeypatch.setattr(config, "ASK_FOR_PHOTO", False)  # tested on its own in test_chat_apps.py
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

    async def __call__(self, ctx, text, photos, audio=None):
        self.audio = audio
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
    assert "अलग रखें" in final                              # isolation instruction (reportable)
    assert "1962" in final                                  # no doctor phone yet -> animal ambulance line
    sanjeevi = db.one("SELECT id FROM vet_hospitals WHERE doctor_name='Dr. Sanjeevi'")["id"]
    assert case["vet_hospital_id"] == sanjeevi              # every case reaches Dr. Sanjeevi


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


def test_seed_is_only_the_real_people():
    assert [f["name"] for f in db.query("SELECT name FROM farmers ORDER BY id")] == ["Naveen", "Thuyavan"]
    assert [d["doctor_name"] for d in db.query("SELECT doctor_name FROM vet_hospitals")] == ["Dr. Sanjeevi"]
    assert db.one("SELECT COUNT(*) AS n FROM cases")["n"] == 0
    assert db.one("SELECT COUNT(*) AS n FROM messages")["n"] == 0
    assert db.one("SELECT COUNT(*) AS n FROM animals")["n"] == 0


def test_outbreak_alert_needs_three_nearby_cases_of_one_disease():
    farmer = db.get_or_create_farmer("app:test-outbreak")
    ids = []
    for lat, lon in [(20.08, 74.11), (20.10, 74.13), (20.06, 74.09)]:
        cid = db.create_case({**farmer, "lat": lat, "lon": lon, "district": "Nashik"})
        db.update_case(cid, reportable_disease="fmd")
        ids.append(cid)
        alert = geo.check_outbreak(cid)
    assert alert and sorted(json.loads(alert["case_ids"])) == ids
    far = db.create_case({**farmer, "lat": 24.9, "lon": 84.8})
    db.update_case(far, reportable_disease="fmd")
    assert geo.check_outbreak(far) is None   # 500 km away: not part of the cluster


def test_glossary_maps_local_terms():
    hits = {h["standard"] for h in glossary.find_terms("भैंस को खुरपका हो गया, मुँह से झाग")}
    assert "foot-and-mouth disease (FMD)" in hits and "buffalo" in hits and "foaming at the mouth" in hits
    assert glossary.find_terms("whatsapps") == []


def test_safety_filter():
    assert safety.violations("Give 5 ml of oxytetracycline")
    assert safety.violations("सुई लगा दो")
    assert not safety.violations("Do not give any injection or medicine yourself.")
    assert not safety.violations("पशु को छाँव में रखें और साफ़ पानी दें।")


def test_web_fallback_commands():
    c = webapi.fallback_parse("show red cases this week")
    assert (c.intent, c.urgency, c.period_days) == ("list_cases", "red", 7)
    c = webapi.fallback_parse("show Naveen's cases")
    assert c.intent == "show_farmer" and webapi.find_farmer(c.farmer_name)["name"] == "Naveen"
    assert webapi.fallback_parse("play the farmer's last voice note").intent == "play_last_voice_note"


def test_every_case_goes_to_dr_sanjeevi_with_or_without_location():
    assert geo.doctor_for(None, None)["doctor_name"] == "Dr. Sanjeevi"
    assert geo.doctor_for(16.23, 74.60)["doctor_name"] == "Dr. Sanjeevi"


def test_herd_tracking_by_name_and_count(monkeypatch):
    fake = FakeAgent([
        turn(action="ask_followup", reply_text="कितने दिन से?", animal="cow",
             herd=[agent.HerdMention(species="cow", name="Gauri", count=1, is_patient=True),
                   agent.HerdMention(species="goat", name="", count=5, is_patient=False)]),
        turn(action="ask_followup", reply_text="बुखार है?", animal="cow",
             herd=[agent.HerdMention(species="goat", name="", count=7, is_patient=False)]),
    ])
    monkeypatch.setattr(agent, "run_turn", fake)
    ch = RecordingChannel()
    run(conversation.handle(msg("मेरी गाय गौरी खाना नहीं खा रही, मेरे पास 5 बकरियाँ भी हैं", cid="sim:h1"), ch))
    run(conversation.handle(msg("अब 7 बकरियाँ हैं", cid="sim:h1"), ch))
    farmer = db.one("SELECT * FROM farmers WHERE channel_id='sim:h1'")
    animals = {(a["species"], a["name"] or ""): a for a in db.query("SELECT * FROM animals WHERE farmer_id=?", (farmer["id"],))}
    assert animals[("cow", "Gauri")]["count"] == 1
    assert animals[("goat", "")]["count"] == 7            # latest herd size wins
    case = db.one("SELECT * FROM cases WHERE farmer_id=?", (farmer["id"],))
    assert case["animal_id"] == animals[("cow", "Gauri")]["id"]   # the case is linked to the named animal
    # the agent is told the known herd on the next turn
    assert {"species": "cow", "name": "Gauri", "count": 1} in fake.contexts[1]["farmer"]["known_herd"]
    # every message the farmer sent is in their log
    logged = run(webapi.api_farmer(farmer["id"]))["messages"]
    assert [m["transcript"] for m in logged if m["direction"] == "in"][-1] == "अब 7 बकरियाँ हैं"


def test_doctor_sees_only_their_cases():
    sanjeevi = db.one("SELECT id FROM vet_hospitals WHERE doctor_name='Dr. Sanjeevi'")["id"]
    other = db.execute("INSERT INTO vet_hospitals(name, doctor_name) VALUES('Other clinic', 'Dr. Other')")
    naveen = db.one("SELECT * FROM farmers WHERE name='Naveen'")
    mine = db.create_case(naveen, sanjeevi)
    theirs = db.create_case(naveen, other)
    assert [c["id"] for c in webapi.list_cases(vet_id=sanjeevi)] == [mine]
    assert [c["id"] for c in webapi.list_cases(vet_id=other)] == [theirs]


def test_farmer_talks_from_web_app_and_it_is_logged(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    fake = FakeAgent([turn(action="ask_followup", reply_text="ಎಷ್ಟು ದಿನದಿಂದ?", language="kn", animal="cow",
                           herd=[agent.HerdMention(species="cow", name="Gauri", count=1, is_patient=True)])])
    monkeypatch.setattr(agent, "run_turn", fake)
    naveen = db.one("SELECT id FROM farmers WHERE name='Naveen'")["id"]
    r = TestClient(main.app).post(f"/api/farmers/{naveen}/talk", data={"text": "ಗೌರಿ ಹುಲ್ಲು ತಿನ್ನುತ್ತಿಲ್ಲ"})
    assert r.status_code == 200
    new = r.json()["new_messages"]
    assert [m["direction"] for m in new] == ["in", "out"]
    assert new[1]["transcript"] == "ಎಷ್ಟು ದಿನದಿಂದ?"
    case = db.one("SELECT * FROM cases WHERE id=?", (new[0]["case_id"],))
    gauri = db.one("SELECT id FROM animals WHERE farmer_id=? AND name='Gauri'", (naveen,))
    assert case["animal_id"] == gauri["id"] and case["vet_hospital_id"] is not None  # sent to a doctor


def test_voice_note_uses_the_phones_transcript_when_server_stt_is_off(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app import main
    fake = FakeAgent([turn(action="ask_followup", reply_text="எத்தனை நாளாக?", language="ta", animal="cow")])
    monkeypatch.setattr(agent, "run_turn", fake)
    monkeypatch.setattr(config, "SARVAM_API_KEY", "")
    thuyavan = db.one("SELECT id FROM farmers WHERE name='Thuyavan'")["id"]
    r = TestClient(main.app).post(f"/api/farmers/{thuyavan}/talk",
                                  data={"transcript": "என் மாடு சாப்பிடவில்லை"},
                                  files={"audio": ("note.webm", b"\x1aE\xdf\xa3" + b"0" * 4000, "audio/webm")})
    assert r.status_code == 200
    sent = [m for m in r.json()["new_messages"] if m["direction"] == "in"][0]
    assert sent["kind"] == "audio" and sent["transcript"] == "என் மாடு சாப்பிடவில்லை"
    assert sent["media_url"]                                   # the recording itself is kept for the doctor
    assert r.json()["new_messages"][-1]["transcript"] == "எத்தனை நாளாக?"


def test_gemini_schema_has_no_unsupported_keywords():
    from app import gemini

    def walk(x):
        if isinstance(x, dict):
            assert "additionalProperties" not in x and "title" not in x and "default" not in x and "$ref" not in x
            if "type" in x:
                assert x["type"] in {"OBJECT", "STRING", "INTEGER", "NUMBER", "BOOLEAN", "ARRAY"}
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    g = gemini.to_gemini_schema(agent.SCHEMA)
    walk(g)
    assert g["properties"]["herd"]["items"]["properties"]["species"]["enum"][0] == "cow"
    assert g["properties"]["action"]["type"] == "STRING" and "give_advice" in g["properties"]["action"]["enum"]
    walk(gemini.to_gemini_schema(agent.CMD_SCHEMA))


def test_gemini_is_the_brain_when_its_key_is_set(monkeypatch):
    from app import gemini
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    seen = {}

    async def fake_generate(system, parts, schema, **kw):
        seen["system"], seen["parts"] = system, parts
        return turn(action="ask_followup", reply_text="எத்தனை நாளாக?", language="ta").model_dump()
    monkeypatch.setattr(gemini, "generate_json", fake_generate)
    ctx = {"stage": "gathering", "allowed_actions": ["ask_followup"], "history": []}
    out = run(agent.run_turn(ctx, "என் மாடு சாப்பிடவில்லை", []))
    assert out.reply_text == "எத்தனை நாளாக?" and seen["system"] == agent.SYSTEM_PROMPT
    assert "என் மாடு சாப்பிடவில்லை" in seen["parts"][-1]["text"]


def test_gemini_hears_the_voice_note_and_detects_language(monkeypatch, tmp_path):
    from app import gemini, speech
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")

    async def fake_transcribe(path, lang_hint=None):
        return {"transcript": "என் மாடு இரண்டு நாளாக சாப்பிடவில்லை", "language_code": "ta", "clear": True}
    monkeypatch.setattr(gemini, "transcribe", fake_transcribe)

    async def dur(_):
        return 3.0

    async def same(src):
        return src
    monkeypatch.setattr(speech.audio, "duration_seconds", dur)
    monkeypatch.setattr(speech.audio, "denoise_to_wav", same)
    wav = tmp_path / "n.wav"
    wav.write_bytes(b"RIFF0000")
    tr = run(speech.transcribe(wav))
    assert tr.provider == "gemini" and tr.language == "ta" and tr.confidence >= config.MIN_STT_CONFIDENCE


def test_gemini_hears_and_thinks_in_one_request(monkeypatch, tmp_path):
    from app import speech
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")

    async def no_stt(*a, **k):
        raise AssertionError("a separate speech-to-text request should not be made")
    monkeypatch.setattr(speech, "transcribe", no_stt)
    fake = FakeAgent([turn(action="ask_followup", language="ta", animal="cow", heard_text="என் மாடு சாப்பிடவில்லை",
                           transcript_en="My cow is not eating", reply_text="எத்தனை நாளாக?")])
    monkeypatch.setattr(agent, "run_turn", fake)
    note = tmp_path / "n.webm"
    note.write_bytes(b"0" * 3000)
    ch = RecordingChannel()
    run(conversation.handle(msg(None, cid="app:naveen", kind="audio", media_path=note), ch))
    assert fake.audio == note
    m = db.one("SELECT * FROM messages WHERE kind='audio' ORDER BY id DESC")
    assert m["transcript"] == "என் மாடு சாப்பிடவில்லை" and m["language"] == "ta"
    assert ch.sent[-1]["text"] == "எத்தனை நாளாக?"


def test_free_tier_limit_says_busy_and_keeps_the_conversation_open(monkeypatch):
    async def busy(*a, **k):
        raise agent.AgentBusy("free-tier limit reached")
    monkeypatch.setattr(agent, "run_turn", busy)
    db.execute("UPDATE farmers SET language='ta' WHERE channel_id='app:thuyavan'")
    ch = RecordingChannel()
    run(conversation.handle(msg("மாடு சாப்பிடவில்லை", cid="app:thuyavan"), ch))
    assert "1962" in ch.sent[-1]["text"] and "பிஸியாக" in ch.sent[-1]["text"]
    case = db.one("SELECT c.* FROM cases c JOIN farmers f ON f.id=c.farmer_id WHERE f.channel_id='app:thuyavan'")
    assert case["status"] == "gathering" and case["needs_human"] == 1      # still open, and the doctor can see it
    assert db.get_conversation("app:thuyavan") is not None                 # the farmer can just speak again


def test_gemini_waits_and_retries_once_on_rate_limit(monkeypatch):
    import httpx
    from app import gemini
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, json={"error": {"code": 429, "details": [
                {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "3s"}]}})
        return httpx.Response(200, json={"candidates": [{"finishReason": "STOP",
                                                         "content": {"parts": [{"text": '{"ok": true}'}]}}]})
    real = httpx.AsyncClient
    monkeypatch.setattr(gemini.httpx, "AsyncClient", lambda *a, **k: real(transport=httpx.MockTransport(handler)))
    slept = []

    async def no_sleep(s):
        slept.append(s)
    monkeypatch.setattr(gemini.asyncio, "sleep", no_sleep)
    assert run(gemini.generate_json("sys", [{"text": "hi"}], {"type": "object", "properties": {"ok": {"type": "boolean"}}})) == {"ok": True}
    assert len(calls) == 2 and slept and slept[0] >= 3
    calls.clear()

    def always_429(request):
        return httpx.Response(429, json={"error": {"details": [
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "40s"}]}})
    monkeypatch.setattr(gemini.httpx, "AsyncClient", lambda *a, **k: real(transport=httpx.MockTransport(always_429)))
    with pytest.raises(gemini.GeminiBusy):
        run(gemini.generate_json("sys", [{"text": "hi"}], {"type": "object", "properties": {}}))

    # Google overloaded (503) on the main model -> retry, then the lighter fallback model answers
    monkeypatch.setattr(config, "GEMINI_MODEL", "main-model")
    monkeypatch.setattr(config, "GEMINI_FALLBACK_MODEL", "lite-model")
    hits = []

    def overloaded_main(request):
        hits.append(request.url.path.split("/")[-1])
        if "main-model" in request.url.path:
            return httpx.Response(503, json={"error": {"code": 503, "status": "UNAVAILABLE"}})
        return httpx.Response(200, json={"candidates": [{"finishReason": "STOP",
                                                         "content": {"parts": [{"text": '{"ok": true}'}]}}]})
    monkeypatch.setattr(gemini.httpx, "AsyncClient", lambda *a, **k: real(transport=httpx.MockTransport(overloaded_main)))
    assert run(gemini.generate_json("sys", [{"text": "hi"}], {"type": "object", "properties": {"ok": {"type": "boolean"}}})) == {"ok": True}
    assert hits == ["main-model:generateContent", "main-model:generateContent", "lite-model:generateContent"]


def _both_keys(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "g")
    monkeypatch.setattr(config, "SARVAM_API_KEY", "s")
    from app import speech

    async def no_tts(text, lang):
        return None
    monkeypatch.setattr(speech, "synthesize", no_tts)
    return speech


def test_with_sarvam_it_hears_and_gemini_only_thinks(monkeypatch, tmp_path):
    speech = _both_keys(monkeypatch)

    async def sarvam(path, lang_hint=None):
        return speech.Transcription("என் மாடு சாப்பிடவில்லை", "ta", 0.9, "sarvam", 3.0)
    monkeypatch.setattr(speech, "transcribe", sarvam)
    fake = FakeAgent([turn(action="ask_followup", language="ta", reply_text="எத்தனை நாளாக?")])
    monkeypatch.setattr(agent, "run_turn", fake)
    note = tmp_path / "n.webm"
    note.write_bytes(b"0" * 3000)
    run(conversation.handle(msg(None, cid="app:naveen", kind="audio", media_path=note), RecordingChannel()))
    assert fake.audio is None                          # Gemini got text only, no audio
    m = db.one("SELECT * FROM messages WHERE kind='audio' ORDER BY id DESC")
    assert m["transcript"] == "என் மாடு சாப்பிடவில்லை" and m["stt_confidence"] == 0.9


def test_if_sarvam_fails_gemini_listens_instead(monkeypatch, tmp_path):
    speech = _both_keys(monkeypatch)

    async def broken(path, lang_hint=None):
        raise speech.STTError("sarvam 402: insufficient_quota_error")
    monkeypatch.setattr(speech, "transcribe", broken)
    fake = FakeAgent([turn(action="ask_followup", language="ta", heard_text="மாடு", reply_text="எத்தனை நாளாக?")])
    monkeypatch.setattr(agent, "run_turn", fake)
    note = tmp_path / "n.webm"
    note.write_bytes(b"0" * 3000)
    run(conversation.handle(msg(None, cid="app:naveen", kind="audio", media_path=note), RecordingChannel()))
    assert fake.audio == note


def test_sessions_active_conversation_and_new_conversation(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setattr(agent, "run_turn", FakeAgent([turn(action="ask_followup", reply_text="எத்தனை நாளாக?", language="ta")]))
    client = TestClient(main.app)
    naveen = db.one("SELECT id FROM farmers WHERE name='Naveen'")["id"]
    assert client.get(f"/api/farmers/{naveen}").json()["active_case_id"] is None
    r = client.post(f"/api/farmers/{naveen}/talk", data={"text": "மாடு சாப்பிடவில்லை"})
    case_id = r.json()["new_messages"][0]["case_id"]
    f = client.get(f"/api/farmers/{naveen}").json()
    assert f["active_case_id"] == case_id and f["stage"] == "gathering"
    assert client.post(f"/api/farmers/{naveen}/new-conversation").json() == {"ok": True}
    assert client.get(f"/api/farmers/{naveen}").json()["active_case_id"] is None
    assert db.get_case(case_id)  # the unfinished case is kept for the doctor


def test_gemini_timeout_moves_to_fallback_then_busy(monkeypatch):
    import httpx
    from app import gemini
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_MODEL", "main-model")
    monkeypatch.setattr(config, "GEMINI_FALLBACK_MODEL", "lite-model")
    hits = []

    def slow_main(request):
        hits.append(request.url.path.split("/")[-1])
        if "main-model" in request.url.path:
            raise httpx.ReadTimeout("")
        return httpx.Response(200, json={"candidates": [{"finishReason": "STOP",
                                                         "content": {"parts": [{"text": '{"ok": true}'}]}}]})
    real = httpx.AsyncClient
    monkeypatch.setattr(gemini.httpx, "AsyncClient", lambda *a, **k: real(transport=httpx.MockTransport(slow_main)))
    assert run(gemini.generate_json("s", [{"text": "x"}], {"type": "object", "properties": {"ok": {"type": "boolean"}}})) == {"ok": True}
    assert hits == ["main-model:generateContent", "lite-model:generateContent"]

    def all_slow(request):
        raise httpx.ReadTimeout("")
    monkeypatch.setattr(gemini.httpx, "AsyncClient", lambda *a, **k: real(transport=httpx.MockTransport(all_slow)))
    with pytest.raises(gemini.GeminiBusy):   # -> farmer hears "busy", no vet hand-off
        run(gemini.generate_json("s", [{"text": "x"}], {"type": "object", "properties": {}}))


def test_agent_updates_herd_and_sends_note_without_opening_a_case(monkeypatch):
    fake = FakeAgent([
        turn(action="just_reply", language="ta", animal="goat", reply_text="சரி, 6 ஆடுகள் என்று பதிவு செய்தேன்.",
             herd=[agent.HerdMention(species="goat", name="", count=6, update="set", is_patient=False)]),
        turn(action="just_reply", language="ta", animal="goat", reply_text="சரி, மருத்துவரிடம் சொல்கிறேன்.",
             herd=[agent.HerdMention(species="goat", name="", count=8, update="set", is_patient=False),
                   agent.HerdMention(species="cow", name="Gauri", count=1, update="remove", is_patient=False)],
             note_for_doctor="கௌரியை விற்றுவிட்டேன்", note_for_doctor_en="I sold Gauri"),
    ])
    monkeypatch.setattr(agent, "run_turn", fake)
    naveen = db.one("SELECT * FROM farmers WHERE name='Naveen'")
    db.apply_herd_update(naveen["id"], "cow", "Gauri", "none", 1)
    ch = RecordingChannel()
    run(conversation.handle(msg("என்னிடம் 6 ஆடுகள் உள்ளன", cid="app:naveen"), ch))
    assert "just_reply" in fake.contexts[0]["allowed_actions"]
    run(conversation.handle(msg("2 ஆடு வாங்கினேன், கௌரியை விற்றுவிட்டேன், டாக்டரிடம் சொல்லுங்கள்", cid="app:naveen"), ch))
    f = run(webapi.api_farmer(naveen["id"]))
    assert [(a["species"], a["name"] or "", a["count"]) for a in f["animals"]] == [("goat", "", 8)]   # Gauri gone
    note = db.one("SELECT * FROM notes")
    assert note["text_en"] == "I sold Gauri" and note["vet_hospital_id"] is not None
    case = db.one("SELECT * FROM cases WHERE farmer_id=?", (naveen["id"],))
    assert case["status"] == "info"                                  # a chat, not a health case
    assert webapi.list_cases() == [] and len(webapi.list_cases(farmer_id=naveen["id"])) == 1
    assert webapi.api_notes()[0]["farmer_name"] == "Naveen"


def test_doctor_replies_by_text_and_the_farmer_answers(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    naveen = db.one("SELECT * FROM farmers WHERE name='Naveen'")
    db.update_farmer(naveen["id"], language="ta")
    case_id = db.create_case({**naveen, "language": "ta"})
    db.update_case(case_id, status="advised", urgency="yellow", needs_human=1, symptoms_en=["not eating"])

    async def translate(text, lang):
        return agent.DoctorReply(doctor_language="en", text_for_farmer="நாளை காலை வருகிறேன்", text_en=text)
    monkeypatch.setattr(agent, "doctor_reply_for_farmer", translate)
    r = TestClient(main.app).post(f"/api/cases/{case_id}/reply", data={"text": "I will visit tomorrow morning"})
    assert r.status_code == 200
    m = r.json()["message"]
    assert m["sender"] == "doctor" and m["direction"] == "out" and m["transcript"] == "நாளை காலை வருகிறேன்"
    assert m["translation_en"] == "I will visit tomorrow morning"
    assert db.get_case(case_id)["needs_human"] == 0
    conv = db.get_conversation("app:naveen")
    assert conv["case_id"] == case_id and conv["stage"] == "followup"    # the farmer can answer right away
    fake = FakeAgent([turn(action="just_reply", language="ta", reply_text="சரி, டாக்டரிடம் சொல்கிறேன்.",
                           note_for_doctor="சரி டாக்டர், காத்திருக்கிறேன்", note_for_doctor_en="OK doctor, I will wait")])
    monkeypatch.setattr(agent, "run_turn", fake)
    run(conversation.handle(msg("சரி டாக்டர்", cid="app:naveen"), RecordingChannel()))
    assert fake.contexts[0]["history"][0]["role"] == "doctor"
    assert db.one("SELECT text_en FROM notes WHERE case_id=?", (case_id,))["text_en"] == "OK doctor, I will wait"
    assert db.get_case(case_id)["status"] == "advised"                  # still the same health case


def test_farmer_is_told_about_new_doctor_replies(monkeypatch):
    naveen = db.one("SELECT * FROM farmers WHERE name='Naveen'")
    db.update_farmer(naveen["id"], language="ta")
    case_id = db.create_case(naveen)
    assert run(webapi.api_farmer_notifications(naveen["id"]))["unread"] == []
    db.add_message(case_id=case_id, farmer_id=naveen["id"], direction="out", sender="doctor", kind="text",
                   transcript="நாளை வருகிறேன்", language="ta")
    n = run(webapi.api_farmer_notifications(naveen["id"]))
    assert len(n["unread"]) == 1 and n["phrase"] == "மருத்துவரிடமிருந்து புதிய பதில் வந்துள்ளது."
    webapi.api_farmer_notifications_seen(naveen["id"], case_id)
    assert run(webapi.api_farmer_notifications(naveen["id"]))["unread"] == []


def test_doctor_reply_mid_conversation_lets_the_farmer_answer_the_doctor(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setattr(agent, "run_turn", FakeAgent([turn(action="confirm_facts", language="ta", reply_text="இது சரியா?")]))
    run(conversation.handle(msg("மாடு சாப்பிடவில்லை", cid="app:naveen"), RecordingChannel()))
    conv = db.get_conversation("app:naveen")
    assert conv["stage"] == "confirming"

    async def translate(text, lang):
        return agent.DoctorReply(doctor_language="en", text_for_farmer="நாளை வருகிறேன்", text_en=text)
    monkeypatch.setattr(agent, "doctor_reply_for_farmer", translate)
    TestClient(main.app).post(f"/api/cases/{conv['case_id']}/reply", data={"text": "I will come tomorrow"})
    assert db.get_conversation("app:naveen")["history"][-1] == {"role": "doctor", "text": "I will come tomorrow"}
    fake = FakeAgent([turn(action="just_reply", language="ta", reply_text="சரி", note_for_doctor_en="OK, I will wait")])
    monkeypatch.setattr(agent, "run_turn", fake)
    run(conversation.handle(msg("சரி டாக்டர்", cid="app:naveen"), RecordingChannel()))
    assert "just_reply" in fake.contexts[0]["allowed_actions"]
    assert db.one("SELECT text_en FROM notes")["text_en"] == "OK, I will wait"


def test_doctor_sees_every_message_in_english(monkeypatch):
    naveen = db.one("SELECT * FROM farmers WHERE name='Naveen'")
    case_id = db.create_case(naveen)
    db.add_message(case_id=case_id, farmer_id=naveen["id"], direction="in", kind="audio", transcript="மாடு சாப்பிடவில்லை",
                   translation_en="The cow is not eating", language="ta")
    db.add_message(case_id=case_id, farmer_id=naveen["id"], direction="out", kind="text", transcript="எத்தனை நாளாக?", language="ta")
    calls = []

    async def fake_translate(texts):
        calls.append(texts)
        return ["For how many days?"]
    monkeypatch.setattr(agent, "translate_to_english", fake_translate)
    c = run(webapi.api_case(case_id))
    assert [m["translation_en"] for m in c["messages"]] == ["The cow is not eating", "For how many days?"]
    assert calls == [["எத்தனை நாளாக?"]]                       # only the one missing English
    run(webapi.api_case(case_id))
    assert len(calls) == 1                                    # saved, not translated again


def test_doctor_voice_reply_uses_the_checked_text_and_shows_seen(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main, speech
    naveen = db.one("SELECT * FROM farmers WHERE name='Naveen'")
    case_id = db.create_case(naveen)

    async def no_stt(*a, **k):
        raise AssertionError("the doctor's checked text should be used, not speech-to-text")
    monkeypatch.setattr(speech, "transcribe", no_stt)

    async def translate(text, lang):
        return agent.DoctorReply(doctor_language="en", text_for_farmer="நாளை வருகிறேன்", text_en=text)
    monkeypatch.setattr(agent, "doctor_reply_for_farmer", translate)
    client = TestClient(main.app)
    r = client.post(f"/api/cases/{case_id}/reply", data={"text": "I will come tomorrow"},
                    files={"audio": ("reply.webm", b"0" * 3000, "audio/webm")})
    m = r.json()["message"]
    assert m["translation_en"] == "I will come tomorrow" and m["media_url"] and m["read_at"] is None
    assert client.get(f"/api/cases/{case_id}/state").json()["messages"] == [[m["id"], None]]
    webapi.api_farmer_notifications_seen(naveen["id"], case_id)
    assert client.get(f"/api/cases/{case_id}/state").json()["messages"][0][1] is not None   # seen


def test_district_view_shows_only_its_own_farms_herds_cases_and_doctors():
    sanjeevi = db.one("SELECT * FROM vet_hospitals WHERE doctor_name='Dr. Sanjeevi'")
    db.execute("UPDATE vet_hospitals SET lat=12.838, lon=79.709, district='Kanchipuram' WHERE id=?", (sanjeevi["id"],))
    naveen = db.one("SELECT * FROM farmers WHERE name='Naveen'")
    db.execute("UPDATE farmers SET lat=12.834, lon=79.703, village='Kanchipuram', district='Kanchipuram' WHERE id=?", (naveen["id"],))
    naveen = db.one("SELECT * FROM farmers WHERE id=?", (naveen["id"],))
    db.upsert_animal(naveen["id"], "goat", count=4)
    seen = db.create_case(naveen, sanjeevi["id"])
    db.update_case(seen, status="advised", urgency="red", condition_en="Bloat")
    waiting = db.execute("INSERT INTO farmers(channel_id, name, village, district, lat, lon, created_at)"
                         " VALUES('app:anbu', 'Anbu', 'Uthiramerur', 'Kanchipuram', 12.615, 79.76, 0)")
    db.create_case(db.one("SELECT * FROM farmers WHERE id=?", (waiting,)))
    db.execute("UPDATE cases SET status='advised', urgency='yellow', vet_hospital_id=NULL WHERE farmer_id=?", (waiting,))

    db.execute("INSERT INTO farmers(channel_id, name, village, district, lat, lon, created_at)"
               " VALUES('app:madurai', 'Murugan', 'Melur', 'Madurai', 10.03, 78.34, 0)")   # another district

    v = run(webapi.api_district())
    assert v["district"]["name"] == "Kanchipuram"
    farms = {f["name"]: f for f in v["farmers"]}
    assert set(farms) == {"Naveen", "Anbu"}            # only this district's farmers who shared a location
    assert [(a["species"], a["count"]) for a in farms["Naveen"]["animals"]] == [("goat", 4)]
    assert farms["Naveen"]["cases"][0]["urgency"] == "red" and farms["Naveen"]["cases"][0]["open"]
    assert farms["Naveen"]["doctor_km"][sanjeevi["id"]] < 2
    assert farms["Anbu"]["cases"][0]["vet_hospital_id"] is None          # waiting for a doctor
    (doc,) = v["doctors"]
    assert doc["farmer_ids"] == [naveen["id"]]
    assert {c["district"] for c in run(webapi.api_cases(mine=True))} == {"Kanchipuram"}


def test_demo_doctors_never_get_real_cases():
    db.execute("INSERT INTO vet_hospitals(name, doctor_name, lat, lon, demo) VALUES('Demo clinic', 'Dr. Demo', 12.83, 79.70, 1)")
    assert geo.doctor_for(12.83, 79.70)["doctor_name"] == "Dr. Sanjeevi"
    assert [d["doctor_name"] for d in webapi.api_doctors()] == ["Dr. Sanjeevi"]
