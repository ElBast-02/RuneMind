"""Work out boss progress from saved fight records. Nothing here reads or writes the database."""

from datetime import date, timedelta

from ..models.boss import ATTEMPT_LIMIT, NOTE_LIMIT

NOT_ATTEMPTED, IN_PROGRESS, DEFEATED = "Not Attempted", "In Progress", "Defeated"
STATUSES = (NOT_ATTEMPTED, IN_PROGRESS, DEFEATED)
GAME_RELEASE = date(2022, 2, 25)


def boss_progress(records):
    """Summarize one character's records for one boss."""
    wins = [record.fought_on for record in records if record.defeated]
    if wins:
        status = DEFEATED
    elif records:
        status = IN_PROGRESS
    else:
        status = NOT_ATTEMPTED
    return {
        "status": status,
        "attempts": sum(record.attempts for record in records),
        "first_win": min(wins, default=None),
        "last_fought": max((record.fought_on for record in records), default=None),
    }


def progress_by_boss(boss_ids, records):
    grouped = {boss_id: [] for boss_id in boss_ids}
    for record in records:
        if record.boss_id in grouped:
            grouped[record.boss_id].append(record)
    return {boss_id: boss_progress(rows) for boss_id, rows in grouped.items()}


def progress_totals(progress):
    totals = {status: 0 for status in STATUSES}
    for row in progress.values():
        totals[row["status"]] += 1
    return totals | {"bosses": len(progress), "attempts": sum(row["attempts"] for row in progress.values())}


def validated_record(form, today=None):
    """Return the checked values and None, or None and a message for the player."""
    raw_attempts = form.get("attempts", "").strip()
    if not (raw_attempts.isascii() and raw_attempts.isdecimal() and len(raw_attempts) <= 3
            and 1 <= int(raw_attempts) <= ATTEMPT_LIMIT):
        return None, f"Attempts must be a whole number from 1 to {ATTEMPT_LIMIT}."
    result = form.get("result")
    if result not in {"defeated", "not_defeated"}:
        return None, "Choose the result of the fight."
    try:
        fought_on = date.fromisoformat(form.get("fought_on", ""))
    except ValueError:
        return None, "Enter a valid date."
    # A player's local date can be one day ahead of the server's date.
    if not GAME_RELEASE <= fought_on <= (today or date.today()) + timedelta(days=1):
        return None, "The date must be between the game's release and today."
    note = form.get("note", "").strip()
    if len(note) > NOTE_LIMIT or "\x00" in note:
        return None, f"Notes can have up to {NOTE_LIMIT} characters."
    return {"attempts": int(raw_attempts), "defeated": result == "defeated",
            "fought_on": fought_on, "note": note or None}, None
