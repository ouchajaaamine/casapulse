from datetime import datetime, timedelta, timezone

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from eta.dataset import FEATURES, LABEL, build, connect, write_split

STOPS = [(100.0, "Quiet"), (300.0, "Anoual"), (600.0, "Terminus")]
START = datetime(2026, 12, 21, 8, 0, tzinfo=timezone.utc)   # a Monday


def film():
    """One tram by hand: 5 min at the terminus, then 0 -> 700 m at 10 m/s, 20 s at each stop, then a second trip."""
    rows = []

    def add(t, direction, state, d, idx, speed):
        rows.append({"vehicle_id": "X-01", "line": "T1", "direction": direction, "lat": 33.5, "lon": -7.6,
                     "speed_kmh": speed, "heading": 0.0, "state": state, "next_stop": STOPS[idx][1], "ts": t,
                     "distance_m": d, "next_stop_index": idx, "to_next_stop_m": max(0.0, STOPS[idx][0] - d)})

    t = START - timedelta(seconds=295)
    while t < START:                      # layover, still the previous direction
        add(t, 1, "LAYOVER", 700.0, 2, 0.0)
        t += timedelta(seconds=5)
    for direction in (0, 1):
        d, idx = 0.0, 0
        add(t, direction, "MOVING", d, idx, 36.0)
        while d < 700:
            t += timedelta(seconds=5)
            d += 50
            if idx < len(STOPS) and d >= STOPS[idx][0]:
                d = STOPS[idx][0]
                for k in range(4):        # 20 s at the stop; the message already points at the next stop
                    add(t, direction, "DWELLING", d, min(idx + 1, len(STOPS) - 1), 0.0)
                    if k < 3:
                        t += timedelta(seconds=5)
                idx += 1
                continue
            add(t, direction, "MOVING", d, min(idx, len(STOPS) - 1), 36.0)
        for _ in range(6):
            t += timedelta(seconds=5)
            add(t, direction, "LAYOVER", 700.0, len(STOPS) - 1, 0.0)
    return rows


@pytest.fixture
def examples(tmp_path):
    schema = pa.schema([("vehicle_id", pa.string()), ("line", pa.string()), ("direction", pa.int8()),
                        ("lat", pa.float64()), ("lon", pa.float64()), ("speed_kmh", pa.float32()),
                        ("heading", pa.float32()), ("state", pa.string()), ("next_stop", pa.string()),
                        ("ts", pa.timestamp("ms", tz="UTC")), ("distance_m", pa.float32()),
                        ("next_stop_index", pa.int16()), ("to_next_stop_m", pa.float32())])
    path = tmp_path / "film.parquet"
    pq.write_table(pa.Table.from_pylist(film(), schema=schema), path)
    con = connect()
    build(con, str(path), snapshot_s=60, ahead=5)
    return con


def rows_at(con, ts):
    return con.execute(f"SELECT * FROM examples WHERE ts = ? ORDER BY stops_between", [ts]).fetchdf()


def test_labels_are_the_real_arrival_times(examples):
    df = rows_at(examples, START)
    assert list(df.target_stop) == ["Quiet", "Anoual", "Terminus"]   # only this trip, nothing from the next one
    assert list(df[LABEL]) == [10, 45, 90]
    assert list(df.stops_between) == [0, 1, 2]
    assert list(df.distance_to_target_m) == [100, 300, 600]


def test_busy_stops_between(examples):
    df = rows_at(examples, START)
    assert list(df.corr_between) == [0, 0, 1]        # Anoual is only on the way to the terminus
    assert df.riders_between_m.iloc[2] == pytest.approx(2.80305)


def test_features_use_the_past_only(examples):
    df = rows_at(examples, START)
    # last 12 ticks: 11 at the terminus (0 km/h) and the current one (36 km/h)
    assert df.speed_1min.iloc[0] == pytest.approx(3.0)
    assert df.hour.iloc[0] == 8.0 and df.weekday.iloc[0] == 1 and not df.is_weekend.iloc[0]


def test_snapshot_at_a_stop(examples):
    df = rows_at(examples, START + timedelta(minutes=1))   # 08:01:00, dwelling at Anoual
    assert list(df.target_stop) == ["Terminus"] and list(df[LABEL]) == [30]
    assert bool(df.dwelling_now.iloc[0]) and list(df.stops_between) == [0]


def test_no_snapshot_without_five_minutes_of_past(examples):
    first = examples.execute("SELECT min(ts) FROM examples").fetchone()[0]
    assert first == START


def test_split_by_date(examples, tmp_path):
    counts = write_split(examples, tmp_path / "out", "2026-12-21 08:01:00+00")
    train = pq.read_table(tmp_path / "out" / "train.parquet").to_pandas()
    test = pq.read_table(tmp_path / "out" / "test.parquet").to_pandas()
    assert counts["train"] == len(train) > 0 and counts["test"] == len(test) > 0
    assert train.ts.max() < test.ts.min()
    assert set(FEATURES + [LABEL]) <= set(train.columns)
