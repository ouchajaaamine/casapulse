import io
import time
import uuid
from dataclasses import asdict
from datetime import datetime, timezone

import pyarrow as pa
import pyarrow.parquet as pq

PARQUET_SCHEMA = pa.schema([
    ("vehicle_id", pa.string()),
    ("line", pa.string()),
    ("direction", pa.int8()),
    ("lat", pa.float64()),
    ("lon", pa.float64()),
    ("speed_kmh", pa.float32()),
    ("heading", pa.float32()),
    ("state", pa.string()),
    ("next_stop", pa.string()),
    ("ts", pa.timestamp("ms", tz="UTC")),
    ("distance_m", pa.float32()),
    ("next_stop_index", pa.int16()),
    ("to_next_stop_m", pa.float32()),
])


class ParquetBuffer:
    """Collects positions until there are enough rows or the oldest one is too old."""

    def __init__(self, max_rows, max_age_s, clock=time.monotonic):
        self.max_rows = max_rows
        self.max_age_s = max_age_s
        self.clock = clock
        self.rows = []
        self.started = None

    def add(self, positions):
        if positions and not self.rows:
            self.started = self.clock()
        self.rows.extend(positions)

    def should_flush(self):
        if not self.rows:
            return False
        return len(self.rows) >= self.max_rows or self.clock() - self.started >= self.max_age_s

    def drain(self):
        rows, self.rows, self.started = self.rows, [], None
        return rows


def to_parquet_bytes(positions):
    table = pa.Table.from_pylist([asdict(p) for p in positions], schema=PARQUET_SCHEMA)
    buf = io.BytesIO()
    pq.write_table(table, buf, compression="zstd")
    return buf.getvalue()


def group_by_hour(positions):
    groups = {}
    for p in positions:
        ts = p.ts.astimezone(timezone.utc)
        groups.setdefault((ts.strftime("%Y-%m-%d"), ts.strftime("%H")), []).append(p)
    return groups


class S3Archive:
    def __init__(self, bucket, prefix="history", client=None):
        if client is None:
            import boto3
            client = boto3.client("s3")
        self.s3 = client
        self.bucket = bucket
        self.prefix = prefix.strip("/")

    def write(self, positions, now=None):
        now = now or datetime.now(timezone.utc)
        keys = []
        for (date, hour), group in sorted(group_by_hour(positions).items()):
            key = f"{self.prefix}/date={date}/hour={hour}/part-{now:%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}.parquet"
            self.s3.put_object(Bucket=self.bucket, Key=key, Body=to_parquet_bytes(group),
                               ContentType="application/vnd.apache.parquet")
            keys.append(key)
        return keys
