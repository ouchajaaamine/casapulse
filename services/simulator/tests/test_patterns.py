import random
from datetime import datetime, timezone
from statistics import mean

import pytest

from simulator import patterns
from simulator.fleet import State, Vehicle
from simulator.geo import Route

MONDAY_8 = datetime(2026, 12, 28, 8, 0, tzinfo=timezone.utc)
MONDAY_14 = datetime(2026, 12, 28, 14, 0, tzinfo=timezone.utc)
SATURDAY_8 = datetime(2026, 12, 26, 8, 0, tzinfo=timezone.utc)
MONDAY_23 = datetime(2026, 12, 28, 23, 0, tzinfo=timezone.utc)


def route(stop_name, mode="tram", direction=0):
    coords = [(0.0, 0.0), (0.0, 0.009)]
    if direction:
        coords.reverse()
    return Route("X", direction, mode, coords, [{"name": stop_name, "lon": 0.0, "lat": 0.0045}])


def test_peak_is_slower_and_buses_suffer_more():
    assert patterns.speed_factor("tram", MONDAY_8) < patterns.speed_factor("tram", MONDAY_14) == 1.0
    assert patterns.speed_factor("bus", MONDAY_8) < patterns.speed_factor("tram", MONDAY_8)


def test_weekend_peak_is_milder_and_night_is_faster():
    assert patterns.speed_factor("tram", MONDAY_8) < patterns.speed_factor("tram", SATURDAY_8) < 1.0
    assert patterns.speed_factor("tram", MONDAY_23) > 1.0


def test_busy_stops_hold_longer():
    base = 25
    assert patterns.dwell_s("Some stop", MONDAY_14, base) == base
    assert patterns.dwell_s("Anoual", MONDAY_14, base) > patterns.dwell_s("Ain Diab Plage", MONDAY_14, base) > base
    assert patterns.dwell_s("Casa Voyageurs", MONDAY_14, base) > base
    assert patterns.dwell_s("Anoual", MONDAY_8, base) == pytest.approx(patterns.dwell_s("Anoual", MONDAY_14, base) * 1.4)


def test_vehicle_dwells_longer_at_a_busy_stop_in_the_peak():
    waits = {}
    for name, now in (("Quiet", MONDAY_14), ("Anoual", MONDAY_8)):
        v = Vehicle("X-01", route(name), route(name, direction=1), 0.0, random.Random(3))
        v.speed_mps = 10.0
        while v.state is not State.DWELLING:
            v.step(1, now)
        waits[name] = v.wait_s
    assert waits["Anoual"] > waits["Quiet"] + 30


def test_peak_speeds_are_lower_on_average():
    def avg_speed(now):
        v = Vehicle("X-01", route("A"), route("A", direction=1), 0.0, random.Random(5))
        speeds = []
        for _ in range(300):
            v._pick_speed(now)
            speeds.append(v.speed_mps)
        return mean(speeds)
    assert avg_speed(MONDAY_8) < 0.85 * avg_speed(MONDAY_14)


def test_unplanned_hold_stops_the_vehicle_between_stops():
    v = Vehicle("X-01", route("A"), route("A", direction=1), 0.0, random.Random(1))
    v.speed_mps = 10.0
    v.hold_at_m, v.hold_s = 100.0, 30.0
    v.step(12, MONDAY_14)
    assert v.state is State.MOVING and v.held
    msg = v.to_message(MONDAY_14)
    assert msg["speed_kmh"] == 0.0 and msg["state"] == "MOVING"
    v.step(30, MONDAY_14)
    assert not v.held and v.distance_m > 100


def test_message_v2_tells_where_the_next_stop_is():
    v = Vehicle("X-01", route("A"), route("A", direction=1), 100.0, random.Random(1))
    msg = v.to_message(MONDAY_14)
    assert msg["schema_version"] == 2
    assert msg["next_stop_index"] == 0
    stop = v.route.stops[0].distance_m
    assert msg["distance_m"] == pytest.approx(100.0)
    assert msg["to_next_stop_m"] == pytest.approx(stop - 100.0, abs=0.1)
