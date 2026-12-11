from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from govbridge.interoperability.models import (
    Availability,
    FareQuote,
    Itinerary,
    JourneyLeg,
    Location,
    Terminal,
    TransportService,
)

IST = timezone(timedelta(hours=5, minutes=30))


def make_leg(**changes):
    origin = Location(
        id="blr",
        name="Bengaluru",
        state="Karnataka",
    )
    destination = Location(
        id="ooty",
        name="Ooty",
        state="Tamil Nadu",
    )

    data = {
        "service": TransportService(
            provider="ksrtc",
            operator="KSRTC",
            service_id="synthetic-001",
            mode="bus",
            service_class="Express",
            provenance="SYNTHETIC",
        ),
        "origin": Terminal(
            id="blr-bus",
            name="Synthetic Bengaluru terminal",
            location=origin,
            mode="bus",
        ),
        "destination": Terminal(
            id="ooty-bus",
            name="Synthetic Ooty terminal",
            location=destination,
            mode="bus",
        ),
        "departure": datetime(2030, 1, 1, 22, tzinfo=IST),
        "arrival": datetime(2030, 1, 2, 6, tzinfo=IST),
    }
    data.update(changes)
    return JourneyLeg(**data)


def test_overnight_interstate_journey():
    leg = make_leg()

    assert leg.arrival - leg.departure == timedelta(hours=8)
    assert leg.origin.location.state != leg.destination.location.state


def test_unknown_fare():
    assert FareQuote().amount_minor is None


def test_unknown_availability():
    assert Availability().status == "UNKNOWN"


def test_negative_fare_rejected():
    with pytest.raises(ValidationError):
        FareQuote(amount_minor=-100)


def test_incomplete_total_rejected():
    with pytest.raises(ValidationError):
        FareQuote(complete=True)


def test_impossible_arrival_rejected():
    with pytest.raises(ValidationError):
        make_leg(arrival=datetime(2030, 1, 1, 10, tzinfo=IST))


def test_naive_datetime_rejected():
    with pytest.raises(ValidationError):
        make_leg(departure=datetime(2030, 1, 1, 22))


def test_provider_mismatch_rejected():
    with pytest.raises(ValidationError):
        TransportService(
            provider="irctc",
            operator="KSRTC",
            service_id="synthetic-002",
            mode="bus",
            service_class="Express",
            provenance="SYNTHETIC",
        )


@pytest.mark.parametrize("operator", ["TNSTC", "SETC"])
def test_tamil_nadu_operator_identity(operator):
    service = TransportService(
        provider="tnstc_setc",
        operator=operator,
        service_id="synthetic-003",
        mode="bus",
        service_class="Express",
        provenance="SYNTHETIC",
    )

    assert service.operator == operator


def test_false_availability_rejected():
    with pytest.raises(ValidationError):
        Availability(status="SOLD_OUT", seats=10)


def test_single_leg_itinerary():
    itinerary = Itinerary(legs=(make_leg(),))

    assert len(itinerary.legs) == 1


def test_missing_transfer_rejected():
    with pytest.raises(ValidationError):
        Itinerary(legs=(make_leg(), make_leg()))


def test_live_provenance_rejected():
    with pytest.raises(ValidationError):
        TransportService(
            provider="ksrtc",
            operator="KSRTC",
            service_id="001",
            mode="bus",
            service_class="Express",
            provenance="LIVE",
        )
