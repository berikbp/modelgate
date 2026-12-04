import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from app.metrics import add_metrics


def samples(client):
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain; version=")
    return [s for family in text_string_to_metric_families(response.text) for s in family.samples]


def test_metrics_count_traffic_and_observe_duration():
    app = FastAPI()
    add_metrics(app)

    @app.get("/healthz")
    def health():
        return {"status": "healthy"}

    client = TestClient(app)
    for _ in range(20):
        assert client.get("/healthz").status_code == 200
    result = samples(client)
    count = next(s.value for s in result if s.name == "http_requests_total" and s.labels["route"] == "/healthz")
    observed = next(s.value for s in result if s.name == "http_request_duration_seconds_count" and s.labels["route"] == "/healthz")
    assert count == observed == 20
    assert any(s.name == "http_request_duration_seconds_bucket" and s.labels.get("le") == "+Inf" for s in result)
    client.get("/healthz")
    assert next(s.value for s in samples(client) if s.name == "http_requests_total" and s.labels["route"] == "/healthz") == 21


def test_route_templates_and_unknown_paths_have_bounded_labels(capsys):
    app = FastAPI()
    add_metrics(app)

    @app.get("/items/{item_id}")
    def item(item_id: str):
        return {"id": item_id}

    client = TestClient(app)
    for n in range(20):
        client.get(f"/items/{n}?private=never-log-this")
        client.get(f"/missing-{n}")
    result = samples(client)
    assert {s.labels["route"] for s in result if "route" in s.labels} == {"/items/{item_id}", "unmatched"}
    logs = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert "never-log-this" not in json.dumps(logs)
    assert any(log["route"] == "unmatched" and log["status"] == 404 for log in logs)


def test_unhandled_errors_are_counted_and_logged(capsys):
    app = FastAPI()
    add_metrics(app)

    @app.get("/broken")
    def broken():
        raise RuntimeError("example failure")

    client = TestClient(app, raise_server_exceptions=False)
    assert client.get("/broken").status_code == 500
    result = samples(client)
    assert any(s.name == "http_requests_total" and s.labels == {"method": "GET", "route": "/broken", "code": "500"} and s.value == 1 for s in result)
    logs = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert any(log["route"] == "/broken" and log["status"] == 500 for log in logs)
