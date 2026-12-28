from dataclasses import replace
from datetime import timedelta

from conftest import make_message
from ingestion.db import UPSERT, latest_per_vehicle, to_row
from ingestion.messages import parse


def test_keeps_only_the_newest_position_per_vehicle():
    a = parse(make_message())
    newer = replace(a, ts=a.ts + timedelta(seconds=5), lat=33.6)
    other = replace(a, vehicle_id="T2-01")
    result = latest_per_vehicle([newer, a, other])
    assert {p.vehicle_id: p.lat for p in result} == {"T1-03": 33.6, "T2-01": a.lat}


def test_row_puts_lon_before_lat_for_st_makepoint():
    p = parse(make_message())
    row = to_row(p)
    assert row[3:5] == (p.lon, p.lat)
    assert len(row) == UPSERT.count("%s")


def test_upsert_ignores_older_positions():
    assert "WHERE EXCLUDED.ts > vehicle_positions.ts" in UPSERT
