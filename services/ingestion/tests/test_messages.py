from datetime import timezone

import pytest

from conftest import make_message, make_message_v2
from ingestion.messages import InvalidMessage, parse


def test_valid_simulator_message():
    p = parse(make_message())
    assert p.vehicle_id == "T1-03"
    assert p.direction == 0
    assert p.ts.tzinfo is not None and p.ts.astimezone(timezone.utc).hour == 15


@pytest.mark.parametrize("raw, reason", [
    (b"not json", "not json"),
    (b"[1, 2]", "not an object"),
    (make_message(schema_version=3), "schema_version"),
    (make_message_v2(to_next_stop_m=-1), "track position"),
    (make_message(schema_version=2), "bad field"),
    (make_message(lat="abc"), "bad field"),
    (make_message(vehicle_id=""), "empty vehicle_id"),
    (make_message(ts="2026-12-28T15:04:05"), "timezone"),
    (make_message(lat=48.85, lon=2.35), "outside Casablanca"),
    (make_message(speed_kmh=-3), "out of range"),
])
def test_invalid_messages_are_rejected(raw, reason):
    with pytest.raises(InvalidMessage, match=reason):
        parse(raw)


def test_missing_field():
    import json
    d = json.loads(make_message())
    del d["lon"]
    with pytest.raises(InvalidMessage, match="bad field"):
        parse(json.dumps(d).encode())


def test_v1_has_no_track_position():
    p = parse(make_message())
    assert p.distance_m is None and p.next_stop_index is None and p.to_next_stop_m is None


def test_v2_keeps_the_track_position():
    p = parse(make_message_v2())
    assert (p.distance_m, p.next_stop_index, p.to_next_stop_m) == (3450.2, 7, 320.5)
