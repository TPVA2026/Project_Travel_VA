"""Fixed MVP fares per person, one way: KNOWN dataset fares or ESTIMATED reference fares."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr

Text = Annotated[StrictStr, Field(min_length=1)]


class TransportReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Text
    destinationId: Text
    fromDestinationId: Text
    from_: Text = Field(alias="from")
    to: Text
    fromEn: Text | None = None
    toEn: Text | None = None
    kindOfTransport: Literal["bus", "train", "flight"]
    price: Annotated[StrictInt, Field(ge=0)]
    currency: Literal["VND"]
    priceScope: Literal["perPerson"]
    tripType: Literal["oneWay"]
    passengerType: Literal["adult"]
    serviceFeesIncluded: Literal[True]
    priceStatus: Literal["ESTIMATED", "KNOWN"]
    sourceUrl: StrictStr | None
    sourceStatus: Literal["PENDING", "PROVIDED"]
    excludedCosts: list[Literal["terminalTransfers"]]
    # Labelled estimates without a source URL say how the fare was estimated.
    priceSourceType: Literal["assistant_estimate"] | None = None
    priceBasis: Text | None = None
    priceCheckedOn: Text | None = None
