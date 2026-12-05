from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query
from pydantic import ValidationError

from app.services.budget_suggestion_service import suggest_trip_budget
from app.services.input_service import (
    validate_travel_request,
    request_problems,
)
from app.services.destination_resolution import resolve_destination_id
from app.services.data_service import get_destinations
router = APIRouter(
    prefix="/api/v1/requests",
    tags=["Requests"],
)


@router.get("/budget-suggestion")
def get_budget_suggestion(
    destination: str | None = None,
    departure: str | None = None,
    duration_days: int = Query(default=2, alias="durationDays", ge=1, le=30),
    travelers: int = Query(default=2, ge=1, le=99),
):
    try:
        return suggest_trip_budget(
            destination=destination,
            departure=departure,
            duration_days=duration_days,
            travelers=travelers,
        )
    except (OSError, ValueError) as exc:
        raise HTTPException(
            status_code=500,
            detail={"code": "DATASET_ERROR", "message": "Unable to compute budget suggestion."},
        ) from exc




@router.post("/validate")
def validate_request(payload: dict[str, Any] = Body(...)):
    try:
        travel_request = validate_travel_request(payload)
    except ValidationError as exc:
        problems = request_problems(payload, exc)

        raise HTTPException(
            status_code=422,
            detail=problems,
        ) from exc

    normalized = travel_request.model_dump(mode="json", by_alias=True)
    preferences = normalized.get("preferences") or {}
    if preferences.get("destination"):
        try:
            destinations = get_destinations()
            destination_id = resolve_destination_id(preferences["destination"], destinations)
        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail={"code": "DATASET_ERROR", "message": "Unable to validate destination data."},
            ) from exc
        if destination_id is None:
            labels = [
                item.get("city") or item.get("city_name") or item.get("name") or item.get("id")
                for item in destinations if isinstance(item, dict)
            ]
            labels = [label for label in labels if isinstance(label, str) and label]
            message = "Destination is not supported by the current dataset."
            if labels:
                message += f" Choose one of: {', '.join(labels)}."
            raise HTTPException(
                status_code=422,
                detail={
                    "errors": [{
                        "loc": ["preferences", "destination"],
                        "msg": message,
                        "type": "value_error.destination_not_supported",
                    }],
                    "missing": [],
                    "conflicts": [],
                    "messages": [message],
                },
            )

    return {"valid": True, "data": normalized}
