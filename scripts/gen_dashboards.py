"""Builds the Grafana dashboards (ConfigMaps) and the alert rules into ~/casapulse/deploy/monitoring."""
import json
import pathlib

OUT = pathlib.Path.home() / "casapulse/deploy/monitoring"
PROM = {"type": "prometheus", "uid": "prometheus"}
LOKI = {"type": "loki", "uid": "loki"}


class Board:
    def __init__(self, uid, title):
        self.uid, self.title, self.panels, self.y, self.x, self.row_h = uid, title, [], 0, 0, 0

    def add(self, panel, w, h):
        if self.x + w > 24:
            self.x, self.y = 0, self.y + self.row_h
            self.row_h = 0
        panel["id"] = len(self.panels) + 1
        panel["gridPos"] = {"x": self.x, "y": self.y, "w": w, "h": h}
        self.panels.append(panel)
        self.x += w
        self.row_h = max(self.row_h, h)

    def stat(self, title, expr, unit="short", w=6, h=4, decimals=None, thresholds=None):
        p = {"type": "stat", "title": title, "datasource": PROM,
             "targets": [{"refId": "A", "datasource": PROM, "expr": expr, "instant": True}],
             "fieldConfig": {"defaults": {"unit": unit}, "overrides": []},
             "options": {"reduceOptions": {"calcs": ["lastNotNull"]}, "colorMode": "value", "graphMode": "area"}}
        if decimals is not None:
            p["fieldConfig"]["defaults"]["decimals"] = decimals
        if thresholds:
            p["fieldConfig"]["defaults"]["thresholds"] = {"mode": "absolute", "steps": thresholds}
        self.add(p, w, h)

    def graph(self, title, targets, unit="short", w=12, h=8, stack=False):
        p = {"type": "timeseries", "title": title, "datasource": PROM,
             "targets": [{"refId": chr(65 + i), "datasource": PROM, "expr": e, "legendFormat": l}
                         for i, (e, l) in enumerate(targets)],
             "fieldConfig": {"defaults": {"unit": unit, "custom": {
                 "fillOpacity": 25 if stack else 8, "lineWidth": 2,
                 "stacking": {"mode": "normal" if stack else "none"}}}, "overrides": []},
             "options": {"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi"}}}
        self.add(p, w, h)

    def logs(self, title, expr, w=24, h=9):
        self.add({"type": "logs", "title": title, "datasource": LOKI,
                  "targets": [{"refId": "A", "datasource": LOKI, "expr": expr}],
                  "options": {"showTime": True, "wrapLogMessage": True, "sortOrder": "Descending"}}, w, h)

    def configmap(self):
        board = {"uid": self.uid, "title": self.title, "tags": ["casapulse"], "timezone": "browser",
                 "schemaVersion": 39, "refresh": "30s", "time": {"from": "now-1h", "to": "now"},
                 "panels": self.panels}
        body = json.dumps(board, indent=1)
        lines = "\n".join("    " + l for l in body.splitlines())
        return (f"apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: dashboard-{self.uid}\n"
                f"  labels:\n    grafana_dashboard: \"1\"\ndata:\n  {self.uid}.json: |\n{lines}\n")


GREEN, RED, ORANGE = "green", "red", "orange"

# ---------- simulator ----------
b = Board("casapulse-simulator", "CasaPulse / Simulateur")
b.stat("Positions envoyées / s", "sum(rate(casapulse_simulator_messages_total[2m]))", "short", decimals=1,
       thresholds=[{"color": RED, "value": None}, {"color": GREEN, "value": 1}])
b.stat("Véhicules simulés", "sum(casapulse_simulator_vehicles)")
b.stat("Erreurs Kafka (1 h)", "sum(increase(casapulse_simulator_delivery_errors_total[1h]))", decimals=0,
       thresholds=[{"color": GREEN, "value": None}, {"color": RED, "value": 1}])
b.stat("Mémoire du pod", 'sum(container_memory_working_set_bytes{namespace="casapulse",pod=~"simulator-.*",container!=""})', "bytes")
b.graph("Débit par ligne (positions / s)", [("sum by (line) (rate(casapulse_simulator_messages_total[2m]))", "{{line}}")], stack=True)
b.graph("Véhicules par état", [("sum by (state) (casapulse_simulator_vehicles)", "{{state}}")], stack=True)
b.logs("Logs du simulateur", '{namespace="casapulse", app="simulator"}')
sim = b

# ---------- ingestion ----------
b = Board("casapulse-ingestion", "CasaPulse / Ingestion")
b.stat("Messages lus / s", 'sum(rate(casapulse_ingestion_messages_total{result="ok"}[2m]))', decimals=1,
       thresholds=[{"color": RED, "value": None}, {"color": GREEN, "value": 1}])
b.stat("Lag total (messages)", "sum(casapulse_ingestion_consumer_lag)", decimals=0,
       thresholds=[{"color": GREEN, "value": None}, {"color": ORANGE, "value": 200}, {"color": RED, "value": 500}])
b.stat("Dernier message il y a", "time() - max(casapulse_ingestion_last_message_timestamp_seconds)", "s", decimals=0,
       thresholds=[{"color": GREEN, "value": None}, {"color": RED, "value": 60}])
b.stat("Messages invalides (1 h)", 'sum(increase(casapulse_ingestion_messages_total{result="invalid"}[1h]))', decimals=0,
       thresholds=[{"color": GREEN, "value": None}, {"color": ORANGE, "value": 1}])
b.graph("Débit : simulateur vs ingestion (msg / s)", [
    ("sum(rate(casapulse_simulator_messages_total[2m]))", "envoyés"),
    ('sum(rate(casapulse_ingestion_messages_total{result="ok"}[2m]))', "lus"),
    ('sum(rate(casapulse_ingestion_messages_total{result="invalid"}[2m]))', "invalides")])
b.graph("Lag par partition", [("casapulse_ingestion_consumer_lag", "partition {{partition}}")])
b.graph("Écriture PostGIS : p50 / p95", [
    ("histogram_quantile(0.5, sum by (le) (rate(casapulse_ingestion_upsert_seconds_bucket[5m])))", "p50"),
    ("histogram_quantile(0.95, sum by (le) (rate(casapulse_ingestion_upsert_seconds_bucket[5m])))", "p95")], "s")
# a Parquet file is written every 5 minutes: a 15-minute window always contains one
b.graph("Archivage S3 (lignes écrites / 15 min)", [("sum(increase(casapulse_ingestion_archived_rows_total[15m]))", "lignes")])
b.logs("Logs de l'ingestion", '{namespace="casapulse", app="ingestion"}')
ing = b

# ---------- api ----------
b = Board("casapulse-api", "CasaPulse / API")
b.stat("Requêtes / s", 'sum(rate(casapulse_api_http_requests_total[5m]))', decimals=2)
b.stat("Latence p95", 'histogram_quantile(0.95, sum by (le) (rate(casapulse_api_http_request_duration_seconds_bucket[5m])))', "s", decimals=3,
       thresholds=[{"color": GREEN, "value": None}, {"color": ORANGE, "value": 0.25}, {"color": RED, "value": 0.5}])
b.stat("Erreurs 5xx", 'sum(rate(casapulse_api_http_requests_total{status=~"5.."}[5m])) / sum(rate(casapulse_api_http_requests_total[5m]))', "percentunit", decimals=1,
       thresholds=[{"color": GREEN, "value": None}, {"color": RED, "value": 0.05}])
b.stat("Clients WebSocket", "sum(casapulse_api_websocket_clients)", decimals=0)
b.stat("Véhicules servis", "sum(casapulse_api_vehicles)", decimals=0, w=8)
b.stat("Âge de la donnée", "max(casapulse_api_data_age_seconds)", "s", decimals=1, w=8,
       thresholds=[{"color": GREEN, "value": None}, {"color": ORANGE, "value": 15}, {"color": RED, "value": 30}])
b.stat("Erreurs de lecture PostGIS (1 h)", "sum(increase(casapulse_api_poll_errors_total[1h]))", decimals=0, w=8,
       thresholds=[{"color": GREEN, "value": None}, {"color": RED, "value": 1}])
b.graph("Requêtes par route et code", [("sum by (route, status) (rate(casapulse_api_http_requests_total[5m]))", "{{route}} {{status}}")])
b.graph("Latence p95 par route", [
    ("histogram_quantile(0.95, sum by (le, route) (rate(casapulse_api_http_request_duration_seconds_bucket[5m])))", "{{route}}")], "s")
b.graph("Lecture PostGIS du Hub : p95", [
    ("histogram_quantile(0.95, sum by (le) (rate(casapulse_api_poll_duration_seconds_bucket[5m])))", "p95")], "s")
b.graph("Clients WebSocket", [("sum(casapulse_api_websocket_clients)", "clients")])
b.logs("Logs de l'API", '{namespace="casapulse", app="api"}')
api = b

# ---------- cluster / memory ----------
b = Board("casapulse-cluster", "CasaPulse / Nœud et mémoire")
b.stat("RAM disponible", "node_memory_MemAvailable_bytes", "bytes",
       thresholds=[{"color": RED, "value": None}, {"color": ORANGE, "value": 1.5e9}, {"color": GREEN, "value": 2e9}])
b.stat("RAM utilisée", "1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes", "percentunit", decimals=0)
b.stat("CPU", '1 - avg(rate(node_cpu_seconds_total{mode="idle"}[5m]))', "percentunit", decimals=0)
b.stat("Redémarrages de pods (1 h)", "sum(increase(kube_pod_container_status_restarts_total[1h]))", decimals=0,
       thresholds=[{"color": GREEN, "value": None}, {"color": ORANGE, "value": 1}])
b.graph("Mémoire par namespace", [
    ('sum by (namespace) (container_memory_working_set_bytes{container!=""})', "{{namespace}}")], "bytes", stack=True)
b.graph("Les 10 pods qui prennent le plus de mémoire", [
    ('topk(10, sum by (pod) (container_memory_working_set_bytes{container!=""}))', "{{pod}}")], "bytes")
b.graph("Disque libre", [('node_filesystem_avail_bytes{mountpoint="/"}', "/")], "bytes")
# finished Jobs are "not ready" too: look at the phase instead
b.graph("Pods en attente ou en échec", [('sum by (namespace, pod) (kube_pod_status_phase{phase=~"Pending|Failed|Unknown"}) > 0', "{{namespace}}/{{pod}}")])
node = b

for board in (sim, ing, api, node):
    (OUT / f"dashboard-{board.uid.removeprefix('casapulse-')}.yaml").write_text(
        "# generated by scripts/gen_dashboards.py\n" + board.configmap())

RULES = """# basic alerts; the chart already covers pod crash loops, down targets and node pressure
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: casapulse
spec:
  groups:
    - name: casapulse
      rules:
        - alert: GpsFlowStopped
          expr: sum(rate(casapulse_simulator_messages_total[2m])) < 1 or absent(up{job="casapulse/simulator"} == 1)
          for: 2m
          labels: { severity: critical }
          annotations:
            summary: No GPS positions are being sent
            description: The simulator sends less than one position per second, or is not scraped.
        - alert: IngestionStalled
          expr: time() - max(casapulse_ingestion_last_message_timestamp_seconds) > 60 or absent(up{job="casapulse/ingestion"} == 1)
          for: 2m
          labels: { severity: critical }
          annotations:
            summary: Ingestion has not written a position for over a minute
        - alert: ConsumerLagHigh
          expr: sum(casapulse_ingestion_consumer_lag) > 500
          for: 3m
          labels: { severity: warning }
          annotations:
            summary: "Ingestion lag is {{ $value }} messages"
            description: Ingestion reads slower than the simulator writes (scale up to 3 pods).
        - alert: ApiErrorRateHigh
          expr: |
            sum(rate(casapulse_api_http_requests_total{status=~"5.."}[5m]))
              / sum(rate(casapulse_api_http_requests_total[5m])) > 0.05
          for: 5m
          labels: { severity: critical }
          annotations:
            summary: "More than 5% of API requests fail ({{ $value | humanizePercentage }})"
        - alert: ApiLatencyHigh
          expr: histogram_quantile(0.95, sum by (le) (rate(casapulse_api_http_request_duration_seconds_bucket[5m]))) > 0.5
          for: 5m
          labels: { severity: warning }
          annotations:
            summary: "API p95 latency is {{ $value | humanizeDuration }}"
        - alert: ApiDataStale
          expr: max(casapulse_api_data_age_seconds) > 30
          for: 2m
          labels: { severity: warning }
          annotations:
            summary: "The map shows positions {{ $value | humanizeDuration }} old"
        - alert: NodeMemoryLow
          expr: node_memory_MemAvailable_bytes < 1e9
          for: 5m
          labels: { severity: critical }
          annotations:
            summary: "Less than 1 GB of RAM left on the node ({{ $value | humanize1024 }}B)"
"""
(OUT / "alerts.yaml").write_text(RULES)
print("ok", [p.name for p in sorted(OUT.iterdir())])
