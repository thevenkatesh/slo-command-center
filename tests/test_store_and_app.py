from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from slo_command_center.models import Incident, MetricSample, Service, generate_id, to_timestamp, utc_now
from slo_command_center.server import Application
from slo_command_center.store import ControlPlaneStore


class StoreAndApplicationTest(unittest.TestCase):
    def test_store_round_trip_and_incident_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            store = ControlPlaneStore(Path(tmpdir) / "control-plane.db")
            service = Service(
                service_id="inventory-api",
                display_name="inventory-api",
                team="supply-platform",
                tier="tier-2",
                availability_target=0.995,
                latency_target=0.95,
                latency_threshold_ms=400,
                description="Inventory service.",
            )
            store.upsert_service(service)
            store.add_metrics(
                [
                    MetricSample(
                        sample_id=generate_id("met"),
                        service_id="inventory-api",
                        recorded_at=to_timestamp(utc_now()),
                        window_minutes=5,
                        requests=1200,
                        errors=6,
                        latency_p95_ms=260,
                        saturation=0.52,
                        traffic_rps=220.0,
                    )
                ]
            )

            incident = Incident(
                incident_id=generate_id("inc"),
                service_id="inventory-api",
                service_name="inventory-api",
                severity="medium",
                status="open",
                summary="Inventory is degraded.",
                suspected_cause="Synthetic test",
                opened_at=to_timestamp(),
                updated_at=to_timestamp(),
                objectives=["availability"],
                recommended_actions=["Inspect upstream dependency behavior."],
            )
            store.save_incident(incident)

            self.assertEqual(len(store.list_services()), 1)
            self.assertEqual(len(store.list_open_incidents()), 1)

            store.resolve_open_incident("inventory-api", to_timestamp())
            self.assertEqual(len(store.list_open_incidents()), 0)

    def test_demo_endpoint_populates_overview(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            app = Application(store=ControlPlaneStore(Path(tmpdir) / "control-plane.db"))

            load_response = app.handle("POST", "/api/demo/load", body=b"{}")
            self.assertEqual(load_response.status_code, 201)

            overview_response = app.handle("GET", "/api/overview")
            payload = json.loads(overview_response.body.decode("utf-8"))

            self.assertEqual(payload["summary"]["service_count"], 3)
            self.assertGreaterEqual(payload["summary"]["open_incidents"], 1)
            self.assertTrue(any(report["service"]["service_id"] == "checkout-api" for report in payload["reports"]))

    def test_service_report_endpoint_returns_current_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            store = ControlPlaneStore(Path(tmpdir) / "control-plane.db")
            app = Application(store=store)
            service = Service(
                service_id="payments-worker",
                display_name="payments-worker",
                team="payments-platform",
                tier="tier-1",
                availability_target=0.995,
                latency_target=0.9,
                latency_threshold_ms=300,
                description="Async payment worker.",
            )
            store.upsert_service(service)
            now = utc_now()
            store.add_metrics(
                [
                    MetricSample(
                        sample_id=generate_id("met"),
                        service_id="payments-worker",
                        recorded_at=to_timestamp(now - timedelta(minutes=(60 - (index * 5)))),
                        window_minutes=5,
                        requests=900,
                        errors=2,
                        latency_p95_ms=220,
                        saturation=0.44,
                        traffic_rps=95.0,
                    )
                    for index in range(13)
                ]
            )

            response = app.handle("GET", "/api/services/payments-worker/report")
            payload = json.loads(response.body.decode("utf-8"))

            self.assertEqual(response.status_code, 200)
            self.assertEqual(payload["report"]["service"]["service_id"], "payments-worker")
            self.assertEqual(payload["report"]["status"], "healthy")


if __name__ == "__main__":
    unittest.main()
