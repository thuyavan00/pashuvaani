"""Citations from the official guideline PDFs: the AI gets matching passages, names the ones it used, and the
doctor sees which PDF and page each piece of advice came from. A ref the AI was not given is never cited."""

from app import agent, conversation, db, doctors, guidelines
from app.channel import RecordingChannel
from tests.test_flow import FakeAgent, fresh_db, msg, run, turn  # noqa: F401  (fresh_db is an autouse fixture)


def test_search_finds_the_right_manual_pages():
    lsd = guidelines.search("cow skin lumps nodules fever", 3)
    assert any("Lumpy" in c["file"] for c in lsd)
    bloat = guidelines.search("swollen left side belly bloat", 3)
    assert any(c["file"].startswith(("FAO_Small_Scale_Dairy_Manual_Vol5", "NDDB")) for c in bloat)
    assert guidelines.search("") == [] and guidelines.search("the and of") == []


def test_only_refs_that_were_given_become_citations():
    given = guidelines.excerpts("buffalo mouth blisters drooling lameness", 2)
    assert [g["ref"] for g in given] == ["G1", "G2"]
    cites = guidelines.cite(["g1", "G1", "G7", "made up"], given, "mouth blisters drooling")
    assert len(cites) == 1                                        # G1 once; G7 and "made up" were never given
    c = cites[0]
    assert c["file"] == given[0]["file"] and c["page"] == given[0]["page"] and c["used"] is True
    assert c["url"].endswith(f"#page={c['page']}") and c["url"].startswith("https://")
    assert 0 < len(c["quote"].split()) <= 33


def _advice_flow(monkeypatch, refs):
    fake = FakeAgent([
        turn(language="en", action="confirm_facts", reply_text="Your buffalo has mouth blisters and is drooling. Right?",
             facts_readback_en="Buffalo drooling, blisters in mouth, limping", symptoms_en=["drooling", "mouth blisters"],
             condition_en="Possible FMD"),
        turn(language="en", action="give_advice", farmer_confirmed="yes", urgency="yellow", condition_en="Possible foot-and-mouth disease",
             reply_text="This may be foot and mouth disease.", first_aid=["Keep her apart"], summary_text="FMD?",
             symptoms_en=["drooling", "mouth blisters"], guideline_refs=refs),
    ])
    monkeypatch.setattr(agent, "run_turn", fake)
    ch = RecordingChannel()
    run(conversation.handle(msg("my buffalo has blisters in the mouth and is drooling"), ch))
    run(conversation.handle(msg("yes"), ch))
    case = db.decode_case(db.one("SELECT * FROM cases ORDER BY id DESC LIMIT 1"))
    return fake, case


def test_the_advice_turn_gets_guideline_passages_and_the_case_keeps_the_ones_used(monkeypatch):
    fake, case = _advice_flow(monkeypatch, ["G1", "G9"])
    advice_ctx = fake.contexts[-1]
    assert advice_ctx["guidelines"] and advice_ctx["guidelines"][0]["ref"] == "G1"
    assert "guidelines" not in fake.contexts[0] or fake.contexts[0]["guidelines"] == []  # first turn: none needed
    assert case["status"] == "advised" and len(case["citations"]) == 1
    cite = case["citations"][0]
    assert cite["file"] == advice_ctx["guidelines"][0]["file"]
    card = doctors.case_card(doctors._case(case["id"]))
    assert "📚 Advice based on:" in card and f"page {cite['page']}" in card and cite["url"] in card


def test_no_guideline_used_is_said_plainly_to_the_doctor(monkeypatch):
    _, case = _advice_flow(monkeypatch, [])
    assert case["citations"] == []
    assert "general knowledge" in doctors.case_card(doctors._case(case["id"]))


def test_the_guidelines_reach_the_ai_inside_its_one_request():
    ctx = {"stage": "confirming", "allowed_actions": ["give_advice"], "history": [], "case": {},
           "guidelines": guidelines.excerpts("cow bloat swollen belly", 2)}
    text = agent.build_user_content(ctx, "yes", [])[-1]["text"]
    assert "<guidelines>" in text and "[G1]" in text and "PDF page" in text


def test_an_emergency_without_ai_advice_gets_related_pages_marked_as_such():
    case = {"species": "cow", "symptoms_en": ["swollen belly", "bloat", "breathing hard"]}
    cites = guidelines.related(case)
    assert cites and all(c["used"] is False for c in cites)
    card = doctors.sources_text({"citations": cites, "status": "escalated"})
    assert "Related guideline pages (no AI advice was given)" in card
