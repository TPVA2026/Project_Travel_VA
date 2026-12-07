from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.auth import AuthenticatedUser, get_current_user
from app.services.trip_store import (
    TRIP_STATUSES,
    TripConflict,
    create_trip,
    delete_trip,
    get_trip,
    list_trips,
    save_draft,
    update_trip,
    update_trip_meta,
)

router = APIRouter(prefix="/api/trips", tags=["trips"])

TripId = Annotated[str, Path(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")]
TripName = Annotated[str, Field(min_length=1, max_length=120)]


class TripBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    itinerary: dict[str, Any]
    name: TripName | None = None


class TripMetaBody(BaseModel):
    """PATCH body: rename and/or change status. At least one field."""

    model_config = ConfigDict(extra="forbid")
    name: TripName | None = None
    status: Literal["draft", "planned", "selected"] | None = None


class DraftBody(BaseModel):
    """The in-progress form. `form` is the wizard's own value object."""

    model_config = ConfigDict(extra="forbid")
    form: dict[str, Any]
    step: int = Field(ge=0, le=10)
    name: TripName | None = None


def _not_found():
    raise HTTPException(status_code=404, detail="Trip not found")


@router.get("")
def trips_index(
    status_filter: str | None = Query(default=None, alias="status"),
    user: AuthenticatedUser = Depends(get_current_user),
):
    """`?status=all` or a comma list (draft,planned,selected). Default: selected."""
    if status_filter is None:
        statuses = ("selected",)
    elif status_filter == "all":
        statuses = TRIP_STATUSES
    else:
        statuses = tuple(dict.fromkeys(part.strip() for part in status_filter.split(",") if part.strip()))
        if not statuses or any(item not in TRIP_STATUSES for item in statuses):
            raise HTTPException(status_code=422, detail="status must be all or draft, planned, selected")
    return {"trips": list_trips(user.id, statuses)}


@router.post("", status_code=status.HTTP_201_CREATED)
def trips_create(body: TripBody, user: AuthenticatedUser = Depends(get_current_user)):
    trip = create_trip(user.id, body.itinerary, name=body.name)
    if trip is None:
        _not_found()
    return {"trip": trip}


@router.get("/{trip_id}")
def trips_show(trip_id: TripId, user: AuthenticatedUser = Depends(get_current_user)):
    trip = get_trip(user.id, trip_id)
    if trip is None:
        _not_found()
    return {"trip": trip}


@router.put("/{trip_id}")
def trips_update(
    trip_id: TripId,
    body: TripBody,
    user: AuthenticatedUser = Depends(get_current_user),
):
    trip = update_trip(user.id, trip_id, body.itinerary, name=body.name)
    if trip is None:
        _not_found()
    return {"trip": trip}


@router.patch("/{trip_id}")
def trips_patch(
    trip_id: TripId,
    body: TripMetaBody,
    user: AuthenticatedUser = Depends(get_current_user),
):
    if body.name is None and body.status is None:
        raise HTTPException(status_code=422, detail="Send name and/or status")
    try:
        trip = update_trip_meta(user.id, trip_id, name=body.name, status=body.status)
    except TripConflict as exc:
        return JSONResponse({"error": exc.code, "message": exc.message}, status_code=409)
    if trip is None:
        _not_found()
    return {"trip": trip}


@router.put("/{trip_id}/draft")
def trips_save_draft(
    trip_id: TripId,
    body: DraftBody,
    response: Response,
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Create or update the draft stored under the form's trip id."""
    trip, created = save_draft(user.id, trip_id, {"form": body.form, "step": body.step}, name=body.name)
    if trip is None:
        _not_found()
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return {"trip": trip}


@router.delete("/{trip_id}", status_code=status.HTTP_204_NO_CONTENT)
def trips_delete(trip_id: TripId, user: AuthenticatedUser = Depends(get_current_user)):
    if not delete_trip(user.id, trip_id):
        _not_found()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
