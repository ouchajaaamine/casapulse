"""The ETA the map shows today (web/lib/network.ts): distance / speed + 25 s per stop on the way.

The map uses the vehicle's speed when it moves faster than 3 km/h, otherwise the average speed of its line.
The dataset has no line average at that moment, so we fall back to the vehicle's own last 5 minutes,
then to the nominal speed.
"""
import numpy as np

AVG_DWELL_S = 25
NOMINAL_KMH = {"tram": 25.0, "bus": 20.0}


def formula_eta(df):
    nominal = np.where(df["mode"].to_numpy() == "bus", NOMINAL_KMH["bus"], NOMINAL_KMH["tram"])
    now = df["speed_now"].to_numpy(dtype=float)
    past = df["speed_5min"].to_numpy(dtype=float)
    dwelling = df["dwelling_now"].to_numpy().astype(bool)   # bool or 0/1
    moving = ~dwelling & (now > 3)
    speed = np.where(moving, now, np.where(past > 3, past, nominal))
    return df["distance_to_target_m"].to_numpy(dtype=float) / (speed / 3.6) \
        + df["stops_between"].to_numpy(dtype=float) * AVG_DWELL_S
