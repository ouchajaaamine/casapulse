import logging
import os
import signal
import time

from prometheus_client import start_http_server

from . import metrics
from .archive import ParquetBuffer, S3Archive
from .db import PositionStore
from .messages import InvalidMessage, parse

log = logging.getLogger("ingestion")


class Ingestor:
    def __init__(self, consumer, store, archive, buffer):
        self.consumer = consumer
        self.store = store
        self.archive = archive
        self.buffer = buffer
        self.stats = {"received": 0, "invalid": 0, "upserted": 0, "archived": 0}

    def handle(self, messages):
        batch = []
        for m in messages:
            if m.error():
                log.warning("kafka error: %s", m.error())
                continue
            self.stats["received"] += 1
            try:
                batch.append(parse(m.value()))
                metrics.MESSAGES.labels("ok").inc()
            except InvalidMessage as e:
                self.stats["invalid"] += 1
                metrics.MESSAGES.labels("invalid").inc()
                log.warning("invalid message skipped (key=%s): %s", m.key(), e)
        if batch:
            with metrics.UPSERT_SECONDS.time():
                n = self.store.upsert(batch)
            self.stats["upserted"] += n
            metrics.UPSERTED.inc(n)
            metrics.LAST_MESSAGE.set_to_current_time()
            self.buffer.add(batch)
        if self.buffer.should_flush():
            self.flush()

    def flush(self):
        rows = self.buffer.drain()
        if rows:
            with metrics.ARCHIVE_SECONDS.time():
                keys = self.archive.write(rows)
            self.stats["archived"] += len(rows)
            metrics.ARCHIVED.inc(len(rows))
            log.info("archived %d rows to %s", len(rows), ", ".join(keys))
        # offsets are committed only once the rows are safe in S3 (at-least-once)
        try:
            self.consumer.commit(asynchronous=False)
        except Exception as e:  # nothing consumed yet
            log.debug("commit skipped: %s", e)

    def on_revoke(self, _consumer, _partitions):
        self.flush()


def main():
    from confluent_kafka import Consumer

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    topic = os.environ.get("TOPIC", "gps.positions")
    consumer = Consumer({
        "bootstrap.servers": os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092"),
        "group.id": os.environ.get("GROUP_ID", "ingestion"),
        "client.id": "ingestion",
        "enable.auto.commit": False,
        "auto.offset.reset": "earliest",
    })
    store = PositionStore(os.environ["DATABASE_URL"])
    archive = S3Archive(os.environ["S3_BUCKET"], os.environ.get("S3_PREFIX", "history"))
    buffer = ParquetBuffer(int(os.environ.get("FLUSH_ROWS", "10000")), float(os.environ.get("FLUSH_SECONDS", "300")))
    ingestor = Ingestor(consumer, store, archive, buffer)

    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    start_http_server(int(os.environ.get("METRICS_PORT", "9100")))
    store.connect()
    consumer.subscribe([topic], on_revoke=ingestor.on_revoke)
    log.info("started: topic=%s", topic)

    last_report = last_stats = time.monotonic()
    try:
        while not stopping:
            ingestor.handle(consumer.consume(num_messages=500, timeout=1.0))
            if time.monotonic() - last_report >= 30:
                try:
                    metrics.update_lag(consumer)
                except Exception as e:  # never stop ingesting because of a metric
                    log.warning("lag not measured: %s", e)
                last_report = time.monotonic()
            if time.monotonic() - last_stats >= 60:
                log.info("stats %s", ingestor.stats)
                last_stats = time.monotonic()
        log.info("stopping, flushing buffer")
        ingestor.flush()
    finally:
        consumer.close()
        store.close()
        log.info("done %s", ingestor.stats)


if __name__ == "__main__":
    main()
