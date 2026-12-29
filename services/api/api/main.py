import asyncio
import contextlib
import logging
import os

import time

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from prometheus_client import make_asgi_app

from api import metrics

from api.hub import Hub
from api.store import PgStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def create_app(store, interval=2.0):
    hub = Hub(store, interval)

    @contextlib.asynccontextmanager
    async def lifespan(app):
        await store.open()
        task = asyncio.create_task(hub.run())
        yield
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        await store.close()

    app = FastAPI(title="CasaPulse API", lifespan=lifespan)
    app.state.hub = hub
    # /metrics is not routed by the Ingress: only Prometheus, inside the cluster, reads it
    app.mount("/metrics", make_asgi_app())

    @app.middleware("http")
    async def measure(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        path = getattr(route, "path", "other")
        if path != "/metrics":
            metrics.REQUESTS.labels(path, str(response.status_code)).inc()
            metrics.LATENCY.labels(path).observe(time.perf_counter() - start)
        return response

    @app.get("/healthz")
    async def healthz():
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz():
        if hub.ready():
            return {"status": "ready"}
        return JSONResponse({"status": "database unreachable"}, status_code=503)

    @app.get("/api/vehicles")
    async def vehicles():
        return hub.snapshot()["vehicles"]

    @app.websocket("/ws/vehicles")
    async def vehicles_ws(ws: WebSocket):
        await ws.accept()
        queue = hub.subscribe()

        async def pump():
            await ws.send_json(hub.snapshot())
            while True:
                await ws.send_json(await queue.get())

        sender = asyncio.create_task(pump())
        try:
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            sender.cancel()
            hub.unsubscribe(queue)

    return app


def build():
    store = PgStore(os.environ["DATABASE_URL"], int(os.getenv("MAX_AGE_SECONDS", "120")))
    return create_app(store, float(os.getenv("POLL_SECONDS", "2")))
