import json
from datetime import datetime, timezone
from pathlib import Path

from simulator.fleet import build_fleet
from simulator.geo import load_routes
from simulator.main import publish_tick

LINES_FILE = Path(__file__).resolve().parent.parent / "data" / "lines.geojson"


class FakeProducer:
    def __init__(self):
        self.sent = []
        self.polls = 0

    def produce(self, topic, key, value, on_delivery=None):
        self.sent.append((topic, key, json.loads(value)))

    def poll(self, timeout):
        self.polls += 1


def test_one_tick_sends_one_message_per_vehicle():
    fleet = build_fleet(load_routes(LINES_FILE), 5, seed=1)
    producer = FakeProducer()
    now = datetime(2026, 12, 28, 15, 0, 0, tzinfo=timezone.utc)

    publish_tick(fleet, producer, "gps.positions", 5, now)

    assert len(producer.sent) == 30
    assert producer.polls == 1
    topic, key, msg = producer.sent[0]
    assert topic == "gps.positions"
    assert key == msg["vehicle_id"]
    assert msg["ts"] == "2026-12-28T15:00:00Z"


def test_tick_updates_metrics():
    from prometheus_client import REGISTRY
    fleet = build_fleet(load_routes(LINES_FILE), 2, seed=3)
    before = REGISTRY.get_sample_value("casapulse_simulator_messages_total", {"line": "T1"}) or 0
    publish_tick(fleet, FakeProducer(), "gps.positions", 5, datetime(2026, 12, 29, tzinfo=timezone.utc))
    assert REGISTRY.get_sample_value("casapulse_simulator_messages_total", {"line": "T1"}) == before + 2
    total = sum(REGISTRY.get_sample_value("casapulse_simulator_vehicles", {"line": "T1", "state": st}) or 0
                for st in ("MOVING", "DWELLING", "LAYOVER"))
    assert total == 2
