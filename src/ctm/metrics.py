"""Prometheus metrics of the application itself (scraped at /metrics)."""
from prometheus_client import Counter, Gauge, Histogram

COLLECTOR_SAMPLES = Counter("ctm_collector_samples_total", "Samples read by adapters", ["adapter"])
COLLECTOR_ERRORS = Counter("ctm_collector_errors_total", "Failed adapter reads", ["adapter"])
WORKER_RUNS = Counter("ctm_worker_runs_total", "Worker job runs", ["job", "status"])
WORKER_LEADER = Gauge("ctm_worker_is_leader", "1 if this worker replica holds the leader lease")
INGEST_ROWS = Counter("ctm_ingest_rows_total", "Usage rows ingested", ["kind"])
API_LATENCY = Histogram("ctm_api_request_seconds", "API latency", ["route", "method"])


def serve(port: int) -> None:
    """Expose the metrics of a collector or worker process (the API serves /metrics itself)."""
    if port:
        from prometheus_client import start_http_server
        start_http_server(port)
