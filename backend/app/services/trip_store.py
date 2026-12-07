"""Small SQLite repository for durable, account-owned trips.

A trip moves through three states (TPVA-89):

- ``draft``: the user is still filling in the form; ``draft`` holds the form
  values and the wizard step.
- ``planned``: candidate plans were generated; ``plans`` holds them so Back
  and My Trips can show them again.
- ``selected``: the user chose an itinerary; ``itinerary`` holds it.

Every function takes the owner id and only touches that owner's rows. A trip
id that belongs to someone else behaves exactly like a missing one.
"""

import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

TRIP_STATUSES = ("draft", "planned", "selected")
TRIP_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,100}$")
NAME_MAX = 120


class TripConflict(Exception):
    """A requested change does not fit the trip's stored data."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def database_path() -> Path:
    configured = os.getenv("TRIPS_DATABASE_PATH", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    return Path(__file__).resolve().parents[2] / "data" / "travel-va.sqlite3"


# Columns added after the first release. Each is added only when missing, so an
# existing database keeps every row. Rows saved before TPVA-89 always held a
# chosen itinerary, so they read as ``selected``.
_ADDED_COLUMNS = (
    ("name", "TEXT"),
    ("status", "TEXT NOT NULL DEFAULT 'selected'"),
    ("draft_json", "TEXT"),
    ("plans_json", "TEXT"),
)


def _migrate(connection: sqlite3.Connection) -> None:
    present = {row["name"] for row in connection.execute("PRAGMA table_info(saved_trips)")}
    for column, definition in _ADDED_COLUMNS:
        if column not in present:
            connection.execute(f"ALTER TABLE saved_trips ADD COLUMN {column} {definition}")
    connection.commit()


def _connect() -> sqlite3.Connection:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS saved_trips (
            id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL,
            title TEXT NOT NULL,
            destination TEXT,
            itinerary_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_saved_trips_owner_updated "
        "ON saved_trips(owner_id, updated_at DESC)"
    )
    _migrate(connection)
    return connection


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _loads(raw: str | None) -> Any:
    return None if raw is None else json.loads(raw)


def _resume(status: str, draft: Any) -> dict[str, Any]:
    """Where the frontend should reopen this trip."""
    if status == "selected":
        return {"view": "selected", "step": None}
    if status == "planned":
        return {"view": "results", "step": None}
    step = draft.get("step") if isinstance(draft, dict) else None
    return {"view": "form", "step": step if isinstance(step, int) else 0}


def _serialize(row: sqlite3.Row, *, include_payload: bool = True) -> dict[str, Any]:
    # itinerary_json is NOT NULL in the original table, so a trip without a
    # chosen itinerary stores the JSON text "null".
    itinerary = _loads(row["itinerary_json"])
    draft = _loads(row["draft_json"])
    plans = _loads(row["plans_json"])
    name = row["name"] or row["title"]
    status = row["status"] if row["status"] in TRIP_STATUSES else "selected"
    result: dict[str, Any] = {
        "id": row["id"],
        "name": name,
        # `title` mirrors `name` so clients written before TPVA-89 show renames.
        "title": name,
        "destination": row["destination"],
        "status": status,
        "hasDraft": draft is not None,
        "hasPlans": plans is not None,
        "hasItinerary": itinerary is not None,
        "resume": _resume(status, draft),
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }
    if include_payload:
        result["itinerary"] = itinerary
        result["draft"] = draft
        result["plans"] = plans
    return result


def default_trip_name(form: dict[str, Any] | None = None, now: date | None = None) -> str:
    """"Huế · 12/2026": destination and the trip month, like the frontend default."""
    form = form if isinstance(form, dict) else {}
    request_like = form.get("request") if isinstance(form.get("request"), dict) else form
    month = None
    period = request_like.get("travelPeriod") if isinstance(request_like.get("travelPeriod"), dict) else {}
    for value in (form.get("startDate"), period.get("startDate"), form.get("travelMonth")):
        match = re.match(r"^(\d{4})-(\d{2})", str(value or "").strip())
        if match:
            month = f"{match.group(2)}/{match.group(1)}"
            break
    if month is None:
        today = now or datetime.now(timezone.utc).date()
        month = f"{today.month:02d}/{today.year}"
    preferences = request_like.get("preferences") if isinstance(request_like.get("preferences"), dict) else {}
    destination = str(form.get("destination") or preferences.get("destination") or "").strip()
    departure = str(form.get("departureLocation") or request_like.get("departureLocation") or "").strip()
    if destination:
        name = f"{destination} · {month}"
    elif departure:
        name = f"From {departure} · {month}"
    else:
        name = f"Trip · {month}"
    return name[:NAME_MAX]


def clean_name(name: Any) -> str | None:
    text = str(name or "").strip()
    return text[:NAME_MAX] or None


def _itinerary_title(itinerary: dict[str, Any]) -> str:
    return str(itinerary.get("title") or itinerary.get("destination") or "Saved trip")[:200]


def _itinerary_destination(itinerary: dict[str, Any]) -> Any:
    return itinerary.get("destination") or itinerary.get("destinationId")


def _requested_trip_id(itinerary: dict[str, Any]) -> str | None:
    """The trip id the form generated, carried on the saved itinerary's request."""
    request = itinerary.get("request")
    trip_id = request.get("tripId") if isinstance(request, dict) else None
    if isinstance(trip_id, str) and TRIP_ID_PATTERN.match(trip_id):
        return trip_id
    return None


def _row(connection: sqlite3.Connection, trip_id: str) -> sqlite3.Row | None:
    return connection.execute("SELECT * FROM saved_trips WHERE id = ?", (trip_id,)).fetchone()


def _owned_row(connection: sqlite3.Connection, owner_id: str, trip_id: str) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT * FROM saved_trips WHERE id = ? AND owner_id = ?", (trip_id, owner_id)
    ).fetchone()


def _insert(connection, *, trip_id, owner_id, title, name, destination, status,
            itinerary=None, draft=None, plans=None) -> None:
    now = _now()
    connection.execute(
        """
        INSERT INTO saved_trips (id, owner_id, title, destination, itinerary_json,
                                 created_at, updated_at, name, status, draft_json, plans_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (trip_id, owner_id, title, destination, json.dumps(itinerary), now, now, name, status,
         None if draft is None else json.dumps(draft),
         None if plans is None else json.dumps(plans)),
    )


def trip_owner(trip_id: str) -> str | None:
    """Owner of a trip id, used to refuse writes into another account's id."""
    with closing(_connect()) as connection:
        row = connection.execute("SELECT owner_id FROM saved_trips WHERE id = ?", (trip_id,)).fetchone()
    return row["owner_id"] if row else None


def create_trip(owner_id: str, itinerary: dict[str, Any], *, name: str | None = None) -> dict[str, Any] | None:
    """Save a chosen itinerary.

    When the itinerary's request carries the form's ``tripId`` and this owner
    already has that trip (a draft or planned trip), the trip is completed in
    place instead of duplicated. Returns None if that id is another owner's.
    """
    trip_id = _requested_trip_id(itinerary)
    if trip_id is not None:
        owner = trip_owner(trip_id)
        if owner is not None:
            if owner != owner_id:
                return None
            return update_trip(owner_id, trip_id, itinerary, name=name)
    else:
        trip_id = str(uuid4())
    request = itinerary.get("request") if isinstance(itinerary.get("request"), dict) else {}
    with closing(_connect()) as connection:
        _insert(
            connection, trip_id=trip_id, owner_id=owner_id,
            title=_itinerary_title(itinerary),
            name=clean_name(name) or clean_name(request.get("tripName")),
            destination=_itinerary_destination(itinerary),
            status="selected", itinerary=itinerary,
        )
        connection.commit()
        row = _row(connection, trip_id)
    return _serialize(row)


def list_trips(owner_id: str, statuses: tuple[str, ...] = ("selected",)) -> list[dict[str, Any]]:
    """Summaries, newest first. The default keeps the pre-TPVA-89 behaviour."""
    marks = ",".join("?" for _ in statuses)
    with closing(_connect()) as connection:
        rows = connection.execute(
            f"SELECT * FROM saved_trips WHERE owner_id = ? AND status IN ({marks}) "
            "ORDER BY updated_at DESC, id DESC",
            (owner_id, *statuses),
        ).fetchall()
    return [_serialize(row, include_payload=False) for row in rows]


def get_trip(owner_id: str, trip_id: str) -> dict[str, Any] | None:
    with closing(_connect()) as connection:
        row = _owned_row(connection, owner_id, trip_id)
    return _serialize(row) if row else None


def update_trip(owner_id: str, trip_id: str, itinerary: dict[str, Any], *,
                name: str | None = None) -> dict[str, Any] | None:
    """Replace the chosen itinerary; the trip becomes ``selected``.

    A name the user set is kept; only the itinerary-derived title changes.
    """
    with closing(_connect()) as connection:
        cursor = connection.execute(
            """
            UPDATE saved_trips
            SET title = ?, destination = ?, itinerary_json = ?, status = 'selected',
                name = COALESCE(?, name), updated_at = ?
            WHERE id = ? AND owner_id = ?
            """,
            (_itinerary_title(itinerary), _itinerary_destination(itinerary), json.dumps(itinerary),
             clean_name(name), _now(), trip_id, owner_id),
        )
        connection.commit()
        if cursor.rowcount == 0:
            return None
        row = _row(connection, trip_id)
    return _serialize(row)


def save_draft(owner_id: str, trip_id: str, draft: dict[str, Any], *,
               name: str | None = None) -> tuple[dict[str, Any] | None, bool]:
    """Store the in-progress form under ``trip_id``; create the trip if new.

    The id may come from the frontend (``tripId`` in the form). Returns
    ``(trip, created)``; ``(None, False)`` if the id belongs to another owner.
    Saving a draft does not change the status of a planned/selected trip, so
    going Back to edit the form never discards plans or the chosen itinerary.
    """
    with closing(_connect()) as connection:
        existing = _row(connection, trip_id)
        if existing is not None and existing["owner_id"] != owner_id:
            return None, False
        form = draft.get("form") if isinstance(draft.get("form"), dict) else {}
        if existing is None:
            _insert(
                connection, trip_id=trip_id, owner_id=owner_id,
                title=default_trip_name(form),
                name=clean_name(name) or clean_name(form.get("tripName")) or default_trip_name(form),
                destination=clean_name(form.get("destination")),
                status="draft", draft=draft,
            )
            created = True
        else:
            connection.execute(
                """
                UPDATE saved_trips SET draft_json = ?, name = COALESCE(?, name),
                    destination = COALESCE(destination, ?), updated_at = ?
                WHERE id = ? AND owner_id = ?
                """,
                (json.dumps(draft), clean_name(name), clean_name(form.get("destination")),
                 _now(), trip_id, owner_id),
            )
            created = False
        connection.commit()
        row = _row(connection, trip_id)
    return _serialize(row), created


def save_plans(owner_id: str, trip_id: str, plans: dict[str, Any], *,
               name: str | None = None, destination: str | None = None) -> dict[str, Any] | None:
    """Store generated plans (server-evaluated) for Back and My Trips.

    Creates the trip as ``planned`` if it does not exist. A draft becomes
    ``planned``; a ``selected`` trip keeps its chosen itinerary and status.
    Returns None if the id belongs to another owner.
    """
    with closing(_connect()) as connection:
        existing = _row(connection, trip_id)
        if existing is not None and existing["owner_id"] != owner_id:
            return None
        if existing is None:
            fallback = default_trip_name(plans)
            _insert(
                connection, trip_id=trip_id, owner_id=owner_id,
                title=fallback, name=clean_name(name) or fallback,
                destination=destination, status="planned", plans=plans,
            )
        else:
            connection.execute(
                """
                UPDATE saved_trips SET plans_json = ?,
                    status = CASE WHEN status = 'draft' THEN 'planned' ELSE status END,
                    name = COALESCE(name, ?), destination = COALESCE(destination, ?),
                    updated_at = ?
                WHERE id = ? AND owner_id = ?
                """,
                (json.dumps(plans), clean_name(name), destination, _now(), trip_id, owner_id),
            )
        connection.commit()
        row = _row(connection, trip_id)
    return _serialize(row)


def update_trip_meta(owner_id: str, trip_id: str, *, name: str | None = None,
                     status: str | None = None) -> dict[str, Any] | None:
    """Rename a trip and/or move it to another status.

    A status needs its data: ``planned`` needs saved plans and ``selected`` a
    chosen itinerary. Raises TripConflict otherwise. ``draft`` is always
    allowed (the user went back to edit); stored plans/itinerary are kept.
    """
    with closing(_connect()) as connection:
        row = _owned_row(connection, owner_id, trip_id)
        if row is None:
            return None
        if status is not None:
            if status not in TRIP_STATUSES:
                raise TripConflict("INVALID_STATUS", "Unknown trip status.")
            if status == "planned" and row["plans_json"] is None:
                raise TripConflict("NO_PLANS", "This trip has no generated plans yet.")
            if status == "selected" and _loads(row["itinerary_json"]) is None:
                raise TripConflict("NO_ITINERARY", "This trip has no chosen itinerary yet.")
        connection.execute(
            """
            UPDATE saved_trips SET name = COALESCE(?, name), status = COALESCE(?, status),
                updated_at = ?
            WHERE id = ? AND owner_id = ?
            """,
            (clean_name(name), status, _now(), trip_id, owner_id),
        )
        connection.commit()
        row = _row(connection, trip_id)
    return _serialize(row)


def delete_trip(owner_id: str, trip_id: str) -> bool:
    with closing(_connect()) as connection:
        cursor = connection.execute(
            "DELETE FROM saved_trips WHERE id = ? AND owner_id = ?",
            (trip_id, owner_id),
        )
        connection.commit()
    return cursor.rowcount > 0
