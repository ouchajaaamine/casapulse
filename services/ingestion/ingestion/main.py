import logging
import os
import signal
import time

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
            except InvalidMessage as e:
                self.stats["invalid"] += 1
                log.warning("invalid message skipped (key=%s): %s", m.key(), e)
        if batch:
            self.stats["upserted"] += self.store.upsert(batch)
            self.buffer.add(batch)
        if self.buffer.should_flush():
            self.flush()

    def flush(self):
        rows = self.buffer.drain()
        if rows:
            keys = self.archive.write(rows)
            self.stats["archived"] += len(rows)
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

    store.connect()
    consumer.subscribe([topic], on_revoke=ingestor.on_revoke)
    log.info("started: topic=%s", topic)

    last_report = time.monotonic()
    try:
        while not stopping:
            ingestor.handle(consumer.consume(num_messages=500, timeout=1.0))
            if time.monotonic() - last_report >= 60:
                log.info("stats %s", ingestor.stats)
                last_report = time.monotonic()
        log.info("stopping, flushing buffer")
        ingestor.flush()
    finally:
        consumer.close()
        store.close()
        log.info("done %s", ingestor.stats)


if __name__ == "__main__":
    main()
