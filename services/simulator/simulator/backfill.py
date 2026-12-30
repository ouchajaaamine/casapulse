"""Generates past days of positions with the live simulator code and writes them to S3 as Parquet.

The live history only covers the hours the cluster was up; the model needs nights, peaks and weekends.
One file per hour with a fixed name, so running it again overwrites instead of duplicating.
"""
import argparse
import io
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from .fleet import build_fleet
from .geo import load_routes

log = logging.getLogger("backfill")
DEFAULT_LINES = Path(__file__).resolve().parent.parent / "data" / "lines.geojson"
TICK_S = 5
WARMUP_S = 3600

# same columns and types as services/ingestion/ingestion/archive.py
SCHEMA = pa.schema([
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
COLUMNS = SCHEMA.names


def simulate(fleet, start, seconds, tick_s=TICK_S):
    """Runs the fleet from start for seconds and returns the positions column by column."""
    cols = {c: [] for c in COLUMNS}
    t = start
    for _ in range(int(seconds // tick_s)):
        t += timedelta(seconds=tick_s)
        for v in fleet:
            v.step(tick_s, t)
            msg = v.to_message(t)
            msg["ts"] = t
            for c in COLUMNS:
                cols[c].append(msg[c])
    return cols


def to_parquet(cols):
    buf = io.BytesIO()
    pq.write_table(pa.table(cols, schema=SCHEMA), buf, compression="zstd")
    return buf.getvalue()


def hour_key(prefix, hour):
    return f"{prefix}/date={hour:%Y-%m-%d}/hour={hour:%H}/part-0.parquet"


def run(fleet, end, days, put, prefix="backfill"):
    """Simulates days before end, hour by hour; put(key, data) stores each file. Returns (files, rows)."""
    start = end - timedelta(days=days)
    # spread the vehicles first; the last warm-up tick is 5 s before start
    simulate(fleet, start - timedelta(seconds=WARMUP_S + TICK_S), WARMUP_S)
    files = rows = 0
    hour = start
    while hour < end:
        t0 = time.monotonic()
        cols = simulate(fleet, hour - timedelta(seconds=TICK_S), 3600)  # ticks land on hour:00:00 .. hour:59:55
        data = to_parquet(cols)
        key = hour_key(prefix, hour)
        put(key, data)
        n = len(cols["ts"])
        files, rows = files + 1, rows + n
        log.info("%s  %d rows  %.2f MB  %.1f s", key, n, len(data) / 1e6, time.monotonic() - t0)
        hour += timedelta(hours=1)
    return files, rows


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    p = argparse.ArgumentParser(description="simulate past days into S3")
    p.add_argument("--days", type=int, default=14)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--end", type=lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc), default=today,
                   help="first day not generated, UTC (default: today, so it never overlaps the live data)")
    p.add_argument("--prefix", default=os.environ.get("S3_PREFIX", "backfill"))
    args = p.parse_args()

    import boto3
    bucket = os.environ["S3_BUCKET"]
    s3 = boto3.client("s3")

    def put(key, data):
        s3.put_object(Bucket=bucket, Key=key, Body=data, ContentType="application/vnd.apache.parquet")

    fleet = build_fleet(load_routes(os.environ.get("LINES_FILE", str(DEFAULT_LINES))), seed=args.seed)
    log.info("backfill: %d days before %s, seed=%d, %d vehicles, s3://%s/%s/",
             args.days, args.end.date(), args.seed, len(fleet), bucket, args.prefix)
    t0 = time.monotonic()
    files, rows = run(fleet, args.end, args.days, put, args.prefix)
    log.info("done: %d files, %d rows in %.1f min", files, rows, (time.monotonic() - t0) / 60)


if __name__ == "__main__":
    main()
