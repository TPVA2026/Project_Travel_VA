"""Display metadata for the exact places referenced by a client itinerary."""

from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Query

from app.services.ai.planning_price import planning_price
from app.services.data_service import load_dataset
from app.services.price_evidence import price_evidence_status

router = APIRouter(prefix="/api/v1/places", tags=["Places"])


def _http_url(value) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value:
        return None
    try:
        parsed = urlparse(value)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    return value


def _is_host_domain(url: str, domain: str) -> bool:
    host = urlparse(url).netloc.lower()
    return host == domain or host.endswith(f".{domain}")


def _source_metadata(place: dict) -> dict:
    """Pick the source a traveler can open, preferring the curated source."""
    entries = place.get("sources") if isinstance(place.get("sources"), list) else []
    intro_sources = place.get("introSources") if isinstance(place.get("introSources"), list) else []
    valid_intro_urls = [url for item in intro_sources if (url := _http_url(item))]
    wiki_url = next(
        (url for url in valid_intro_urls if _is_host_domain(url, "wikipedia.org")),
        None,
    )

    source_url = None
    for candidate in (
        place.get("sourceUrl"),
        place.get("preferredSourceUrl"),
        place.get("source"),
    ):
        source_url = _http_url(candidate)
        if source_url:
            break
    if source_url is None:
        for entry in entries:
            if isinstance(entry, dict):
                source_url = _http_url(entry.get("url"))
                if source_url:
                    break

    if source_url and _is_host_domain(source_url, "opentripmap.com") and wiki_url:
        source_url = wiki_url

    if source_url is None:
        if wiki_url:
            source_url = wiki_url
        else:
            source_url = next(
                (url for url in valid_intro_urls if "openstreetmap.org/node/" not in url.lower()),
                valid_intro_urls[0] if valid_intro_urls else None,
            )

    publisher = None
    if source_url:
        if _is_host_domain(source_url, "wikipedia.org"):
            publisher = "Wikipedia"
        if publisher is None:
            for entry in entries:
                if isinstance(entry, dict) and entry.get("url") == source_url:
                    candidate = entry.get("publisher")
                    if isinstance(candidate, str) and candidate.strip():
                        publisher = candidate.strip()
                        break
        if publisher is None:
            publisher = urlparse(source_url).netloc.removeprefix("www.") or None

    return {"source": publisher, "sourceUrl": source_url}


@router.get("")
def list_places(ids: list[str] = Query(default=[], max_length=500), destination: str | None = None,
                catalog: bool = False):
    if catalog and (not destination or not destination.strip()):
        raise HTTPException(status_code=422, detail="A destination is required for the place catalog.")
    if not ids and not catalog:
        return {"places": []}
    try:
        dataset = load_dataset(destination=destination)
    except (OSError, ValueError):
        raise HTTPException(status_code=500, detail="Unable to load place metadata.") from None
    wanted = set(ids)
    fields = (
        "id", "name", "nameEn", "destinationId", "city", "address",
        "openingHours", "priceDisplay", "description", "descriptionEn", "intro", "images",
        "latitude", "longitude", "googlemapid",
        "unitPriceVnd", "avgPricePerPersonVnd", "priceType", "priceVerificationStatus",
        "planningPriceVnd", "ticketPricesVnd", "diningEstimateEvidence",
    )
    places = []
    for collection, kind in (("attractions", "sightseeing"), ("dining", "dining"), ("hotels", "accommodation")):
        for place in dataset.get(collection, []):
            if (catalog and not ids) or place["id"] in wanted:
                details = {}
                dining = kind == "dining"
                if dining:
                    plan_price = planning_price(place, dining=True)
                    details = {
                        "priceVnd": plan_price,
                        "planningPriceVnd": plan_price,
                        "costStatus": price_evidence_status(place, dining=True),
                    }
                elif catalog:
                    details = {
                        "priceVnd": place.get("priceVnd"),
                        "costStatus": price_evidence_status(place, dining=False),
                    }
                places.append(
                    {
                        **{key: place.get(key) for key in fields},
                        **_source_metadata(place),
                        **details,
                        "type": kind,
                    }
                )
    return {"places": places}
