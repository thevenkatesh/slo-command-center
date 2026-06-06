from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from slo_command_center.demo import load_demo_scenario
from slo_command_center.engine import ReliabilityEngine
from slo_command_center.models import (
    Deployment,
    MetricSample,
    Service,
    generate_id,
    to_timestamp,
)
from slo_command_center.store import ControlPlaneStore


@dataclass(slots=True)
class AppResponse:
    status_code: int
    headers: dict[str, str]
    body: bytes


class Application:
    def __init__(self, store: ControlPlaneStore | None = None) -> None:
        self.store = store or ControlPlaneStore()
        self.engine = ReliabilityEngine()
        self._dashboard_path = Path(__file__).with_name("dashboard.html")

    def handle(
        self,
        method: str,
        raw_path: str,
        headers: dict[str, str] | None = None,
        body: bytes = b"",
    ) -> AppResponse:
        parsed = urlparse(raw_path)
        path = parsed.path

        try:
            if method == "GET" and path == "/":
                return self._html(self._dashboard_path.read_text(encoding="utf-8"))
            if method == "GET" and path == "/health":
                return self._json({"status": "ok"})
            if method == "GET" and path == "/api/services":
                return self._json({"services": [service.to_dict() for service in self.store.list_services()]})
            if method == "GET" and path == "/api/overview":
                reports, incidents = self._evaluate_all()
                return self._json(self._overview_payload(reports, incidents))
            if method == "GET" and path == "/api/incidents":
                return self._json({"incidents": [incident.to_dict() for incident in self.store.list_open_incidents()]})
            if method == "POST" and path == "/api/services":
                payload = self._load_json(body)
                service = self._service_from_payload(payload)
                self.store.upsert_service(service)
                return self._json({"service": service.to_dict()}, status=HTTPStatus.CREATED)
            if method == "POST" and path == "/api/deployments":
                payload = self._load_json(body)
                deployment = self._deployment_from_payload(payload)
                self.store.add_deployment(deployment)
                return self._json({"deployment": deployment.to_dict()}, status=HTTPStatus.CREATED)
            if method == "POST" and path == "/api/metrics":
                payload = self._load_json(body)
                samples = self._metrics_from_payload(payload)
                inserted = self.store.add_metrics(samples)
                return self._json({"accepted": inserted}, status=HTTPStatus.ACCEPTED)
            if method == "POST" and path == "/api/demo/load":
                counts = load_demo_scenario(self.store)
                reports, incidents = self._evaluate_all()
                return self._json(
                    {
                        "loaded": counts,
                        "overview": self._overview_payload(reports, incidents),
                    },
                    status=HTTPStatus.CREATED,
                )
            if method == "POST" and path == "/api/evaluate":
                reports, incidents = self._evaluate_all()
                return self._json(self._overview_payload(reports, incidents))
            if method == "GET" and path.startswith("/api/services/") and path.endswith("/report"):
                service_id = path[len("/api/services/") : -len("/report")].strip("/")
                return self._json({"report": self._evaluate_service(service_id).to_dict()})
        except ValueError as exc:
            return self._json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)

        return self._json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    def _evaluate_all(self):
        reports = [self._evaluate_service(service.service_id) for service in self.store.list_services()]
        incidents = self.store.list_open_incidents()
        return reports, incidents

    def _evaluate_service(self, service_id: str):
        service = self.store.get_service(service_id)
        if service is None:
            raise ValueError(f"Unknown service '{service_id}'.")
        metrics = self.store.list_metrics(service_id)
        deployments = self.store.list_deployments(service_id)
        report = self.engine.evaluate_service(service, metrics, deployments)
        existing = self.store.get_open_incident(service_id)
        incident = self.engine.build_incident(report, existing)
        if incident is None:
            if existing is not None:
                self.store.resolve_open_incident(service_id, report.evaluated_at)
        else:
            self.store.save_incident(incident)
        return report

    def _overview_payload(self, reports, incidents):
        healthy_services = sum(1 for report in reports if report.status == "healthy")
        critical_incidents = sum(1 for incident in incidents if incident.severity == "critical")
        return {
            "generated_at": to_timestamp(),
            "summary": {
                "service_count": len(reports),
                "open_incidents": len(incidents),
                "critical_incidents": critical_incidents,
                "healthy_services": healthy_services,
            },
            "reports": [report.to_dict() for report in reports],
            "incidents": [incident.to_dict() for incident in incidents],
        }

    def _service_from_payload(self, payload: dict[str, Any]) -> Service:
        required = [
            "service_id",
            "display_name",
            "team",
            "tier",
            "availability_target",
            "latency_target",
            "latency_threshold_ms",
            "description",
        ]
        self._require_fields(payload, required)
        return Service(
            service_id=str(payload["service_id"]),
            display_name=str(payload["display_name"]),
            team=str(payload["team"]),
            tier=str(payload["tier"]),
            availability_target=float(payload["availability_target"]),
            latency_target=float(payload["latency_target"]),
            latency_threshold_ms=int(payload["latency_threshold_ms"]),
            description=str(payload["description"]),
        )

    def _deployment_from_payload(self, payload: dict[str, Any]) -> Deployment:
        required = ["service_id", "version", "change_ref", "actor"]
        self._require_fields(payload, required)
        if self.store.get_service(str(payload["service_id"])) is None:
            raise ValueError(f"Unknown service '{payload['service_id']}'.")
        return Deployment(
            deployment_id=generate_id("dep"),
            service_id=str(payload["service_id"]),
            version=str(payload["version"]),
            change_ref=str(payload["change_ref"]),
            actor=str(payload["actor"]),
            started_at=str(payload.get("started_at") or to_timestamp()),
        )

    def _metrics_from_payload(self, payload: dict[str, Any]) -> list[MetricSample]:
        samples = payload.get("samples", [payload])
        parsed: list[MetricSample] = []
        for sample_payload in samples:
            required = [
                "service_id",
                "recorded_at",
                "window_minutes",
                "requests",
                "errors",
                "latency_p95_ms",
                "saturation",
                "traffic_rps",
            ]
            self._require_fields(sample_payload, required)
            if self.store.get_service(str(sample_payload["service_id"])) is None:
                raise ValueError(f"Unknown service '{sample_payload['service_id']}'.")
            parsed.append(
                MetricSample(
                    sample_id=generate_id("met"),
                    service_id=str(sample_payload["service_id"]),
                    recorded_at=str(sample_payload["recorded_at"]),
                    window_minutes=int(sample_payload["window_minutes"]),
                    requests=int(sample_payload["requests"]),
                    errors=int(sample_payload["errors"]),
                    latency_p95_ms=float(sample_payload["latency_p95_ms"]),
                    saturation=float(sample_payload["saturation"]),
                    traffic_rps=float(sample_payload["traffic_rps"]),
                )
            )
        return parsed

    @staticmethod
    def _require_fields(payload: dict[str, Any], fields: list[str]) -> None:
        missing = [field for field in fields if field not in payload]
        if missing:
            raise ValueError(f"Missing required fields: {', '.join(missing)}")

    @staticmethod
    def _load_json(body: bytes) -> dict[str, Any]:
        if not body:
            return {}
        try:
            payload = json.loads(body.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError("Malformed JSON payload.") from exc
        if not isinstance(payload, dict):
            raise ValueError("JSON body must be an object.")
        return payload

    @staticmethod
    def _json(payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> AppResponse:
        return AppResponse(
            status_code=int(status),
            headers={"Content-Type": "application/json; charset=utf-8"},
            body=json.dumps(payload).encode("utf-8"),
        )

    @staticmethod
    def _html(content: str) -> AppResponse:
        return AppResponse(
            status_code=int(HTTPStatus.OK),
            headers={"Content-Type": "text/html; charset=utf-8"},
            body=content.encode("utf-8"),
        )


class ControlPlaneHandler(BaseHTTPRequestHandler):
    application: Application

    def do_GET(self) -> None:
        self._dispatch()

    def do_POST(self) -> None:
        self._dispatch()

    def _dispatch(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length else b""
        response = self.application.handle(
            method=self.command,
            raw_path=self.path,
            headers={key: value for key, value in self.headers.items()},
            body=body,
        )
        self.send_response(response.status_code)
        for key, value in response.headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(response.body)))
        self.end_headers()
        self.wfile.write(response.body)

    def log_message(self, format: str, *args) -> None:
        return


def run_server(host: str, port: int, db_path: str) -> None:
    application = Application(store=ControlPlaneStore(db_path))
    ControlPlaneHandler.application = application
    server = ThreadingHTTPServer((host, port), ControlPlaneHandler)
    print(f"SLO Command Center listening on http://{host}:{port}")
    server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the SLO Command Center server.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8010, type=int)
    parser.add_argument("--db-path", default="slo-command-center.db")
    args = parser.parse_args()
    run_server(host=args.host, port=args.port, db_path=args.db_path)

