from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

LATEST = """
SELECT vehicle_id, line, direction, ST_Y(geom) AS lat, ST_X(geom) AS lon,
       speed_kmh, heading, state, next_stop, ts
FROM vehicle_positions
WHERE ts > now() - make_interval(secs => %s)
ORDER BY vehicle_id
"""


def to_vehicle(row):
    return {
        "id": row["vehicle_id"],
        "line": row["line"],
        "direction": row["direction"],
        "lat": round(row["lat"], 6),
        "lon": round(row["lon"], 6),
        "speed_kmh": round(row["speed_kmh"], 1),
        "heading": round(row["heading"], 1),
        "state": row["state"],
        "next_stop": row["next_stop"],
        "ts": row["ts"].isoformat(),
    }


class PgStore:
    # vehicles silent for longer than max_age_s are dropped from the map
    def __init__(self, dsn, max_age_s=120):
        self.max_age_s = max_age_s
        self.pool = AsyncConnectionPool(
            dsn, min_size=1, max_size=4, open=False, kwargs={"row_factory": dict_row}
        )

    async def open(self):
        await self.pool.open(wait=True, timeout=30)

    async def close(self):
        await self.pool.close()

    async def latest(self):
        async with self.pool.connection() as conn:
            cur = await conn.execute(LATEST, (self.max_age_s,))
            return [to_vehicle(r) for r in await cur.fetchall()]
