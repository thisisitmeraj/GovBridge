"""Normalize explicitly synthetic provider payloads."""

from datetime import datetime
from types import MappingProxyType

from .locations import resolve_terminal
from .models import (
    Availability,
    FareQuote,
    JourneyLeg,
    TransportService,
)


def _build_leg(
    *,
    provider,
    operator,
    service_id,
    mode,
    service_class,
    origin,
    destination,
    departure,
    arrival,
    fare_minor,
    seats,
):
    status = "UNKNOWN" if seats is None else "AVAILABLE" if seats > 0 else "SOLD_OUT"

    return JourneyLeg(
        service=TransportService(
            provider=provider,
            operator=operator,
            service_id=service_id,
            mode=mode,
            service_class=service_class,
            provenance="SYNTHETIC",
        ),
        origin=resolve_terminal(origin),
        destination=resolve_terminal(destination),
        departure=datetime.fromisoformat(departure),
        arrival=datetime.fromisoformat(arrival),
        fare=FareQuote(
            amount_minor=fare_minor,
            complete=fare_minor is not None,
        ),
        availability=Availability(
            status=status,
            seats=seats,
        ),
    )


def normalize_ksrtc(payload: dict) -> JourneyLeg:
    return _build_leg(
        provider="ksrtc",
        operator="KSRTC",
        service_id=payload["serviceNumber"],
        mode="bus",
        service_class=payload["busType"],
        origin=payload["boardingPoint"],
        destination=payload["droppingPoint"],
        departure=payload["departureTime"],
        arrival=payload["arrivalTime"],
        fare_minor=payload.get("farePaise"),
        seats=payload.get("availableSeats"),
    )


def normalize_tnstc(payload: dict) -> JourneyLeg:
    return _build_leg(
        provider="tnstc_setc",
        operator=payload["corporation"],
        service_id=payload["trip_id"],
        mode="bus",
        service_class=payload["category"],
        origin=payload["from_terminal"],
        destination=payload["to_terminal"],
        departure=payload["starts_at"],
        arrival=payload["ends_at"],
        fare_minor=payload.get("total_paise"),
        seats=payload.get("seats_remaining"),
    )


def normalize_irctc(payload: dict) -> JourneyLeg:
    return _build_leg(
        provider="irctc",
        operator="IRCTC",
        service_id=payload["train"]["number"],
        mode="rail",
        service_class=payload["train"]["class"],
        origin=payload["route"]["source"],
        destination=payload["route"]["target"],
        departure=payload["route"]["departure"],
        arrival=payload["route"]["arrival"],
        fare_minor=payload.get("fare", {}).get("paise"),
        seats=payload.get("inventory", {}).get("seats"),
    )


NORMALIZERS = MappingProxyType(
    {
        "ksrtc": normalize_ksrtc,
        "tnstc_setc": normalize_tnstc,
        "irctc": normalize_irctc,
    }
)


def normalize(provider: str, payload: dict) -> JourneyLeg:
    if provider not in NORMALIZERS:
        raise ValueError("Unsupported transport provider")

    if payload.get("provenance") != "SYNTHETIC":
        raise ValueError("Only synthetic payloads are permitted")

    return NORMALIZERS[provider](payload)
