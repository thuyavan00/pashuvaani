"""What goes wrong when people do not follow the script: each test is a problem found by using the app off-script."""

import asyncio

import pytest

from app import agent, audio, config, conversation, db, languages, listening, redflags, safety, speech
from app.channel import RecordingChannel
from tests.test_flow import FakeAgent, fresh_db, msg, run, turn  # noqa: F401  (fresh_db is an autouse fixture)


def talk(monkeypatch, turns, said, cid="sim:off"):
    """Play the farmer's lines against scripted AI answers; returns (what was sent, the case, the fake AI)."""
    fake = turns if callable(turns) else FakeAgent(turns)
    monkeypatch.setattr(agent, "run_turn", fake)
    ch = RecordingChannel()
    for t in said:
        run(conversation.handle(msg(t, cid=cid), ch))
    case = db.get_case(db.one("SELECT MAX(id) id FROM cases")["id"])
    return [m["text"] for m in ch.sent if "text" in m], case, fake


# 1. a spoken "yes" lasts about a second
def _tone(path, seconds, volume):
    run(audio._run("ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f=300:d={seconds}",
                   "-af", f"volume={volume}", str(path)))


def test_a_one_second_yes_reaches_speech_to_text_but_silence_does_not(monkeypatch, tmp_path):
    async def heard(wav, duration, client):
        return speech.Transcription("हाँ", "hi", 0.9, "sarvam", duration)
    monkeypatch.setattr(config, "SARVAM_API_KEY", "k")
    monkeypatch.setattr(speech, "_sarvam_stt", heard)
    yes, silent = tmp_path / "yes.wav", tmp_path / "silent.wav"
    _tone(yes, 0.8, 1)
    _tone(silent, 3, 0)
    assert run(speech.transcribe(yes)).text == "हाँ"
    assert run(speech.transcribe(silent)).text == ""      # speech-to-text can "hear" a yes in silence


# 2. the drug filter
@pytest.mark.parametrize("text", [
    "Do not worry, give her penicillin 10 ml.", "Don't wait, inject oxytetracycline now.", "Never mind the fever, give 2 tablets.",
    "Do not give grain and give penicillin.", "Only the vet knows, give 10 ml.",
    "चिंता मत करो, पेनिसिलिन दो।", "चारा मत दो और पेनिसिलिन दो।", "त्याला पेनिसिलिन द्या.", "பயப்பட வேண்டாம், மாத்திரை கொடுங்கள்.",
    "ಪೆನಿಸಿಲಿನ್ ಕೊಡಿ.", "ఆమెకు పెన్సిలిన్ ఇవ్వండి.", "তাকে পেনিসিলিন দিন।", "ତାକୁ ପେନିସିଲିନ୍ ଦିଅ।", "Your cow has foot and mouth disease.",
])
def test_unsafe_advice_is_blocked(text):
    assert safety.violations(text)


@pytest.mark.parametrize("text", [
    "Do not give penicillin, tablets or any injection yourself.", "Only a vet can decide about injections.", "It may be foot and mouth disease.",
    "अपने आप कोई गोली या इंजेक्शन मत दें।", "स्वतः इंजेक्शन देऊ नका.", "நீங்களாக ஊசி போட வேண்டாம்.", "ಯಾವುದೇ ಇಂಜೆಕ್ಷನ್ ಕೊಡಬೇಡಿ.",
    "ఇంజెక్షన్ ఇవ్వకండి.", "নিজে ইনজেকশন দেবেন না।", "ନିଜେ ଇଞ୍ଜେକ୍ସନ ଦିଅନ୍ତୁ ନାହିଁ।", "Give 5 liters of clean water.",
])
def test_safe_advice_is_not_blocked(text):
    assert safety.violations(text) == []


def test_our_own_fixed_phrases_pass_the_filter():
    for name, by_lang in languages.PHRASES.items():
        for lang, text in by_lang.items():
            assert safety.violations(text) == [], (name, lang)


# 3. emergency words in all nine languages
@pytest.mark.parametrize("text, sign", [
    ("my cow can't get up since morning", "cannot stand"), ("the cow collapsed", "cannot stand"), ("the calf is stuck", "difficult birth"),
    ("a snake bit my goat", "snake bite"), ("meri gaay khadi nahi ho pa rahi", "cannot stand"), ("बछड़ा फंस गया है", "difficult birth"),
    ("हमार गाय उठत नइखे", "cannot stand"), ("माझी गाय उठत नाही", "cannot stand"), ("गाईचे पोट फुगले आहे", "bloat"),
    ("ನನ್ನ ಹಸು ಎದ್ದೇಳುತ್ತಿಲ್ಲ", "cannot stand"), ("ಹಸುವಿನ ಹೊಟ್ಟೆ ಉಬ್ಬಿದೆ", "bloat"), ("மாடு எழுந்து நிற்கவில்லை", "cannot stand"),
    ("నా ఆవు లేవలేకపోతోంది", "cannot stand"), ("ఆవు కడుపు ఉబ్బింది", "bloat"), ("আমার গরু উঠতে পারছে না", "cannot stand"),
    ("গরুর পেট ফুলে গেছে", "bloat"), ("ମୋ ଗାଈ ଉଠିପାରୁନାହିଁ", "cannot stand"), ("ଗାଈର ପେଟ ଫୁଲିଯାଇଛି", "bloat"),
])
def test_emergency_signs_in_every_language(text, sign):
    assert sign in redflags.red_flags(text)


@pytest.mark.parametrize("text", [
    "there is no bleeding, she is eating well", "she is not bloated", "she is standing but not eating", "गाय खड़ी है, खाना नहीं खा रही",
    "வயிற்றுப்போக்கு நிற்கவில்லை", "ಭೇದಿ ನಿಲ್ಲುತ್ತಿಲ್ಲ", "इस दौरान चारा कम खाया", "ஒரு விஷயம் சொல்லணும்", "a little blood in the milk",
])
def test_ordinary_sentences_are_not_emergencies(text):
    assert redflags.red_flags(text) == []


# 4. the AI's limit is used up, or it is slow
async def busy(*a, **k):
    raise agent.AgentBusy("limit reached")


def test_an_emergency_does_not_wait_for_a_busy_ai(monkeypatch):
    sent, case, _ = talk(monkeypatch, busy, ["my cow can't get up since morning"])
    assert case["urgency"] == "red" and case["needs_human"] == 1 and case["status"] == "escalated"
    assert "1962" in sent[-1] and "RED" in sent[-1]


def test_an_emergency_does_not_wait_for_a_slow_ai(monkeypatch):
    async def slow(*a, **k):
        await asyncio.sleep(5)
    monkeypatch.setattr(conversation, "EMERGENCY_WAIT_SECONDS", 0.05)
    _, case, _ = talk(monkeypatch, slow, ["ನನ್ನ ಹಸು ಎದ್ದೇಳುತ್ತಿಲ್ಲ"])
    assert case["urgency"] == "red" and case["needs_human"] == 1


def test_busy_flag_for_the_doctor_clears_when_the_ai_is_back(monkeypatch):
    _, case, _ = talk(monkeypatch, busy, ["मेरी गाय कम खा रही है"])
    assert case["needs_human"] == 1 and case["status"] == "gathering"
    _, case, _ = talk(monkeypatch, [turn(action="ask_followup", reply_text="कितने दिन से?")], ["मेरी गाय कम खा रही है"])
    assert case["needs_human"] == 0


# 5. the AI may not rate an emergency too low
def test_the_ai_cannot_call_an_emergency_green(monkeypatch):
    # bleeding sets a floor of yellow: the AI's "green" is rejected. (A red sign never gets this far: it goes
    # straight to the officer and the doctors, see test_an_emergency_goes_to_the_officer_without_a_read_back.)
    advise = dict(action="give_advice", language="en", farmer_confirmed="yes", transcript_en="Yes", reply_text="Watch her at home.")
    _, case, fake = talk(monkeypatch, [turn(action="confirm_facts", language="en", reply_text="She is bleeding. Right?"),
                                       turn(urgency="green", **advise), turn(urgency="yellow", **advise)],
                         ["my cow is bleeding from a cut on her leg", "yes"])
    assert "at least yellow" in fake.contexts[-1]["correction"] and case["urgency"] == "yellow" and case["status"] == "advised"


def test_a_corrected_mishearing_is_not_held_against_the_farmer(monkeypatch):
    _, case, _ = talk(monkeypatch, [
        turn(action="confirm_facts", language="en", urgency="red", reply_text="She cannot stand. Right?", facts_readback_en="Cow cannot stand"),
        turn(action="confirm_facts", language="en", farmer_confirmed="corrected", reply_text="She coughs but stands. Right?",
             facts_readback_en="Cow has a cough and stands normally"),
        turn(action="give_advice", language="en", farmer_confirmed="yes", transcript_en="Yes", urgency="green", reply_text="Rest her."),
    ], ["my cow cannot stand up", "No, she stands fine, it is a cough", "yes"])
    assert case["status"] == "advised" and case["urgency"] == "green"


# 6. only a yes is a yes
@pytest.mark.parametrize("text", ["हाँ, सही है", "Yes, that is right", "ஆமா சரி", "ಹೌದು", "అవును", "হ্যাঁ ঠিক", "ହଁ", "हो, बरोबर", "हँ, ठीक बा", "haan sahi hai"])
def test_yes_in_every_language(text):
    assert listening.said_yes(text)


@pytest.mark.parametrize("text", ["मेरे पास फोटो नहीं है", "I do not have a photo", "No, it is a goat", "सही नहीं है", "that is not right",
                                  "ஆட்டுக்கு உடம்பு சரியில்லை", "இல்லை", ""])
def test_not_a_yes(text):
    assert not listening.said_yes(text)


def test_no_advice_until_the_farmer_really_says_yes(monkeypatch):
    advice = turn(action="give_advice", farmer_confirmed="yes", transcript_en="I have no photo", urgency="yellow", reply_text="सलाह")
    yes = turn(action="give_advice", farmer_confirmed="yes", transcript_en="Yes", urgency="yellow", reply_text="सलाह")
    sent, case, _ = talk(monkeypatch, [turn(action="confirm_facts", reply_text="दो दिन से नहीं खा रही। सही है?"), advice, advice],
                         ["गाय दो दिन से नहीं खा रही", "मेरे पास फोटो नहीं है"])
    assert case["status"] == "confirming" and sent[-1] == "दो दिन से नहीं खा रही। सही है?"     # asked again, no advice
    _, case, _ = talk(monkeypatch, [yes], ["हाँ"])
    assert case["status"] == "advised"


# 7. the doctor sees an emergency before the farmer confirms it
def test_an_emergency_goes_to_the_officer_without_a_read_back(monkeypatch):
    # "my cow cannot get up": no "is this right?" first. Red, handed to the officer and doctors, 1962 now.
    sent, case, _ = talk(monkeypatch, [turn(action="confirm_facts", language="kn", reply_text="ಇದು ಸರಿಯೇ?")], ["ನನ್ನ ಹಸು ಎದ್ದೇಳುತ್ತಿಲ್ಲ"])
    assert case["status"] == "escalated" and case["urgency"] == "red" and case["needs_human"]
    assert "1962" in sent[-1] and "ಇದು ಸರಿಯೇ?" not in sent[-1]


# 8. the reply follows the language being spoken
def test_reply_language_follows_the_speaker():
    assert listening.spoken_languages("My buffalo has not eaten", "en") == ("en",)
    assert listening.spoken_languages("என் மாடு இன்று சாப்பிடவில்லை") == ("ta",)
    assert listening.spoken_languages("मेरी गाय बीमार है") == ("hi", "bho", "mr")
    assert listening.spoken_languages("ok yes") == () and listening.spoken_languages("meri gaay khana nahi khati", "hi") == ()


def test_switching_to_english_gets_an_english_reply(monkeypatch):
    db.get_or_create_farmer("sim:off")
    db.execute("UPDATE farmers SET language='kn' WHERE channel_id='sim:off'")
    sent, _, fake = talk(monkeypatch, [turn(language="kn", reply_text="ಎಷ್ಟು ದಿನ?"), turn(language="en", reply_text="How many days?")],
                         ["My buffalo has not eaten and she is limping"])
    assert fake.contexts[0]["reply_language"] == ["en"] and sent == ["How many days?"]


def test_a_good_answer_in_the_wrong_language_is_not_thrown_away(monkeypatch):
    sent, case, _ = talk(monkeypatch, [turn(language="kn", reply_text="ಎಷ್ಟು ದಿನ?")] * 2, ["My buffalo has not eaten and she is limping"])
    assert sent == ["ಎಷ್ಟು ದಿನ?"] and case["status"] == "gathering"


# 9. a goat is not a cow
def test_tamil_phrases_do_not_call_every_animal_a_cow():
    assert [n for n, p in languages.PHRASES.items() if "மாட்டி" in p.get("ta", "") or "மாட்டு" in p.get("ta", "")] == []
