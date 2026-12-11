from govbridge.interoperability.simulation import (
    compare_simulation,
    synthetic_itineraries,
)


def test_three_candidates():
    assert len(synthetic_itineraries()) == 3


def test_all_providers_represented():
    providers = {
        leg.service.provider
        for itinerary in synthetic_itineraries()
        for leg in itinerary.legs
    }

    assert providers == {"ksrtc", "tnstc_setc", "irctc"}


def test_comparable_endpoints():
    for itinerary in synthetic_itineraries():
        assert itinerary.legs[0].origin.location.id == "blr"
        assert itinerary.legs[-1].destination.location.id == "ooty"


def test_synthetic_only():
    assert all(
        leg.service.provenance == "SYNTHETIC"
        for itinerary in synthetic_itineraries()
        for leg in itinerary.legs
    )


def test_cheapest_simulation():
    result = compare_simulation("cheapest")

    assert result[0].fare_minor == 60000


def test_fewest_transfers_simulation():
    result = compare_simulation("fewest_transfers")

    assert result[0].transfer_count == 0


def test_unknown_transfer_ranked_last():
    result = compare_simulation("cheapest")

    assert result[-1].feasibility == "UNVERIFIED"


def test_repeatable_results():
    assert compare_simulation("cheapest") == compare_simulation("cheapest")
