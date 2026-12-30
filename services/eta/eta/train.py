"""Trains LightGBM on the ETA dataset and compares it with the map's formula on the test days.

train.parquet is split by date: the last days validate (early stopping), the rest trains.
test.parquet is only used once, at the end.
"""
import argparse
import json
import logging
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import lightgbm as lgb
import numpy as np

from .baseline import formula_eta
from .dataset import FEATURES, LABEL

log = logging.getLogger("train")
CATEGORICAL = ["line", "mode"]
PARAMS = {
    "objective": "regression",
    "metric": "l1",            # early stopping watches the MAE
    "learning_rate": 0.05,
    "num_leaves": 63,
    "min_data_in_leaf": 200,
    "feature_fraction": 0.9,
    "verbose": -1,
    "seed": 42,
}
NUM_BOOST_ROUND = 3000
STOPPING_ROUNDS = 50


def load(con, path, where="TRUE", sample_pct=None):
    sample = f"USING SAMPLE {sample_pct}% (bernoulli, 42)" if sample_pct else ""
    cols = ", ".join(["ts", "vehicle_id", "target_stop"] + FEATURES + [LABEL])
    df = con.execute(f"SELECT {cols} FROM read_parquet('{path}') WHERE {where} {sample}").fetchdf()
    for c in CATEGORICAL:
        df[c] = df[c].astype("category")
    for c in ("is_weekend", "held_now", "dwelling_now"):
        df[c] = df[c].astype(int)
    return df


def mae(y, pred):
    return float(np.mean(np.abs(np.asarray(y) - np.asarray(pred))))


def segments(df, pred_model, pred_formula):
    """MAE of both methods on meaningful slices of the test set."""
    h = df["hour"].to_numpy()
    peak = ((h >= 7) & (h < 9)) | ((h >= 17) & (h < 19))
    night = (h >= 21) | (h < 6)
    slices = {
        "all": np.ones(len(df), bool),
        "peak 7-9 / 17-19": peak,
        "off-peak day": ~peak & ~night,
        "night 21-6": night,
        "tram": (df["mode"] == "tram").to_numpy(),
        "bus": (df["mode"] == "bus").to_numpy(),
    }
    for k in range(5):
        slices[f"{k} stops between"] = (df["stops_between"] == k).to_numpy()
    y = df[LABEL].to_numpy()
    out = {}
    for name, m in slices.items():
        out[name] = {"n": int(m.sum()), "model": round(mae(y[m], pred_model[m]), 1),
                     "formula": round(mae(y[m], pred_formula[m]), 1)}
    return out


def train(train_df, valid_df, params=PARAMS, num_boost_round=NUM_BOOST_ROUND, stopping_rounds=STOPPING_ROUNDS):
    dtrain = lgb.Dataset(train_df[FEATURES], train_df[LABEL], categorical_feature=CATEGORICAL)
    dvalid = lgb.Dataset(valid_df[FEATURES], valid_df[LABEL], reference=dtrain)
    history = {}
    model = lgb.train(params, dtrain, num_boost_round=num_boost_round,
                      valid_sets=[dtrain, dvalid], valid_names=["train", "valid"],
                      callbacks=[lgb.early_stopping(stopping_rounds, first_metric_only=True, verbose=True),
                                 lgb.log_evaluation(50), lgb.record_evaluation(history)])
    return model, history


def plots(out, history, best, seg, importance):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(history["train"]["l1"], label="train (16-25/12)")
    ax.plot(history["valid"]["l1"], label="validation (26-27/12)")
    ax.axvline(best - 1, color="grey", linestyle="--", label=f"best: {best} trees")
    ax.set_xlabel("trees"); ax.set_ylabel("MAE (s)"); ax.set_title("Learning curve"); ax.legend()
    fig.tight_layout(); fig.savefig(out / "learning_curve.png", dpi=120); plt.close(fig)

    names = [k for k in seg if k != "all"]
    x = np.arange(len(names))
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.bar(x - 0.2, [seg[k]["formula"] for k in names], 0.4, label="formula (map today)")
    ax.bar(x + 0.2, [seg[k]["model"] for k in names], 0.4, label="LightGBM")
    ax.set_xticks(x, names, rotation=30, ha="right"); ax.set_ylabel("MAE on test (s)"); ax.legend()
    ax.set_title("MAE on the test days (28-29/12)")
    fig.tight_layout(); fig.savefig(out / "mae_by_segment.png", dpi=120); plt.close(fig)

    items = sorted(importance.items(), key=lambda kv: kv[1])
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.barh([k for k, _ in items], [v for _, v in items])
    ax.set_xlabel("share of the gain"); ax.set_title("Feature importance")
    fig.tight_layout(); fig.savefig(out / "feature_importance.png", dpi=120); plt.close(fig)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    p = argparse.ArgumentParser(description="train the ETA model")
    p.add_argument("--data", default="s3", help="local folder with train/test.parquet, or s3 (datasets/eta/<version>)")
    p.add_argument("--version", default="v1")
    p.add_argument("--valid-from", default="2026-12-26 00:00:00+00")
    p.add_argument("--sample-pct", type=float, help="train on a sample of the rows (validation and test stay whole)")
    p.add_argument("--out", default=os.environ.get("WORK_DIR"))
    p.add_argument("--no-upload", action="store_true")
    args = p.parse_args()

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = Path(args.out or tempfile.gettempdir()) / f"eta-{run_id}"
    out.mkdir(parents=True, exist_ok=True)
    bucket = os.environ.get("S3_BUCKET")

    data = Path(args.data)
    if args.data == "s3":
        import boto3
        data = out / "data"
        data.mkdir()
        s3 = boto3.client("s3")
        for name in ("train", "test"):
            s3.download_file(bucket, f"datasets/eta/{args.version}/{name}.parquet", str(data / f"{name}.parquet"))

    t0 = time.monotonic()
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    cut = f"TIMESTAMPTZ '{args.valid_from}'"
    train_df = load(con, data / "train.parquet", f"ts < {cut}", args.sample_pct)
    valid_df = load(con, data / "train.parquet", f"ts >= {cut}")
    test_df = load(con, data / "test.parquet")
    log.info("rows: train %d, valid %d, test %d", len(train_df), len(valid_df), len(test_df))

    model, history = train(train_df, valid_df)
    best = model.best_iteration
    log.info("best iteration %d, trained in %.0f s", best, time.monotonic() - t0)

    pred_model = model.predict(test_df[FEATURES], num_iteration=best)
    pred_formula = formula_eta(test_df)
    seg = segments(test_df, pred_model, pred_formula)
    gain = model.feature_importance("gain", iteration=best)
    importance = {f: round(float(g / gain.sum()), 4) for f, g in zip(FEATURES, gain)}

    # one tram at 08:00 on the first test day, to look at real numbers
    ex = test_df[(test_df["vehicle_id"] == "T1-07")].copy()
    ex["formula_s"] = pred_formula[ex.index]
    ex["model_s"] = pred_model[ex.index]
    first = ex[ex["hour"] == 8.0].sort_values(["ts", "stops_between"]).head(5)
    examples = [{"ts": str(r.ts), "target_stop": r.target_stop, "stops_between": int(r.stops_between),
                 "real_s": round(float(r.label_s)), "formula_s": round(float(r.formula_s)),
                 "model_s": round(float(r.model_s))} for r in first.itertuples()]

    metrics = {
        "run_id": run_id, "dataset": f"datasets/eta/{args.version}", "valid_from": args.valid_from,
        "sample_pct": args.sample_pct, "rows": {"train": len(train_df), "valid": len(valid_df), "test": len(test_df)},
        "params": PARAMS, "best_iteration": best, "stopping_rounds": STOPPING_ROUNDS,
        "mae_train": round(history["train"]["l1"][best - 1], 1), "mae_valid": round(history["valid"]["l1"][best - 1], 1),
        "test": seg, "importance": importance, "examples": examples,
    }
    model.save_model(str(out / "model.txt"), num_iteration=best)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False))
    plots(out, history, best, seg, importance)
    log.info("test MAE: model %.1f s, formula %.1f s", seg["all"]["model"], seg["all"]["formula"])
    log.info("results in %s", out)

    if not args.no_upload:
        import boto3
        s3 = boto3.client("s3")
        for f in out.iterdir():
            if f.is_file():
                s3.upload_file(str(f), bucket, f"models/eta/{run_id}/{f.name}")
        log.info("uploaded s3://%s/models/eta/%s/", bucket, run_id)


if __name__ == "__main__":
    main()
