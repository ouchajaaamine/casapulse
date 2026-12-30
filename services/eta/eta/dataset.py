"""Turns the position history into ETA training examples (features + label) with DuckDB.

One example: a vehicle at time t, and one of the next stops ahead of it on the same trip.
The label is when it really reached that stop, minus t. Features only use what is known at t.
"""
import argparse
import logging
import os
import tempfile
import time
from pathlib import Path

import duckdb

from . import stops

log = logging.getLogger("dataset")

# columns the model may use, and the label
FEATURES = [
    "line", "mode", "direction", "hour", "weekday", "is_weekend",
    "stops_between", "distance_to_target_m", "corr_between", "rail_between", "riders_between_m",
    "speed_now", "speed_1min", "speed_5min", "held_now", "dwelling_now",
]
LABEL = "label_s"


def connect(path=":memory:", memory_limit="1GB", temp_dir=None):
    con = duckdb.connect(path)
    con.execute("SET TimeZone = 'UTC'")   # local time in Casablanca is UTC since 20 September 2026
    con.execute(f"SET memory_limit = '{memory_limit}'")
    con.execute("SET preserve_insertion_order = false")
    if temp_dir:
        con.execute(f"SET temp_directory = '{temp_dir}'")
    return con


def sql_files(source):
    files = [source] if isinstance(source, str) else list(source)
    return "[" + ", ".join("'" + f.replace("'", "''") + "'" for f in files) + "]"


def build(con, source, snapshot_s=60, ahead=5):
    """source: a Parquet file, glob or list. Leaves an `examples` table in con."""
    con.execute("CREATE OR REPLACE TABLE stop_info (name VARCHAR, corr BOOLEAN, rail BOOLEAN, riders_m DOUBLE)")
    con.executemany("INSERT INTO stop_info VALUES (?, ?, ?, ?)", stops.rows())

    # positions with the trip number (a trip ends when the vehicle turns back) and the past speeds
    con.execute(f"""
        CREATE OR REPLACE TABLE pos AS
        WITH raw AS (
            SELECT vehicle_id, line, direction, speed_kmh, state, next_stop, ts, distance_m, next_stop_index
            FROM read_parquet({sql_files(source)})
            WHERE to_next_stop_m IS NOT NULL
        ),
        lagged AS (
            SELECT *,
                lag(direction)       OVER w AS prev_direction,
                lag(state)           OVER w AS prev_state,
                lag(next_stop_index) OVER w AS prev_index,
                lag(next_stop)       OVER w AS prev_stop,
                avg(speed_kmh) OVER (w ROWS BETWEEN 11 PRECEDING AND CURRENT ROW) AS speed_1min,
                avg(speed_kmh) OVER (w ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) AS speed_5min,
                count(*)       OVER (w ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) AS past_rows
            FROM raw
            WINDOW w AS (PARTITION BY vehicle_id ORDER BY ts)
        )
        SELECT *,
            sum(CASE WHEN prev_direction IS DISTINCT FROM direction THEN 1 ELSE 0 END)
                OVER (PARTITION BY vehicle_id ORDER BY ts) AS trip
        FROM lagged
    """)

    # arrivals: the first tick at a stop after moving towards it; cumulative busy stops along the trip
    con.execute("""
        CREATE OR REPLACE TABLE arrivals AS
        SELECT a.*,
            sum(coalesce(i.corr, false)::INT) OVER t AS cum_corr,
            sum(coalesce(i.rail, false)::INT) OVER t AS cum_rail,
            sum(coalesce(i.riders_m, 0))      OVER t AS cum_riders
        FROM (
            SELECT vehicle_id, trip, prev_index AS stop_index, prev_stop AS stop_name,
                   distance_m AS stop_m, ts AS arrival_ts
            FROM pos
            WHERE state = 'DWELLING' AND prev_state = 'MOVING'
        ) a
        LEFT JOIN stop_info i ON i.name = a.stop_name
        WINDOW t AS (PARTITION BY a.vehicle_id, a.trip ORDER BY a.stop_index)
    """)

    # one snapshot per vehicle every snapshot_s, once 5 minutes of past positions exist
    con.execute(f"""
        CREATE OR REPLACE TABLE snaps AS
        SELECT * FROM pos
        WHERE state IN ('MOVING', 'DWELLING')
          AND epoch(ts)::BIGINT % {int(snapshot_s)} = 0
          AND past_rows = 60
    """)

    # snapshot x each of the next `ahead` stops it reached on the same trip
    con.execute(f"""
        CREATE OR REPLACE TABLE examples AS
        SELECT
            s.vehicle_id, s.ts, s.line,
            CASE WHEN s.line LIKE 'BW%' THEN 'bus' ELSE 'tram' END AS mode,
            s.direction,
            hour(s.ts) + minute(s.ts) / 60.0 AS hour,
            isodow(s.ts) AS weekday,
            isodow(s.ts) >= 6 AS is_weekend,
            t.stop_name AS target_stop,
            t.stop_index - s.next_stop_index AS stops_between,
            t.stop_m - s.distance_m AS distance_to_target_m,
            -- busy stops the vehicle will dwell at before the target (from the next stop up to target - 1)
            (t.cum_corr - coalesce(i.corr, false)::INT) - (n.cum_corr - coalesce(j.corr, false)::INT) AS corr_between,
            (t.cum_rail - coalesce(i.rail, false)::INT) - (n.cum_rail - coalesce(j.rail, false)::INT) AS rail_between,
            (t.cum_riders - coalesce(i.riders_m, 0)) - (n.cum_riders - coalesce(j.riders_m, 0)) AS riders_between_m,
            s.speed_kmh AS speed_now,
            s.speed_1min, s.speed_5min,
            s.state = 'MOVING' AND s.speed_kmh = 0 AS held_now,
            s.state = 'DWELLING' AS dwelling_now,
            epoch(t.arrival_ts - s.ts) AS {LABEL}
        FROM snaps s
        JOIN arrivals t
          ON t.vehicle_id = s.vehicle_id AND t.trip = s.trip
         AND t.stop_index BETWEEN s.next_stop_index AND s.next_stop_index + {int(ahead) - 1}
         AND t.arrival_ts > s.ts
        JOIN arrivals n
          ON n.vehicle_id = s.vehicle_id AND n.trip = s.trip AND n.stop_index = s.next_stop_index
        LEFT JOIN stop_info i ON i.name = t.stop_name
        LEFT JOIN stop_info j ON j.name = n.stop_name
    """)
    return con.execute("SELECT count(*) FROM examples").fetchone()[0]


def write_split(con, out_dir, test_from):
    """Date split: everything before test_from (UTC) trains, the rest tests."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name, cond in (("train", f"ts < TIMESTAMPTZ '{test_from}'"), ("test", f"ts >= TIMESTAMPTZ '{test_from}'")):
        path = out / f"{name}.parquet"
        con.execute(f"COPY (SELECT * FROM examples WHERE {cond}) TO '{path}' (FORMAT parquet, COMPRESSION zstd)")
        counts[name] = con.execute(f"SELECT count(*) FROM examples WHERE {cond}").fetchone()[0]
    return counts


def download(bucket, prefix, dest):
    import boto3
    s3 = boto3.client("s3")
    files = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix.rstrip("/") + "/"):
        for obj in page.get("Contents", []):
            if obj["Key"].endswith(".parquet"):
                local = Path(dest) / obj["Key"].replace("/", "_")
                s3.download_file(bucket, obj["Key"], str(local))
                files.append(str(local))
    return sorted(files)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    p = argparse.ArgumentParser(description="build the ETA dataset")
    p.add_argument("--source", default="backfill", help="S3 prefix, or a local glob such as /data/*.parquet")
    p.add_argument("--version", default="v1")
    p.add_argument("--test-from", default="2026-12-28 00:00:00+00")
    p.add_argument("--snapshot-s", type=int, default=60)
    p.add_argument("--ahead", type=int, default=5)
    p.add_argument("--memory-limit", default=os.environ.get("DUCKDB_MEMORY_LIMIT", "1GB"))
    p.add_argument("--work-dir", default=os.environ.get("WORK_DIR"))
    p.add_argument("--no-upload", action="store_true")
    args = p.parse_args()

    bucket = os.environ.get("S3_BUCKET")
    work = Path(args.work_dir or tempfile.gettempdir())
    work.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    if args.source.startswith("/") or args.source.startswith("."):
        source = args.source
    else:
        (work / "in").mkdir(parents=True, exist_ok=True)
        source = download(bucket, args.source, work / "in")
        log.info("downloaded %d files in %.0f s", len(source), time.monotonic() - t0)

    con = connect(str(work / "work.duckdb"), args.memory_limit, str(work / "spill"))
    n = build(con, source, args.snapshot_s, args.ahead)
    log.info("%d examples in %.0f s", n, time.monotonic() - t0)
    counts = write_split(con, work / "out", args.test_from)
    log.info("split: %s", counts)

    if not args.no_upload:
        import boto3
        s3 = boto3.client("s3")
        for name in ("train", "test"):
            key = f"datasets/eta/{args.version}/{name}.parquet"
            s3.upload_file(str(work / "out" / f"{name}.parquet"), bucket, key)
            log.info("uploaded s3://%s/%s", bucket, key)
    log.info("done in %.1f min", (time.monotonic() - t0) / 60)


if __name__ == "__main__":
    main()
