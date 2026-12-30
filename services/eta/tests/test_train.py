import numpy as np
import pandas as pd
import pytest

from eta.baseline import formula_eta
from eta.dataset import FEATURES, LABEL
from eta.train import CATEGORICAL, mae, segments, train


def rows(**over):
    base = {"line": "T1", "mode": "tram", "direction": 0, "hour": 14.0, "weekday": 1, "is_weekend": 0,
            "stops_between": 0, "distance_to_target_m": 500.0, "corr_between": 0, "rail_between": 0,
            "riders_between_m": 0.0, "speed_now": 18.0, "speed_1min": 18.0, "speed_5min": 20.0,
            "held_now": 0, "dwelling_now": False, LABEL: 100.0}
    base.update(over)
    return pd.DataFrame([base])


def test_formula_uses_the_current_speed_when_moving():
    # 500 m at 18 km/h = 100 s, plus 2 stops on the way x 25 s
    assert formula_eta(rows(stops_between=2))[0] == pytest.approx(150.0)


def test_formula_falls_back_to_the_past_then_the_nominal_speed():
    assert formula_eta(rows(speed_now=0.0))[0] == pytest.approx(500 / (20 / 3.6))          # last 5 minutes
    assert formula_eta(rows(speed_now=0.0, speed_5min=0.0))[0] == pytest.approx(500 / (25 / 3.6))
    assert formula_eta(rows(mode="bus", speed_now=0.0, speed_5min=1.0))[0] == pytest.approx(500 / (20 / 3.6))
    assert formula_eta(rows(dwelling_now=True))[0] == pytest.approx(500 / (20 / 3.6))       # at a stop: not moving


def synthetic(n, seed):
    """A tiny world where the peak makes trips 30 % longer, which the formula cannot know."""
    rng = np.random.default_rng(seed)
    hour = rng.uniform(0, 24, n)
    dist = rng.uniform(100, 3000, n)
    peak = ((hour >= 7) & (hour < 9)) | ((hour >= 17) & (hour < 19))
    label = dist / (25 / 3.6) * np.where(peak, 1.3, 1.0) + rng.normal(0, 5, n)
    df = pd.DataFrame({"line": "T1", "mode": "tram", "direction": 0, "hour": hour, "weekday": 1, "is_weekend": 0,
                       "stops_between": 0, "distance_to_target_m": dist, "corr_between": 0, "rail_between": 0,
                       "riders_between_m": 0.0, "speed_now": 25.0, "speed_1min": 25.0, "speed_5min": 25.0,
                       "held_now": 0, "dwelling_now": False, LABEL: label})
    for c in CATEGORICAL:
        df[c] = df[c].astype("category")
    df["dwelling_now"] = df["dwelling_now"].astype(int)
    return df


def test_lightgbm_learns_the_peak_and_beats_the_formula():
    tr, va, te = synthetic(6000, 1), synthetic(2000, 2), synthetic(2000, 3)
    model, history = train(tr, va, num_boost_round=400, stopping_rounds=20)
    assert 1 <= model.best_iteration <= 400
    assert len(history["valid"]["l1"]) >= model.best_iteration
    pred = model.predict(te[FEATURES], num_iteration=model.best_iteration)
    form = formula_eta(te.assign(dwelling_now=te["dwelling_now"].astype(bool)))
    assert mae(te[LABEL], pred) < 0.5 * mae(te[LABEL], form)


def test_segments_report_both_methods():
    te = synthetic(500, 4)
    seg = segments(te, te[LABEL].to_numpy(), te[LABEL].to_numpy() + 10)
    assert seg["all"]["model"] == 0.0 and seg["all"]["formula"] == pytest.approx(10.0)
    assert seg["all"]["n"] == 500 and seg["peak 7-9 / 17-19"]["n"] > 0
