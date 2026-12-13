"""The life of a case: one case = one animal, one problem, one number.

    asking -> confirming -> advised -> with a doctor -> closed
    (emergency words: straight to the officer and the doctors, then closed the same way)

A case ends when the doctor closes it (recovered / referred / died), when the farmer says "better" at the
48-hour check-in (status 'resolved'), or after CASE_AUTO_CLOSE_DAYS with no message at all. A closed case is
never reopened: the same animal sick again is a new case, linked through the animal's history. Closing a case
frees the doctor working on it and the farmer's chat, so their next words start fresh.
"""

from __future__ import annotations

import logging
from typing import Any

from . import config, db

log = logging.getLogger(__name__)

ENDED = ("closed", "resolved")
REASONS = {"recovered": "Recovered", "referred": "Referred to a clinic", "died": "The animal died",
           "no_reply": f"No message for {config.CASE_AUTO_CLOSE_DAYS} days", "dashboard": "Closed on the dashboard"}


def is_open(case: dict[str, Any] | None) -> bool:
    return bool(case) and case.get("status") not in ENDED


def release(case_id: int) -> None:
    """Nobody is working on this case any more: free the doctor, and the farmer's chat if it is on it."""
    db.execute("UPDATE vet_hospitals SET active_case_id=NULL WHERE active_case_id=?", (case_id,))
    row = db.one("SELECT f.channel_id FROM cases c JOIN farmers f ON f.id=c.farmer_id WHERE c.id=?", (case_id,))
    if row:
        conv = db.get_conversation(row["channel_id"])
        if conv and conv.get("case_id") == case_id:
            db.clear_conversation(row["channel_id"])


def close(case_id: int, reason: str) -> bool:
    """Close an open case for good. False if it was already closed (by someone else, or the timer)."""
    n = db.changed("UPDATE cases SET status='closed', closed_reason=?, closed_at=?, needs_human=0, updated_at=?"
                   " WHERE id=? AND status NOT IN ('closed','resolved')", (reason, db.now(), db.now(), case_id))
    release(case_id)
    return n == 1


def auto_close_due() -> list[int]:
    """Real cases with no message for CASE_AUTO_CLOSE_DAYS are closed as 'no_reply'. Demo cases are left alone."""
    cutoff = db.now() - config.CASE_AUTO_CLOSE_DAYS * 24 * 3600
    rows = db.query(
        "SELECT c.id FROM cases c WHERE c.status NOT IN ('closed','resolved') AND COALESCE(c.demo, 0)=0"
        " AND COALESCE((SELECT MAX(created_at) FROM messages m WHERE m.case_id=c.id), c.created_at) < ?", (cutoff,))
    closed = [r["id"] for r in rows if close(r["id"], "no_reply")]
    if closed:
        log.info("auto-closed %d silent case(s): %s", len(closed), closed)
    return closed
