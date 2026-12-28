import json
from datetime import datetime, timezone

import pytest


def make_message(**overrides):
    msg = {
        "schema_version": 1, "vehicle_id": "T1-03", "line": "T1", "direction": 0,
        "lat": 33.589112, "lon": -7.611403, "speed_kmh": 24.6, "heading": 87.2,
        "state": "MOVING", "next_stop": "Ennassim", "ts": "2026-12-28T15:04:05Z",
    }
    msg.update(overrides)
    return json.dumps(msg).encode()


class FakeKafkaMessage:
    def __init__(self, value, key=b"T1-03", error=None):
        self._value, self._key, self._error = value, key, error

    def value(self):
        return self._value

    def key(self):
        return self._key

    def error(self):
        return self._error


@pytest.fixture
def ts():
    return datetime(2026, 12, 28, 15, 4, 5, tzinfo=timezone.utc)
