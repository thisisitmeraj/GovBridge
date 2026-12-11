"""Canonical transport contracts for cross-platform interoperability."""

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

TransportProvider = Literal["ksrtc", "tnstc_setc", "irctc"]
TransportMode = Literal["bus", "rail"]


class CanonicalModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Location(CanonicalModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    state: str = Field(min_length=1)
    country: Literal["IN"] = "IN"


class Terminal(CanonicalModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    location: Location
    mode: TransportMode


class FareQuote(CanonicalModel):
    currency: Literal["INR"] = "INR"
    amount_minor: int | None = Field(default=None, ge=0)
    passenger_count: int = Field(default=1, ge=1)
    complete: bool = False

    @model_validator(mode="after")
    def validate_fare(self) -> Self:
        if self.complete and self.amount_minor is None:
            raise ValueError("Complete fare requires an amount")
        return self


class Availability(CanonicalModel):
    status: Literal[
        "AVAILABLE",
        "SOLD_OUT",
        "WAITLISTED",
        "RAC",
        "UNKNOWN",
    ] = "UNKNOWN"
    seats: int | None = Field(default=None, ge=0)
    observed_at: datetime | None = None

    @model_validator(mode="after")
    def validate_availability(self) -> Self:
        if self.observed_at is not None and self.observed_at.utcoffset() is None:
            raise ValueError("Observation requires timezone")

        if self.status == "SOLD_OUT" and self.seats not in (None, 0):
            raise ValueError("Sold-out service cannot have seats")

        if self.status == "AVAILABLE" and self.seats == 0:
            raise ValueError("Available service cannot have zero seats")

        if self.status == "UNKNOWN" and self.seats is not None:
            raise ValueError("Unknown availability cannot assert seats")

        return self


class TransportService(CanonicalModel):
    provider: TransportProvider
    operator: Literal["KSRTC", "TNSTC", "SETC", "IRCTC"]
    service_id: str = Field(min_length=1)
    mode: TransportMode
    service_class: str = Field(min_length=1)
    provenance: Literal["SYNTHETIC"]

    @model_validator(mode="after")
    def validate_provider(self) -> Self:
        allowed = {
            "ksrtc": ("bus", {"KSRTC"}),
            "tnstc_setc": ("bus", {"TNSTC", "SETC"}),
            "irctc": ("rail", {"IRCTC"}),
        }
        mode, operators = allowed[self.provider]

        if self.mode != mode or self.operator not in operators:
            raise ValueError("Provider, operator or mode mismatch")

        return self


class JourneyLeg(CanonicalModel):
    service: TransportService
    origin: Terminal
    destination: Terminal
    departure: datetime
    arrival: datetime
    fare: FareQuote = Field(default_factory=FareQuote)
    availability: Availability = Field(default_factory=Availability)

    @model_validator(mode="after")
    def validate_leg(self) -> Self:
        if self.departure.utcoffset() is None or self.arrival.utcoffset() is None:
            raise ValueError("Journey times require timezone")

        if self.arrival <= self.departure:
            raise ValueError("Arrival must follow departure")

        if (
            self.origin.mode != self.service.mode
            or self.destination.mode != self.service.mode
        ):
            raise ValueError("Terminal mode mismatch")

        if self.origin.id == self.destination.id:
            raise ValueError("Origin and destination must differ")

        return self


class Transfer(CanonicalModel):
    origin: Terminal
    destination: Terminal
    travel_minutes: int | None = Field(default=None, ge=0)
    buffer_minutes: int = Field(ge=0)


class Itinerary(CanonicalModel):
    legs: tuple[JourneyLeg, ...] = Field(min_length=1)
    transfers: tuple[Transfer, ...] = ()

    @model_validator(mode="after")
    def validate_structure(self) -> Self:
        if len(self.transfers) != len(self.legs) - 1:
            raise ValueError("Transfer count must match journey legs")

        for index, transfer in enumerate(self.transfers):
            previous = self.legs[index]
            following = self.legs[index + 1]

            if (
                transfer.origin != previous.destination
                or transfer.destination != following.origin
            ):
                raise ValueError("Transfer terminals do not match legs")

        return self
