"""What a doctor does on Telegram shows in the app, and the app can do the same: close with a reason (the
farmer is told, the doctor's Telegram hears of it) and set a check-in."""

import asyncio

import pytest
from fastapi import HTTPException

from app import db, doctors, messaging, webapi
from tests.test_doctor_bot import fake, fresh_db, msg, run, tap  # noqa: F401
from tests.test_lifecycle import doctor_on, farmer_with_case, two_doctors


def test_case_page_shows_telegram_handling(fake):
    a, b = two_doctors()
    farmer, old = farmer_with_case()
    doctor_on(old, a, b)
    run(messaging.telegram.handle_update(tap(555, 30, f"close:{old}:referred", 3)))
    new = db.execute("INSERT INTO cases(farmer_id, animal_id, status, urgency, condition_en, created_at, updated_at)"
                     " SELECT farmer_id, animal_id, 'advised', 'yellow', 'Lumps again', ?, ? FROM cases WHERE id=?",
                     (db.now(), db.now(), old))
    c = run(webapi.api_case(old))
    assert c["claimed_at"] and c["closed_reason_label"] == "Referred to a clinic"
    n = run(webapi.api_case(new))
    assert n["previous_case"]["id"] == old and n["previous_case"]["closed_reason_label"] == "Referred to a clinic"


def test_app_closes_with_a_reason_and_tells_both_sides(fake):
    a, b = two_doctors()
    farmer, cid = farmer_with_case()
    doctor_on(cid, a, b)

    async def go():
        await webapi.api_update_case(cid, webapi.CaseUpdate(status="closed", closed_reason="recovered"))
        await asyncio.gather(*list(doctors._tasks))

    run(go())
    c = db.get_case(cid)
    assert c["status"] == "closed" and c["closed_reason"] == "recovered"
    assert any("closed in the PashuVaani app: Recovered" in m["text"] for m in fake.to(555))
    with pytest.raises(HTTPException):
        run(webapi.api_update_case(cid, webapi.CaseUpdate(status="closed", closed_reason="lost")))


def test_app_sets_a_check_in(fake):
    a, b = two_doctors()
    farmer, cid = farmer_with_case()
    doctor_on(cid, a, b)
    run(webapi.api_update_case(cid, webapi.CaseUpdate(followup="1d")))
    c = db.get_case(cid)
    assert c["doctor_followup_at"] > db.now() + 80000 and c["doctor_followup_by"] == a["id"]
    run(webapi.api_update_case(cid, webapi.CaseUpdate(followup="off")))
    assert db.get_case(cid)["doctor_followup_at"] is None
    with pytest.raises(HTTPException):
        run(webapi.api_update_case(cid, webapi.CaseUpdate(followup="5y")))
