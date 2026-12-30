from datetime import datetime, timedelta

import pytest

from govbridge.interoperability.simulation import synthetic_itineraries
from govbridge.planning.coordinator import coordinate
from govbridge.planning.intent import CitizenIntent, TravelConstraints
from govbridge.planning.travel_policy import validate_travel_plan


def setup_journey():
    from govbridge.replanning import RecoveryPosition

    constraints = TravelConstraints(
        origin="blr", destination="ooty", departure_date="2030-01-01", travel="both"
    )
    legs = tuple(leg for route in synthetic_itineraries() for leg in route.legs)
    position = RecoveryPosition(location="Bengaluru", available_from=legs[0].departure)
    return constraints, position, legs


def test_alternatives_rank_direct_and_connected_routes_independent_of_input_order():
    from govbridge.replanning import rank_alternatives

    constraints, position, legs = setup_journey()
    actual = rank_alternatives(constraints, position, legs + legs[:1])
    assert [route.fare_minor for route in actual] == [60000, 70000, 65000]
    assert actual[-1].feasibility == "UNVERIFIED"
    assert actual == rank_alternatives(constraints, position, tuple(reversed(legs)))


def test_missed_connection_uses_actual_location_time_and_remaining_budget():
    from govbridge.replanning import RecoveryPosition, rank_alternatives

    constraints, _, legs = setup_journey()
    missed = legs[2]
    now = missed.departure + timedelta(minutes=10)
    later = missed.model_copy(
        update={"departure": now, "arrival": now + timedelta(hours=5)}
    )
    position = RecoveryPosition(
        location="mys", available_from=now, remaining_budget_minor=35000
    )
    routes = rank_alternatives(constraints, position, legs + (later,))
    assert len(routes) == 1
    assert routes[0].itinerary.legs == (later,)
    assert (
        rank_alternatives(
            constraints,
            position.model_copy(update={"remaining_budget_minor": 34999}),
            legs + (later,),
        )
        == ()
    )


def test_unknown_cost_and_party_size_do_not_satisfy_hard_constraints():
    from govbridge.replanning import rank_alternatives

    constraints, position, legs = setup_journey()
    unknown = legs[0].model_copy(
        update={"fare": legs[0].fare.model_copy(update={"complete": False})}
    )
    assert rank_alternatives(constraints, position, (unknown,))[0].fare_minor is None
    assert (
        rank_alternatives(
            constraints.model_copy(update={"budget_minor": 70000}), position, (unknown,)
        )
        == ()
    )
    assert (
        rank_alternatives(
            constraints.model_copy(update={"passengers": 2}), position, legs
        )
        == ()
    )


def test_partial_completion_preserves_unaffected_steps_and_revalidates_selection():
    from govbridge.replanning import propose_replan

    constraints, position, legs = setup_journey()
    plan = coordinate(
        CitizenIntent(goal="Synthetic trip", domain="travel", constraints=constraints)
    ).plan
    completed = ("tn_epass_check_requirement",)
    result = propose_replan(
        plan, "ksrtc_search_routes", completed, position, legs, alternative_index=2
    )
    assert set(result.affected_step_ids) == {
        "ksrtc_search_routes",
        "validate",
        "review",
    }
    assert result.preserved_completed_step_ids == completed
    assert {s for s in result.plan.steps if s.id in result.preserved_step_ids} == {
        s for s in plan.steps if s.id in result.preserved_step_ids
    }
    assert result.alternative.itinerary.legs == (legs[3], legs[4])
    for leg in result.alternative.itinerary.legs:
        step = next(s for s in result.plan.steps if leg.service.service_id in s.reason)
        assert step.operation.provider == leg.service.provider
        assert step.operation.operator == leg.service.operator
        assert step.requires_approval
    assert result.plan.actionable is False
    assert validate_travel_plan(result.plan).order[-1] == "review"


@pytest.mark.parametrize(
    "failed,completed,index",
    [
        ("missing", (), 0),
        ("ksrtc_search_routes", ("ksrtc_search_routes",), 0),
        ("ksrtc_search_routes", ("review",), 0),
        ("ksrtc_search_routes", (), -1),
        ("tn_epass_check_requirement", (), 0),
    ],
)
def test_invalid_replan_requests_fail_closed(failed, completed, index):
    from govbridge.replanning import propose_replan

    constraints, position, legs = setup_journey()
    plan = coordinate(
        CitizenIntent(goal="Synthetic trip", domain="travel", constraints=constraints)
    ).plan
    with pytest.raises(ValueError):
        propose_replan(plan, failed, completed, position, legs, alternative_index=index)


def test_position_rejects_naive_time():
    from govbridge.replanning import RecoveryPosition

    with pytest.raises(ValueError):
        RecoveryPosition(location="blr", available_from=datetime(2030, 1, 1))


def test_departure_window_allows_overnight_recovery_but_excludes_unrelated_dates():
    from govbridge.replanning import rank_alternatives

    constraints, position, legs = setup_journey()
    later = legs[0].model_copy(
        update={
            "departure": position.available_from + timedelta(days=2),
            "arrival": position.available_from + timedelta(days=2, hours=7),
        }
    )
    assert rank_alternatives(constraints, position, (later,)) == ()


def test_revised_plan_changes_when_selected_fare_changes():
    from govbridge.replanning import propose_replan

    constraints, position, legs = setup_journey()
    plan = coordinate(
        CitizenIntent(goal="Synthetic trip", domain="travel", constraints=constraints)
    ).plan
    changed = legs[0].model_copy(
        update={"fare": legs[0].fare.model_copy(update={"amount_minor": 80000})}
    )
    first = propose_replan(plan, "ksrtc_search_routes", (), position, (legs[0],))
    second = propose_replan(plan, "ksrtc_search_routes", (), position, (changed,))
    assert first.plan != second.plan


def test_unavailable_provider_excluded_from_alternatives_and_pending_graph():
    from govbridge.replanning import propose_replan, rank_alternatives

    constraints, position, legs = setup_journey()
    plan = coordinate(
        CitizenIntent(goal="Synthetic trip", domain="travel", constraints=constraints)
    ).plan
    routes = rank_alternatives(constraints, position, legs, excluded_provider="ksrtc")
    assert len(routes) == 1
    revised = propose_replan(
        plan, "ksrtc_search_routes", (), position, legs, excluded_provider="ksrtc"
    )
    assert all(
        step.operation is None or step.operation.provider != "ksrtc"
        for step in revised.plan.steps
    )
    with pytest.raises(ValueError):
        propose_replan(
            plan,
            "tnstc_setc_search_routes",
            (),
            position,
            legs,
            excluded_provider="ksrtc",
        )


def test_assisted_connection_searches_can_be_approved_independently_before_validation():
    from govbridge.replanning import propose_replan

    constraints, position, legs = setup_journey()
    plan = coordinate(
        CitizenIntent(goal="Synthetic trip", domain="travel", constraints=constraints)
    ).plan
    proposal = propose_replan(
        plan, "ksrtc_search_routes", (), position, legs, alternative_index=2
    )
    leg_steps = [
        s
        for s in proposal.plan.steps
        if any(
            leg.service.service_id in s.reason
            for leg in proposal.alternative.itinerary.legs
        )
    ]
    assert len(leg_steps) == 2
    assert all(s.dependencies == () for s in leg_steps)
    validation = next(s for s in proposal.plan.steps if s.id == "validate")
    assert set(validation.dependencies) >= {s.id for s in leg_steps}


def test_recovery_catalogue_provides_later_service_after_missed_mysuru_transfer():
    from govbridge.replanning import RecoveryPosition, rank_alternatives, recovery_legs

    constraints, _, _ = setup_journey()
    position = RecoveryPosition(
        location="mys", available_from="2030-01-02T01:00:00+05:30"
    )
    routes = rank_alternatives(constraints, position, recovery_legs())
    assert len(routes) == 1
    assert routes[0].itinerary.legs[0].service.service_id == "mock-recovery-mys-ooty"
