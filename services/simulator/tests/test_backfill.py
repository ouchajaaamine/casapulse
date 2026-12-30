import io
from datetime import datetime, timezone
from pathlib import Path

import pyarrow.parquet as pq

from simulator.backfill import SCHEMA, hour_key, run, simulate, to_parquet
from simulator.fleet import build_fleet
from simulator.geo import load_routes

LINES_FILE = Path(__file__).resolve().parent.parent / "data" / "lines.geojson"
END = datetime(2026, 12, 17, tzinfo=timezone.utc)


def fleet(seed=42, per_line=2):
    return build_fleet(load_routes(LINES_FILE), per_line, seed=seed)


def test_schema_matches_the_ingestion_archive():
    # services/ingestion/ingestion/archive.py PARQUET_SCHEMA, column by column
    assert [(f.name, str(f.type)) for f in SCHEMA] == [
        ("vehicle_id", "string"), ("line", "string"), ("direction", "int8"), ("lat", "double"),
        ("lon", "double"), ("speed_kmh", "float"), ("heading", "float"), ("state", "string"),
        ("next_stop", "string"), ("ts", "timestamp[ms, tz=UTC]"), ("distance_m", "float"),
        ("next_stop_index", "int16"), ("to_next_stop_m", "float"),
    ]


def test_one_hour_gives_one_row_per_vehicle_and_tick():
    f = fleet()
    cols = simulate(f, datetime(2026, 12, 16, 8, tzinfo=timezone.utc), 3600)
    assert len(cols["ts"]) == len(f) * 720
    assert cols["ts"][0] == datetime(2026, 12, 16, 8, 0, 5, tzinfo=timezone.utc)


def test_parquet_round_trip_keeps_types():
    cols = simulate(fleet(), datetime(2026, 12, 16, 8, tzinfo=timezone.utc), 60)
    table = pq.read_table(io.BytesIO(to_parquet(cols)))
    assert table.schema.equals(SCHEMA)
    assert table.num_rows == len(cols["ts"])


def test_one_file_per_hour_with_fixed_names():
    stored = {}
    files, rows = run(fleet(), END, 1, stored.__setitem__)
    assert files == 24 and len(stored) == 24
    assert "backfill/date=2026-12-16/hour=00/part-0.parquet" in stored
    assert "backfill/date=2026-12-16/hour=23/part-0.parquet" in stored
    first = pq.read_table(io.BytesIO(stored[hour_key("backfill", datetime(2026, 12, 16, 0, tzinfo=timezone.utc))]))
    ts = first.column("ts").to_pylist()
    assert min(ts) == datetime(2026, 12, 16, 0, 0, 0, tzinfo=timezone.utc)
    assert max(ts) == datetime(2026, 12, 16, 0, 59, 55, tzinfo=timezone.utc)
    assert rows == sum(pq.read_table(io.BytesIO(b)).num_rows for b in stored.values())


def test_same_seed_same_data_so_a_rerun_overwrites():
    a, b = {}, {}
    run(fleet(seed=7), END, 1, a.__setitem__)
    run(fleet(seed=7), END, 1, b.__setitem__)
    assert a.keys() == b.keys()
    key = "backfill/date=2026-12-16/hour=08/part-0.parquet"
    assert pq.read_table(io.BytesIO(a[key])).equals(pq.read_table(io.BytesIO(b[key])))


def test_peak_hour_is_slower_than_afternoon_in_the_history():
    f = fleet(per_line=None)
    monday = datetime(2026, 12, 28, tzinfo=timezone.utc)
    simulate(f, monday.replace(hour=7), 3600)
    peak = simulate(f, monday.replace(hour=8), 1800)
    simulate(f, monday.replace(hour=13), 3600)
    calm = simulate(f, monday.replace(hour=14), 1800)

    def mean_moving_speed(cols):
        speeds = [s for s, st in zip(cols["speed_kmh"], cols["state"]) if st == "MOVING" and s > 0]
        return sum(speeds) / len(speeds)
    assert mean_moving_speed(peak) < 0.85 * mean_moving_speed(calm)
