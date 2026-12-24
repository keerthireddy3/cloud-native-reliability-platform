import os
import time

from flask import Flask, jsonify, request, Response
from prometheus_client import (
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
    multiprocess,
)


app = Flask(__name__)

registry = CollectorRegistry()
if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
    multiprocess.MultiProcessCollector(registry)
    metric_registry = None
else:
    metric_registry = registry

HTTP_REQUESTS = Counter(
    "http_requests",
    "Total HTTP requests",
    ("method", "endpoint", "status"),
    registry=metric_registry,
)
HTTP_REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ("method", "endpoint"),
    registry=metric_registry,
)
HTTP_ERRORS = Counter(
    "http_errors",
    "Total HTTP error responses",
    ("method", "endpoint", "status"),
    registry=metric_registry,
)


@app.before_request
def start_request_timer():
    request.prometheus_start_time = time.perf_counter()


@app.after_request
def record_request_metrics(response):
    endpoint = request.url_rule.rule if request.url_rule else "unknown"
    method = request.method
    status = str(response.status_code)
    duration = time.perf_counter() - request.prometheus_start_time

    HTTP_REQUESTS.labels(method, endpoint, status).inc()
    HTTP_REQUEST_DURATION.labels(method, endpoint).observe(duration)
    if response.status_code >= 400:
        HTTP_ERRORS.labels(method, endpoint, status).inc()

    return response


@app.get("/")
def home():
    return jsonify(message="Cloud Native Reliability Platform")


@app.get("/health")
def health():
    return jsonify(status="healthy"), 200


@app.get("/metrics")
def metrics():
    return Response(
        generate_latest(registry),
        content_type="text/plain; version=0.0.4; charset=utf-8",
    )


if __name__ == "__main__":
    app.run(port=5000)