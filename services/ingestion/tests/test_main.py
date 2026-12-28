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
