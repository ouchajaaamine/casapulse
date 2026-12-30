import json
from collections import Counter
import logging
import os
import signal
import time
from datetime import datetime, timezone
from pathlib import Path

from confluent_kafka import Producer

from prometheus_client import start_http_server

from .fleet import build_fleet
from . import metrics
from .geo import load_routes

log = logging.getLogger("simulator")
DEFAULT_LINES = Path(__file__).resolve().parent.parent / "data" / "lines.geojson"


def publish_tick(fleet, producer, topic, tick_s, now, on_delivery=None):
    states = Counter()
    for v in fleet:
        v.step(tick_s, now)
        producer.produce(topic, key=v.vehicle_id, value=json.dumps(v.to_message(now)), on_delivery=on_delivery)
        metrics.MESSAGES.labels(v.route.line).inc()
        states[(v.route.line, v.state.value)] += 1
    producer.poll(0)
    moving = {}
    for v in fleet:
        if v.state.value == "MOVING" and not v.held:
            moving.setdefault(v.route.line, []).append(v.speed_mps * 3.6)
    for line, speeds in moving.items():
        metrics.SPEED.labels(line).set(sum(speeds) / len(speeds))
    metrics.VEHICLES.clear()
    for (line, state), n in states.items():
        metrics.VEHICLES.labels(line, state).set(n)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    bootstrap = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
    topic = os.environ.get("TOPIC", "gps.positions")
    # unset: each line gets enough vehicles for its real headway
    per_line = int(os.environ["VEHICLES_PER_LINE"]) if os.environ.get("VEHICLES_PER_LINE") else None
    tick_s = float(os.environ.get("TICK_SECONDS", "5"))
    seed = os.environ.get("SEED")
    lines_file = os.environ.get("LINES_FILE", str(DEFAULT_LINES))

    fleet = build_fleet(load_routes(lines_file), per_line, int(seed) if seed else None)
    producer = Producer({
        "bootstrap.servers": bootstrap,
        "client.id": "simulator",
        "acks": "all",
        "enable.idempotence": True,
        "linger.ms": 50,
        "compression.type": "zstd",
    })

    errors = 0

    def on_delivery(err, _msg):
        nonlocal errors
        if err:
            errors += 1
            metrics.DELIVERY_ERRORS.inc()
            log.warning("delivery failed: %s", err)

    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    start_http_server(int(os.environ.get("METRICS_PORT", "9100")))
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    per_line = Counter(v.route.line for v in fleet)
    log.info("started: %d vehicles (%s), topic=%s, bootstrap=%s", len(fleet),
             ", ".join(f"{k} {n}" for k, n in sorted(per_line.items())), topic, bootstrap)
    next_tick = time.monotonic()
    ticks = 0
    while not stopping:
        publish_tick(fleet, producer, topic, tick_s, datetime.now(timezone.utc), on_delivery)
        ticks += 1
        if ticks % 12 == 0:
            log.info("sent=%d delivery_errors=%d", ticks * len(fleet), errors)
        next_tick += tick_s
        time.sleep(max(0.0, next_tick - time.monotonic()))

    log.info("stopping, flushing pending messages")
    log.info("done, unsent=%d", producer.flush(10))


if __name__ == "__main__":
    main()
