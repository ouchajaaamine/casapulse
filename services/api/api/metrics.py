from prometheus_client import Counter, Gauge, Histogram

REQUESTS = Counter("casapulse_api_http_requests_total", "HTTP requests", ["route", "status"])
LATENCY = Histogram("casapulse_api_http_request_duration_seconds", "HTTP request duration", ["route"],
                    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5))
WS_CLIENTS = Gauge("casapulse_api_websocket_clients", "Open WebSocket connections")
POLL_SECONDS = Histogram("casapulse_api_poll_duration_seconds", "Time to read the latest positions from PostGIS",
                         buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2))
POLL_ERRORS = Counter("casapulse_api_poll_errors_total", "Failed reads from PostGIS")
VEHICLES = Gauge("casapulse_api_vehicles", "Vehicles currently served")
DATA_AGE = Gauge("casapulse_api_data_age_seconds", "Age of the newest position served")
