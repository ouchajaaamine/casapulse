from prometheus_client import Counter, Gauge, Histogram

MESSAGES = Counter("casapulse_ingestion_messages_total", "Kafka messages read", ["result"])
UPSERTED = Counter("casapulse_ingestion_upserted_total", "Positions written to PostGIS")
ARCHIVED = Counter("casapulse_ingestion_archived_rows_total", "Rows written to S3 as Parquet")
UPSERT_SECONDS = Histogram("casapulse_ingestion_upsert_seconds", "Time to write one batch to PostGIS",
                           buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2))
ARCHIVE_SECONDS = Histogram("casapulse_ingestion_archive_seconds", "Time to write one Parquet batch to S3",
                            buckets=(0.1, 0.25, 0.5, 1, 2, 5, 10, 30))
LAG = Gauge("casapulse_ingestion_consumer_lag", "Messages in Kafka not read yet", ["partition"])
LAST_MESSAGE = Gauge("casapulse_ingestion_last_message_timestamp_seconds", "When the newest batch was processed")


def update_lag(consumer):
    """Lag per assigned partition: newest offset in Kafka minus our read position."""
    for tp in consumer.assignment():
        _low, high = consumer.get_watermark_offsets(tp, timeout=2, cached=False)
        pos = consumer.position([tp])[0].offset
        LAG.labels(str(tp.partition)).set(max(0, high - pos) if pos >= 0 else high)
