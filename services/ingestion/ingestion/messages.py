import json
from dataclasses import dataclass
from datetime import datetime

# loose box around Casablanca
LAT_RANGE = (33.3, 33.8)
LON_RANGE = (-8.0, -7.2)


class InvalidMessage(ValueError):
    pass


@dataclass(frozen=True)
class Position:
    vehicle_id: str
    line: str
    direction: int
    lat: float
    lon: float
    speed_kmh: float
    heading: float
    state: str
    next_stop: str
    ts: datetime
    # schema v2 only: where the vehicle is along its track
    distance_m: float | None = None
    next_stop_index: int | None = None
    to_next_stop_m: float | None = None


def parse(raw):
    try:
        d = json.loads(raw)
    except (TypeError, ValueError) as e:
        raise InvalidMessage(f"not json: {e}") from e
    if not isinstance(d, dict):
        raise InvalidMessage("not an object")
    version = d.get("schema_version")
    if version not in (1, 2):
        raise InvalidMessage(f"unsupported schema_version: {d.get('schema_version')!r}")

    try:
        p = Position(
            vehicle_id=str(d["vehicle_id"]),
            line=str(d["line"]),
            direction=int(d["direction"]),
            lat=float(d["lat"]),
            lon=float(d["lon"]),
            speed_kmh=float(d["speed_kmh"]),
            heading=float(d["heading"]),
            state=str(d["state"]),
            next_stop=str(d.get("next_stop", "")),
            ts=datetime.fromisoformat(d["ts"]),
            distance_m=float(d["distance_m"]) if version == 2 else None,
            next_stop_index=int(d["next_stop_index"]) if version == 2 else None,
            to_next_stop_m=float(d["to_next_stop_m"]) if version == 2 else None,
        )
    except (KeyError, TypeError, ValueError) as e:
        raise InvalidMessage(f"bad field: {e}") from e

    if not p.vehicle_id:
        raise InvalidMessage("empty vehicle_id")
    if p.ts.tzinfo is None:
        raise InvalidMessage("ts without timezone")
    if not (LAT_RANGE[0] <= p.lat <= LAT_RANGE[1] and LON_RANGE[0] <= p.lon <= LON_RANGE[1]):
        raise InvalidMessage(f"position outside Casablanca: {p.lat}, {p.lon}")
    if p.speed_kmh < 0 or not 0 <= p.heading <= 360:
        raise InvalidMessage("speed or heading out of range")
    if version == 2 and (p.distance_m < 0 or p.next_stop_index < 0 or p.to_next_stop_m < 0):
        raise InvalidMessage("track position out of range")
    return p
