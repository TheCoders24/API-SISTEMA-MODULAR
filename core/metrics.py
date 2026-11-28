"""Métricas Prometheus de la API."""

import time

from fastapi import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

REQUESTS = Counter(
    "api_requests_total", "Peticiones HTTP totales", ["method", "status"]
)
LATENCY = Histogram(
    "api_request_duration_seconds", "Duración de peticiones", ["method"]
)


def observe_request(method: str, status_code: int, duracion: float) -> None:
    REQUESTS.labels(method=method, status=str(status_code)).inc()
    LATENCY.labels(method=method).observe(duracion)


def prometheus_response() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
