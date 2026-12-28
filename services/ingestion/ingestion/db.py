import psycopg

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE TABLE IF NOT EXISTS vehicle_positions (
    vehicle_id  text PRIMARY KEY,
    line        text NOT NULL,
    direction   smallint NOT NULL,
    geom        geometry(Point, 4326) NOT NULL,
    speed_kmh   real NOT NULL,
    heading     real NOT NULL,
    state       text NOT NULL,
    next_stop   text NOT NULL,
    ts          timestamptz NOT NULL,
    updated_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS vehicle_positions_geom_idx ON vehicle_positions USING gist (geom);
"""

# only a newer position replaces the stored one: replaying a message changes nothing
UPSERT = """
INSERT INTO vehicle_positions (vehicle_id, line, direction, geom, speed_kmh, heading, state, next_stop, ts)
VALUES (%s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326), %s, %s, %s, %s, %s)
ON CONFLICT (vehicle_id) DO UPDATE SET
    line = EXCLUDED.line,
    direction = EXCLUDED.direction,
    geom = EXCLUDED.geom,
    speed_kmh = EXCLUDED.speed_kmh,
    heading = EXCLUDED.heading,
    state = EXCLUDED.state,
    next_stop = EXCLUDED.next_stop,
    ts = EXCLUDED.ts,
    updated_at = now()
WHERE EXCLUDED.ts > vehicle_positions.ts
"""


def latest_per_vehicle(positions):
    latest = {}
    for p in positions:
        current = latest.get(p.vehicle_id)
        if current is None or p.ts > current.ts:
            latest[p.vehicle_id] = p
    return list(latest.values())


def to_row(p):
    return (p.vehicle_id, p.line, p.direction, p.lon, p.lat, p.speed_kmh, p.heading, p.state, p.next_stop, p.ts)


class PositionStore:
    def __init__(self, dsn):
        self.dsn = dsn
        self.conn = None

    def connect(self):
        self.conn = psycopg.connect(self.dsn)
        with self.conn.cursor() as cur:
            cur.execute(SCHEMA)
        self.conn.commit()

    def upsert(self, positions):
        rows = [to_row(p) for p in latest_per_vehicle(positions)]
        with self.conn.cursor() as cur:
            cur.executemany(UPSERT, rows)
        self.conn.commit()
        return len(rows)

    def close(self):
        if self.conn:
            self.conn.close()
