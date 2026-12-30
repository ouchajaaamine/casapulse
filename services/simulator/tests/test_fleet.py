import random
from datetime import datetime, timezone
from pathlib import Path

import pytest

from simulator.fleet import HEADWAY_MIN, State, Vehicle, build_fleet, round_trip_s, vehicles_for_headway
from simulator.geo import Route, load_routes

LINES_FILE = Path(__file__).resolve().parent.parent / "data" / "lines.geojson"


def km_route(direction):
    # ~1 km straight track with one stop in the middle
    coords = [(0.0, 0.0), (0.0, 0.009)]
    if direction:
        coords.reverse()
    mid = 0.0045
    return Route("X", direction, "tram", coords, [{"name": "mid", "lon": 0.0, "lat": mid}])


def vehicle(distance=0.0):
    v = Vehicle("X-01", km_route(0), km_route(1), distance, random.Random(1))
    v.speed_mps = 10.0
    return v


def test_moves_forward():
    v = vehicle()
    v.step(10)
    assert v.state is State.MOVING
    assert v.distance_m == pytest.approx(100)


def test_stops_at_the_stop_then_leaves():
    v = vehicle()
    stop = v.route.stops[0].distance_m
    v.step(stop / 10 + 1)
    assert v.state is State.DWELLING
    assert v.distance_m == pytest.approx(stop)
    assert 19 <= v.wait_s <= 30
    v.step(31)
    assert v.state is State.MOVING
    assert v.distance_m > stop


def test_turns_back_at_the_terminus():
    v = vehicle(distance=995)
    first_route = v.route
    v.step(5)
    assert v.state is State.LAYOVER
    v.step(125)
    assert v.state is State.MOVING
    assert v.route is not first_route
    assert v.route.direction == 1


def test_message_fields():
    msg = vehicle().to_message(datetime(2026, 12, 28, 15, 4, 5, tzinfo=timezone.utc))
    assert msg["ts"] == "2026-12-28T15:04:05Z"
    assert msg["vehicle_id"] == "X-01"
    assert msg["state"] == "MOVING"
    assert set(msg) == {"schema_version", "vehicle_id", "line", "direction", "lat", "lon",
                        "speed_kmh", "heading", "state", "next_stop", "ts",
                        "distance_m", "next_stop_index", "to_next_stop_m"}


def test_same_seed_same_simulation():
    routes = load_routes(LINES_FILE)
    a, b = build_fleet(routes, 5, seed=42), build_fleet(routes, 5, seed=42)
    for _ in range(100):
        for va, vb in zip(a, b):
            va.step(5)
            vb.step(5)
    assert [v.distance_m for v in a] == [v.distance_m for v in b]


def test_real_fleet_runs_for_two_hours():
    routes = load_routes(LINES_FILE)
    fleet = build_fleet(routes, 5, seed=7)
    assert len(fleet) == 30
    assert len({v.vehicle_id for v in fleet}) == 30
    now = datetime.now(timezone.utc)
    for _ in range(2 * 3600 // 5):
        for v in fleet:
            v.step(5)
            assert 0 <= v.distance_m <= v.route.length_m + 1e-6
            msg = v.to_message(now)
            assert 33.45 < msg["lat"] < 33.70 and -7.80 < msg["lon"] < -7.40


def test_fleet_size_follows_real_headways():
    routes = load_routes(LINES_FILE)
    fleet = build_fleet(routes, seed=3)
    per_line = {}
    for v in fleet:
        per_line[v.route.line] = per_line.get(v.route.line, 0) + 1
    t1 = [r for r in routes if r.line == "T1"]
    # T1: one end to the other takes about 73 min in real life (19 km/h commercial speed)
    assert 65 * 60 < round_trip_s(t1) / 2 < 80 * 60
    assert per_line["T1"] == vehicles_for_headway(t1, HEADWAY_MIN["T1"])
    assert 25 <= per_line["T1"] <= 35
    assert per_line["T1"] > per_line["T2"] > per_line["T3"]
    # Casablanca runs 40 articulated buses on the busway
    assert per_line["BW1"] + per_line["BW2"] <= 40
    assert len({v.vehicle_id for v in fleet}) == len(fleet)


def test_fixed_count_still_works():
    assert len(build_fleet(load_routes(LINES_FILE), 5, seed=1)) == 30
