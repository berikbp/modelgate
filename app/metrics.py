"""Request metrics with bounded route labels and one JSON log per request."""

import json
import sys
import threading
from time import perf_counter

from fastapi import FastAPI, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_LOG_LOCK = threading.Lock()


class RequestMetrics:
    def __init__(self, app: ASGIApp, requests: Counter, duration: Histogram):
        self.app = app
        self.requests = requests
        self.duration = duration

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        started = perf_counter()
        status = 500

        async def record_status(message: Message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, record_status)
        finally:
            seconds = perf_counter() - started
            # Routing has finished: use the template, never the raw URL or query.
            route = getattr(scope.get("route"), "path", "unmatched")
            method = scope["method"]
            if method not in {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT"}:
                method = "OTHER"
            self.requests.labels(method, route, str(status)).inc()
            self.duration.labels(method, route).observe(seconds)
            line = json.dumps({
                "level": "error" if status >= 500 else "info",
                "msg": "request",
                "method": method,
                "route": route,
                "status": status,
                "duration_s": round(seconds, 6),
            })
            with _LOG_LOCK:
                sys.stdout.write(line + "\n")
                sys.stdout.flush()


def add_metrics(app: FastAPI):
    # Each application owns its registry, including in tests and reloads.
    registry = CollectorRegistry()
    requests = Counter(
        "http_requests_total", "Requests served by method, route and status code.",
        ["method", "route", "code"], registry=registry,
    )
    duration = Histogram(
        "http_request_duration_seconds", "Time to answer a request in seconds.",
        ["method", "route"], registry=registry,
    )
    app.add_middleware(RequestMetrics, requests=requests, duration=duration)

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(generate_latest(registry), headers={"Content-Type": CONTENT_TYPE_LATEST})
