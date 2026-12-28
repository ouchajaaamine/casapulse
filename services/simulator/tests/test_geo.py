from pathlib import Path

import pytest

from simulator.geo import Route, bearing_deg, haversine_m, load_routes

LINES_FILE = Path(__file__).resolve().parent.parent / "data" / "lines.geojson"


def straight_route():
    # ~222 m going north, with a stop placed 10 m east of the middle point
    coords = [(0.0, 0.0), (0.0, 0.001), (0.0, 0.001), (0.0, 0.002)]
    return Route("X", 0, "tram", coords, [{"name": "mid", "lon": 0.00009, "lat": 0.001}])


def test_haversine_one_thousandth_of_degree():
    assert haversine_m((0, 0), (0, 0.001)) == pytest.approx(111.19, rel=1e-3)


def test_bearing():
    assert bearing_deg((0, 0), (0, 1)) == pytest.approx(0.0)
    assert bearing_deg((0, 0), (1, 0)) == pytest.approx(90.0)


def test_duplicate_points_are_dropped():
    assert len(straight_route().coords) == 3


def test_point_at_ends_and_middle():
    r = straight_route()
    assert r.point_at(0)[:2] == (0.0, 0.0)
    assert r.point_at(r.length_m)[:2] == pytest.approx((0.0, 0.002))
    lon, lat, heading = r.point_at(r.length_m / 2)
    assert lat == pytest.approx(0.001)
    assert heading == pytest.approx(0.0)


def test_point_at_is_clamped():
    r = straight_route()
    assert r.point_at(-50)[:2] == r.point_at(0)[:2]
    assert r.point_at(r.length_m + 50)[:2] == r.point_at(r.length_m)[:2]


def test_offset_stop_is_projected_on_the_line():
    r = straight_route()
    assert r.stops[0].distance_m == pytest.approx(r.length_m / 2, abs=0.5)


def test_real_lines_file():
    routes = load_routes(LINES_FILE)
    assert len(routes) == 12
    assert {r.line for r in routes} == {"T1", "T2", "T3", "T4", "BW1", "BW2"}
    for r in routes:
        assert r.length_m > 10_000
        assert r.stops, r.line
        distances = [s.distance_m for s in r.stops]
        assert distances == sorted(distances)
        assert 0 <= distances[0] and distances[-1] <= r.length_m
