import pytest
from test_composer import bus_leg, rail_leg, second_bus

from govbridge.interoperability.composer import compose_itinerary
from govbridge.interoperability.models import Availability
from govbridge.interoperability.ranking import rank_itineraries


def direct_journey(fare=50000, arrival="2030-01-02T04:00:00+05:30"):
    leg = bus_leg(
        destination="ooty-bus",
        arrival=arrival,
        fare=fare,
    )
    return compose_itinerary((leg,))


def test_cheapest_first():
    result = rank_itineraries((direct_journey(50000), direct_journey(30000)))

    assert result[0].fare_minor == 30000


def test_fastest_first():
    slow = direct_journey()
    fast = direct_journey(arrival="2030-01-02T02:00:00+05:30")

    result = rank_itineraries((slow, fast), "fastest")

    assert result[0].duration_minutes == 360


def test_unknown_fare_ranked_last():
    result = rank_itineraries((direct_journey(None), direct_journey(50000)))

    assert result[0].fare_minor == 50000
    assert result[1].fare_minor is None


def test_zero_fare_is_known():
    result = rank_itineraries((direct_journey(None), direct_journey(0)))

    assert result[0].fare_minor == 0


def test_fewest_transfers():
    indirect = compose_itinerary((bus_leg(), second_bus()))

    result = rank_itineraries(
        (indirect, direct_journey()),
        "fewest_transfers",
    )

    assert result[0].transfer_count == 0


def test_infeasible_excluded():
    itinerary = compose_itinerary(
        (bus_leg(), second_bus()),
        buffer_minutes=120,
    )

    assert rank_itineraries((itinerary,)) == ()


def test_sold_out_excluded():
    leg = bus_leg().model_copy(
        update={"availability": Availability(status="SOLD_OUT", seats=0)}
    )

    assert rank_itineraries((compose_itinerary((leg,)),)) == ()


def test_available_prioritized():
    leg = bus_leg(
        destination="ooty-bus",
        fare=80000,
    ).model_copy(update={"availability": Availability(status="AVAILABLE", seats=5)})

    available = compose_itinerary((leg,))
    unknown = direct_journey(30000)

    result = rank_itineraries((unknown, available))

    assert result[0].availability_confirmed


def test_unverified_transfer_retained():
    itinerary = compose_itinerary((bus_leg(), rail_leg()))

    result = rank_itineraries((itinerary,))

    assert result[0].feasibility == "UNVERIFIED"


def test_empty_candidates():
    assert rank_itineraries(()) == ()


def test_invalid_preference():
    with pytest.raises(ValueError):
        rank_itineraries((direct_journey(),), "unknown")
