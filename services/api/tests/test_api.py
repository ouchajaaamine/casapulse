import time
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from api.hub import Hub
from api.main import create_app
from api.store import to_vehicle


def vehicle(vid, ts, lat=33.59):
    return {"id": vid, "line": vid.split("-")[0], "direction": 0, "lat": lat, "lon": -7.6,
            "speed_kmh": 20.0, "heading": 90.0, "state": "MOVING", "next_stop": "Place", "ts": ts}


class FakeStore:
    def __init__(self, vehicles):
        self.vehicles = vehicles

    async def open(self):
        pass

    async def close(self):
        pass

    async def latest(self):
        return list(self.vehicles)


def wait_for(client, n):
    for _ in range(200):
        if len(client.get("/api/vehicles").json()) == n:
            return
        time.sleep(0.01)
    raise AssertionError("hub never caught up")


def test_to_vehicle_rounds_and_serializes():
    row = {"vehicle_id": "T1-01", "line": "T1", "direction": 1, "lat": 33.1234567, "lon": -7.6543219,
           "speed_kmh": 21.26, "heading": 181.04, "state": "MOVING", "next_stop": "X",
           "ts": datetime(2026, 12, 28, 16, 0, tzinfo=timezone.utc)}
    v = to_vehicle(row)
    assert v["id"] == "T1-01"
    assert (v["lat"], v["lon"], v["speed_kmh"], v["heading"]) == (33.123457, -7.654322, 21.3, 181.0)
    assert v["ts"] == "2026-12-28T16:00:00+00:00"


def test_apply_reports_only_changes():
    hub = Hub(FakeStore([]))
    changed, removed = hub.apply([vehicle("T1-01", "a"), vehicle("T2-01", "a")])
    assert len(changed) == 2 and removed == []

    changed, removed = hub.apply([vehicle("T1-01", "a"), vehicle("T2-01", "b")])
    assert [v["id"] for v in changed] == ["T2-01"] and removed == []

    changed, removed = hub.apply([vehicle("T2-01", "b")])
    assert changed == [] and removed == ["T1-01"]


def test_slow_client_does_not_block_others():
    hub = Hub(FakeStore([]))
    slow, fast = hub.subscribe(), hub.subscribe()
    for i in range(25):
        hub.broadcast({"n": i})
        fast.get_nowait()
    assert slow.qsize() == 20 and fast.qsize() == 0


def test_rest_and_health():
    store = FakeStore([vehicle("T1-01", "a"), vehicle("BW1-01", "a")])
    with TestClient(create_app(store, interval=0.01)) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        wait_for(client, 2)
        assert client.get("/readyz").status_code == 200
        assert [v["id"] for v in client.get("/api/vehicles").json()] == ["BW1-01", "T1-01"]


def test_readyz_fails_when_database_is_down():
    class Broken(FakeStore):
        async def latest(self):
            raise ConnectionError("db down")

    with TestClient(create_app(Broken([]), interval=0.01)) as client:
        time.sleep(0.05)
        assert client.get("/readyz").status_code == 503


def test_websocket_snapshot_then_updates():
    store = FakeStore([vehicle("T1-01", "a")])
    with TestClient(create_app(store, interval=0.01)) as client:
        wait_for(client, 1)
        with client.websocket_connect("/ws/vehicles") as ws:
            first = ws.receive_json()
            assert first["type"] == "snapshot"
            assert [v["id"] for v in first["vehicles"]] == ["T1-01"]

            store.vehicles = [vehicle("T1-01", "b", lat=33.6)]
            update = ws.receive_json()
            assert update["type"] == "update"
            assert update["vehicles"][0]["lat"] == 33.6


def test_metrics_endpoint():
    store = FakeStore([vehicle("T1-01", "2026-12-29T10:00:00+00:00")])
    with TestClient(create_app(store, interval=0.01)) as client:
        wait_for(client, 1)
        client.get("/api/vehicles")
        text = client.get("/metrics/").text
        assert 'casapulse_api_http_requests_total{route="/api/vehicles",status="200"}' in text
        assert "casapulse_api_vehicles 1.0" in text
        assert "casapulse_api_data_age_seconds" in text
