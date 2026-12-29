from conftest import FakeKafkaMessage, make_message
from ingestion.archive import ParquetBuffer
from ingestion.main import Ingestor


class Recorder:
    """Records the order of calls across the fake consumer, store and archive."""

    def __init__(self):
        self.calls = []


class FakeConsumer:
    def __init__(self, rec):
        self.rec = rec

    def commit(self, asynchronous=True):
        self.rec.calls.append("commit")


class FakeStore:
    def __init__(self, rec):
        self.rec = rec

    def upsert(self, positions):
        self.rec.calls.append(f"upsert:{len(positions)}")
        return len(positions)


class FakeArchive:
    def __init__(self, rec):
        self.rec = rec

    def write(self, positions):
        self.rec.calls.append(f"archive:{len(positions)}")
        return ["key"]


def make_ingestor(max_rows=1000):
    rec = Recorder()
    ing = Ingestor(FakeConsumer(rec), FakeStore(rec), FakeArchive(rec), ParquetBuffer(max_rows, 300))
    return ing, rec


def test_valid_messages_are_upserted_and_buffered():
    ing, rec = make_ingestor()
    ing.handle([FakeKafkaMessage(make_message()), FakeKafkaMessage(make_message(vehicle_id="T2-01"))])
    assert rec.calls == ["upsert:2"]
    assert len(ing.buffer.rows) == 2


def test_invalid_message_is_counted_not_fatal():
    ing, rec = make_ingestor()
    ing.handle([FakeKafkaMessage(b"garbage"), FakeKafkaMessage(make_message())])
    assert ing.stats == {"received": 2, "invalid": 1, "upserted": 1, "archived": 0}


def test_offsets_committed_only_after_archive():
    ing, rec = make_ingestor(max_rows=2)
    ing.handle([FakeKafkaMessage(make_message()), FakeKafkaMessage(make_message(vehicle_id="T2-01"))])
    assert rec.calls == ["upsert:2", "archive:2", "commit"]
    assert ing.buffer.rows == []


def test_revoke_flushes_the_buffer():
    ing, rec = make_ingestor()
    ing.handle([FakeKafkaMessage(make_message())])
    ing.on_revoke(None, [])
    assert rec.calls == ["upsert:1", "archive:1", "commit"]


def test_metrics_follow_the_stats():
    from prometheus_client import REGISTRY

    def value(name, labels=None):
        return REGISTRY.get_sample_value(name, labels or {}) or 0

    ok, bad, up = value("casapulse_ingestion_messages_total", {"result": "ok"}), \
        value("casapulse_ingestion_messages_total", {"result": "invalid"}), value("casapulse_ingestion_upserted_total")
    ing, _ = make_ingestor()
    ing.handle([FakeKafkaMessage(b"garbage"), FakeKafkaMessage(make_message())])
    assert value("casapulse_ingestion_messages_total", {"result": "ok"}) == ok + 1
    assert value("casapulse_ingestion_messages_total", {"result": "invalid"}) == bad + 1
    assert value("casapulse_ingestion_upserted_total") == up + 1
    assert value("casapulse_ingestion_last_message_timestamp_seconds") > 0


def test_lag_per_partition():
    from prometheus_client import REGISTRY
    from ingestion.metrics import update_lag

    class TP:
        def __init__(self, partition, offset=0):
            self.partition, self.offset = partition, offset

    class Consumer:
        def assignment(self):
            return [TP(0), TP(1)]

        def get_watermark_offsets(self, tp, timeout, cached):
            return (0, 100)

        def position(self, tps):
            return [TP(tps[0].partition, 70 if tps[0].partition == 0 else -1001)]

    update_lag(Consumer())
    assert REGISTRY.get_sample_value("casapulse_ingestion_consumer_lag", {"partition": "0"}) == 30
    assert REGISTRY.get_sample_value("casapulse_ingestion_consumer_lag", {"partition": "1"}) == 100
