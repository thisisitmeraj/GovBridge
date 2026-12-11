"""End-to-end synthetic interoperability scenarios."""

from test_composer import bus_leg, rail_leg, second_bus

from govbridge.interoperability.composer import (
    compose_itinerary,
    total_duration_minutes,
    total_fare_minor,
)
from govbridge.interoperability.models import (
    Availability,
    Itinerary,
    Transfer,
)
from govbridge.interoperability.ranking import rank_itineraries
from govbridge.interoperability.transfers import itinerary_status


def test_interstate_bus_to_bus():
    itinerary = compose_itinerary((bus_leg(), second_bus()))

    assert itinerary.legs[0].service.provider == "ksrtc"
    assert itinerary.legs[1].service.provider == "tnstc_setc"
    assert itinerary.legs[0].origin.location.state == "Karnataka"
    assert itinerary.legs[-1].destination.location.state == "Tamil Nadu"
    assert itinerary_status(itinerary) == "FEASIBLE"
    assert total_fare_minor(itinerary) == 60000


def test_overnight_connection():
    itinerary = compose_itinerary((bus_leg(), second_bus()))

    assert itinerary.legs[-1].arrival.date() > (itinerary.legs[0].departure.date())
    assert total_duration_minutes(itinerary) == 540


def test_three_provider_journey():
    final_leg = bus_leg(
        provider="tnstc_setc",
        origin="cbe-bus",
        destination="ooty-bus",
        departure="2030-01-02T09:00:00+05:30",
        arrival="2030-01-02T12:00:00+05:30",
        fare=20000,
    )

    itinerary = compose_itinerary((bus_leg(), rail_leg(), final_leg))

    providers = {leg.service.provider for leg in itinerary.legs}

    assert providers == {"ksrtc", "tnstc_setc", "irctc"}
    assert len(itinerary.transfers) == 2
    assert total_fare_minor(itinerary) == 90000
    assert itinerary_status(itinerary) == "UNVERIFIED"


def test_different_terminal_connection():
    first = bus_leg()
    second = rail_leg()

    itinerary = Itinerary(
        legs=(first, second),
        transfers=(
            Transfer(
                origin=first.destination,
                destination=second.origin,
                travel_minutes=60,
                buffer_minutes=30,
            ),
        ),
    )

    assert itinerary_status(itinerary) == "FEASIBLE"


def test_impossible_connection_excluded():
    itinerary = compose_itinerary(
        (bus_leg(), second_bus()),
        buffer_minutes=120,
    )

    assert itinerary_status(itinerary) == "INFEASIBLE"
    assert rank_itineraries((itinerary,)) == ()


def test_incomplete_fare_preserved():
    itinerary = compose_itinerary((bus_leg(), second_bus(fare=None)))

    result = rank_itineraries((itinerary,))

    assert result[0].fare_minor is None


def test_sold_out_second_leg():
    following = second_bus().model_copy(
        update={"availability": Availability(status="SOLD_OUT", seats=0)}
    )

    itinerary = compose_itinerary((bus_leg(), following))

    assert rank_itineraries((itinerary,)) == ()


def test_synthetic_provenance_preserved():
    itinerary = compose_itinerary((bus_leg(), second_bus()))

    result = rank_itineraries((itinerary,))

    assert all(
        leg.service.provenance == "SYNTHETIC" for leg in result[0].itinerary.legs
    )


def test_cheaper_impossible_route_not_recommended():
    cheap = compose_itinerary(
        (bus_leg(), second_bus(fare=1000)),
        buffer_minutes=120,
    )

    feasible = compose_itinerary((bus_leg(), second_bus()))

    result = rank_itineraries((cheap, feasible))

    assert len(result) == 1
    assert result[0].itinerary == feasible


def test_unknown_availability_not_confirmed():
    itinerary = compose_itinerary((bus_leg(), second_bus()))

    result = rank_itineraries((itinerary,))

    assert not result[0].availability_confirmed
