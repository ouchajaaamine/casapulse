import io
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pyarrow.parquet as pq

from conftest import make_message, make_message_v2
from ingestion.archive import ParquetBuffer, S3Archive, to_parquet_bytes
from ingestion.messages import parse


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class FakeS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[(Bucket, Key)] = Body


def test_buffer_flushes_on_row_count():
    buf = ParquetBuffer(max_rows=3, max_age_s=300, clock=FakeClock())
    p = parse(make_message())
    buf.add([p, p])
    assert not buf.should_flush()
    buf.add([p])
    assert buf.should_flush()


def test_buffer_flushes_on_age_and_drain_resets():
    clock = FakeClock()
    buf = ParquetBuffer(max_rows=1000, max_age_s=300, clock=clock)
    buf.add([parse(make_message())])
    clock.t = 299
    assert not buf.should_flush()
    clock.t = 300
    assert buf.should_flush()
    assert len(buf.drain()) == 1
    assert not buf.should_flush()


def test_parquet_round_trip():
    p = parse(make_message())
    table = pq.read_table(io.BytesIO(to_parquet_bytes([p, replace(p, vehicle_id="BW1-02")])))
    assert table.num_rows == 2
    row = table.to_pylist()[0]
    assert row["vehicle_id"] == "T1-03"
    assert row["ts"] == p.ts
    assert str(table.schema.field("ts").type) == "timestamp[ms, tz=UTC]"


def test_archive_writes_one_object_per_hour():
    p = parse(make_message())
    later = replace(p, ts=p.ts + timedelta(hours=1))
    s3 = FakeS3()
    keys = S3Archive("bucket", client=s3).write([p, later], now=datetime(2026, 12, 28, 16, 10, tzinfo=timezone.utc))
    assert len(keys) == 2
    assert keys[0].startswith("history/date=2026-12-28/hour=15/part-20261228T161000-")
    assert keys[1].startswith("history/date=2026-12-28/hour=16/")
    assert all(k.endswith(".parquet") for k in keys)
    assert len(s3.objects) == 2


def test_parquet_mixes_v1_and_v2_rows():
    table = pq.read_table(io.BytesIO(to_parquet_bytes([parse(make_message()), parse(make_message_v2())])))
    rows = table.to_pylist()
    assert rows[0]["to_next_stop_m"] is None
    assert rows[1]["next_stop_index"] == 7 and abs(rows[1]["to_next_stop_m"] - 320.5) < 0.01
