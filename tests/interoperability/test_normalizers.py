import pytest
from pydantic import ValidationError

from govbridge.interoperability.normalizers import normalize

KSRTC = {
    "provenance": "SYNTHETIC",
    "serviceNumber": "mock-k01",
    "busType": "Express",
    "boardingPoint": "blr-bus",
    "droppingPoint": "mys-bus",
    "departureTime": "2030-01-01T20:00:00+05:30",
    "arrivalTime": "2030-01-01T23:00:00+05:30",
    "farePaise": 25000,
    "availableSeats": 12,
}

TNSTC = {
    "provenance": "SYNTHETIC",
    "corporation": "SETC",
    "trip_id": "mock-t01",
    "category": "Express",
    "from_terminal": "mys-bus",
    "to_terminal": "ooty-bus",
    "starts_at": "2030-01-02T00:30:00+05:30",
    "ends_at": "2030-01-02T05:00:00+05:30",
    "total_paise": 35000,
    "seats_remaining": 8,
}

IRCTC = {
    "provenance": "SYNTHETIC",
    "train": {
        "number": "mock-r01",
        "class": "SL",
    },
    "route": {
        "source": "blr-rail",
        "target": "cbe-rail",
        "departure": "2030-01-01T22:00:00+05:30",
        "arrival": "2030-01-02T06:00:00+05:30",
    },
    "fare": {"paise": 45000},
    "inventory": {"seats": 20},
}


@pytest.mark.parametrize(
    "provider,payload,operator,fare",
    [
        ("ksrtc", KSRTC, "KSRTC", 25000),
        ("tnstc_setc", TNSTC, "SETC", 35000),
        ("irctc", IRCTC, "IRCTC", 45000),
    ],
)
def test_normalization(provider, payload, operator, fare):
    leg = normalize(provider, payload)

    assert leg.service.provider == provider
    assert leg.service.operator == operator
    assert leg.service.provenance == "SYNTHETIC"
    assert leg.fare.amount_minor == fare
    assert leg.availability.status == "AVAILABLE"


def test_tnstc_identity():
    leg = normalize(
        "tnstc_setc",
        {**TNSTC, "corporation": "TNSTC"},
    )
    assert leg.service.operator == "TNSTC"


def test_missing_fare():
    leg = normalize("ksrtc", {**KSRTC, "farePaise": None})
    assert leg.fare.amount_minor is None
    assert not leg.fare.complete


def test_unknown_availability():
    leg = normalize("ksrtc", {**KSRTC, "availableSeats": None})
    assert leg.availability.status == "UNKNOWN"


def test_sold_out():
    leg = normalize("ksrtc", {**KSRTC, "availableSeats": 0})
    assert leg.availability.status == "SOLD_OUT"


def test_negative_seats():
    with pytest.raises(ValidationError):
        normalize("ksrtc", {**KSRTC, "availableSeats": -1})


def test_unknown_provider():
    with pytest.raises(ValueError):
        normalize("unknown", KSRTC)


def test_live_payload_rejected():
    with pytest.raises(ValueError):
        normalize("ksrtc", {**KSRTC, "provenance": "LIVE"})


def test_unknown_terminal():
    with pytest.raises(ValueError):
        normalize(
            "ksrtc",
            {**KSRTC, "boardingPoint": "unknown"},
        )


def test_overnight_rail():
    leg = normalize("irctc", IRCTC)
    assert leg.arrival.date() > leg.departure.date()


def test_interstate_rail():
    leg = normalize("irctc", IRCTC)
    assert leg.origin.location.state == "Karnataka"
    assert leg.destination.location.state == "Tamil Nadu"


def test_missing_required_field():
    payload = KSRTC.copy()
    del payload["serviceNumber"]

    with pytest.raises(KeyError):
        normalize("ksrtc", payload)
