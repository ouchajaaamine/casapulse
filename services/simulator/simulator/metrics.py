from prometheus_client import Counter, Gauge

MESSAGES = Counter("casapulse_simulator_messages_total", "Positions sent to Kafka", ["line"])
DELIVERY_ERRORS = Counter("casapulse_simulator_delivery_errors_total", "Positions Kafka did not accept")
VEHICLES = Gauge("casapulse_simulator_vehicles", "Simulated vehicles", ["line", "state"])
