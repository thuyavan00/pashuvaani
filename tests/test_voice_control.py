"""Voice control on every page: fixed words, visible labels, the farmer's privacy, and the endpoint."""
import asyncio

import pytest

from app import agent, db, webapi

ACTIONS = [{"id": "1", "label": "Conversations"}, {"id": "2", "label": "My animals"}, {"id": "3", "label": "My cases"},
           {"id": "4", "label": "Lakshmi"}, {"id": "5", "label": "என் மாடுகள்"}, {"id": "6", "label": "Mark case closed"}]


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def no_ai(tmp_path, monkeypatch):
    """A fresh database, and no AI: anything not matched here goes to the keyword parser."""
    from app import config
    db.reset_for_tests(tmp_path / "t.db")
    monkeypatch.setattr(config, "MEDIA_DIR", tmp_path / "media")
    monkeypatch.setattr(config, "SARVAM_API_KEY", "")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")

    async def fail(*a, **k):
        raise agent.AgentError("no AI in tests")
    monkeypatch.setattr(agent, "parse_command", fail)


@pytest.mark.parametrize("said,expected", [
    ("open my animals", "2"), ("my cases please", "3"), ("Lakshmi", "4"), ("என் மாடுகள் திற", "5"),
    ("மாடுகளை காட்டு", "5"), ("show red cases this week", None), ("my cow is not eating", None),
])
def test_match_action(said, expected):
    assert webapi.match_action(said, ACTIONS) == expected


@pytest.mark.parametrize("said,intent", [
    ("back", "go_back"), ("பின்னால்", "go_back"), ("वापस", "go_back"), ("बस", "stop_listening"),
    ("போதும்", "stop_listening"), ("haan", "yes"), ("இல்லை", "no"), ("scroll down", "scroll"),
    ("call 1962 please", "call_1962"), ("read this", "read_page"), ("நான் விவசாயி", "choose_role"),
    ("speak tamil", "change_language"), ("नई समस्या", "new_problem"),
])
def test_quick_intents(said, intent):
    assert webapi.quick_intent(said)[0] == intent


def test_plain_sentences_are_not_quick_commands():
    for s in ("my cow is not eating", "no my cow is fine since morning", "she has fever"):
        assert webapi.quick_intent(s) is None


def test_press_and_confirm_flow():
    r = run(webapi.execute_command("open my animals", {"role": "farmer", "farmer_id": 1, "view": "chat", "actions": ACTIONS}))
    assert r["view"] == {"name": "press", "action_id": "2"}
    assert r["say"] == "Opening {name}." and r["say_vars"]["name"] == "My animals"
    r = run(webapi.execute_command("haan", {"role": "doctor", "view": "case", "actions": ACTIONS, "pending_confirm": True}))
    assert r["view"]["name"] == "yes"


def test_yes_on_the_farmer_chat_answers_pashuvaani():
    """'Is that right? Say yes' comes from PashuVaani: the farmer's yes goes to the chat, not to a button."""
    r = run(webapi.execute_command("ஆமா", {"role": "farmer", "farmer_id": 1, "view": "chat", "actions": ACTIONS}))
    assert r["view"]["name"] == "describe_problem"
    r = run(webapi.execute_command("my cow is not eating since morning", {"role": "farmer", "farmer_id": 1, "view": "chat", "actions": ACTIONS}))
    assert r["view"]["name"] == "describe_problem"


def test_farmer_cannot_open_another_farmers_records():
    me = db.get_or_create_farmer("app:me")["id"]
    other = db.get_or_create_farmer("app:other")["id"]
    db.execute("UPDATE farmers SET name='Ravi', phone='+91 90000 00000' WHERE id=?", (other,))
    theirs = db.execute("INSERT INTO cases (farmer_id, status, created_at, updated_at) VALUES (?, 'advised', 0, 0)", (other,))
    screen = {"role": "farmer", "farmer_id": me, "view": "animals", "actions": []}
    r = run(webapi.execute_command("open case " + str(theirs), screen))
    assert r["view"] is None and r["say"] == "I can only open your own cases."
    for said in ("show Ravi's cases", "call the farmer", "show the map"):
        r = run(webapi.execute_command(said, screen))
        assert r["view"] is None or r["view"].get("hash", "").startswith(f"#/farmer/{me}"), said


def test_without_ai_a_command_is_never_sent_to_the_farmers_chat():
    """'show my animals' must not become a message about a sick animal when the AI is down."""
    screen = {"role": "farmer", "farmer_id": 1, "view": "chat",
              "actions": [{"id": "1", "label": "என் விலங்குகள்"}]}
    for said in ("show my animals", "open my cases", "என் கேஸ்கள் காட்டு", "मेरे जानवर दिखाओ"):
        r = run(webapi.execute_command(said, screen))
        assert (r["view"] or {}).get("name") != "describe_problem", said


def test_command_schema_has_no_empty_choices():
    """Gemini refuses a schema whose list of choices holds an empty string."""
    for name, prop in agent.CMD_SCHEMA["properties"].items():
        assert "" not in prop.get("enum", []), name
