import asyncio
import logging
import time

log = logging.getLogger("api.hub")


class Hub:
    """Polls the database once and fans the changes out to every websocket client."""

    def __init__(self, store, interval=2.0):
        self.store = store
        self.interval = interval
        self.vehicles = {}
        self.clients = set()
        self.last_ok = None

    def apply(self, latest):
        fresh = {v["id"]: v for v in latest}
        changed = [v for vid, v in fresh.items() if self.vehicles.get(vid, {}).get("ts") != v["ts"]]
        removed = sorted(set(self.vehicles) - set(fresh))
        self.vehicles = fresh
        return changed, removed

    def snapshot(self):
        return {"type": "snapshot", "vehicles": sorted(self.vehicles.values(), key=lambda v: v["id"])}

    def subscribe(self):
        q = asyncio.Queue(maxsize=20)
        self.clients.add(q)
        return q

    def unsubscribe(self, q):
        self.clients.discard(q)

    def broadcast(self, message):
        for q in list(self.clients):
            try:
                q.put_nowait(message)
            except asyncio.QueueFull:
                # slow client: drop this update, it gets the next one
                pass

    def ready(self):
        return self.last_ok is not None and time.monotonic() - self.last_ok < 3 * self.interval + 5

    async def poll(self):
        changed, removed = self.apply(await self.store.latest())
        self.last_ok = time.monotonic()
        if changed or removed:
            self.broadcast({"type": "update", "vehicles": changed, "removed": removed})

    async def run(self):
        while True:
            try:
                await self.poll()
            except Exception:
                log.exception("poll failed")
            await asyncio.sleep(self.interval)
