from __future__ import annotations

import sys
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from slo_command_center.engine import ReliabilityEngine
from slo_command_center.models import Deployment, MetricSample, Service, generate_id, to_timestamp, utc_now


class ReliabilityEngineTest(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = ReliabilityEngine()
        self.service = Service(
            service_id="checkout-api",
            display_name="checkout-api",
            team="commerce-sre",
            tier="tier-1",
            availability_target=0.999,
            latency_target=0.95,
            latency_threshold_ms=350,
            description="Checkout requests.",
        )

    def test_detects_recent_deploy_regression(self) -> None:
        now = utc_now()
        metrics = []
        for index in range(13):
            recorded_at = to_timestamp(now - timedelta(minutes=(60 - (index * 5))))
            metrics.append(
                MetricSample(
                    sample_id=generate_id("met"),
                    service_id="checkout-api",
                    recorded_at=recorded_at,
                    window_minutes=5,
                    requests=2400,
                    errors=6 if index < 8 else 180,
                    latency_p95_ms=170 if index < 8 else 720,
                    saturation=0.44 if index < 8 else 0.93,
                    traffic_rps=400.0,
                )
            )

        deployments = [
            Deployment(
                deployment_id=generate_id("dep"),
                service_id="checkout-api",
                version="2026.06.06-rc1",
                change_ref="git:abc1234",
                actor="release-bot",
                started_at=to_timestamp(now - timedelta(minutes=20)),
            )
        ]

        report = self.engine.evaluate_service(self.service, metrics, deployments)

        self.assertEqual(report.status, "degraded")
        self.assertIn(report.severity, {"critical", "high"})
        self.assertEqual(report.recent_deployment_version, "2026.06.06-rc1")
        self.assertIn("recent deployment", report.suspected_cause.lower())
        self.assertTrue(any("rollback" in action.lower() for action in report.recommended_actions))

    def test_keeps_healthy_service_normal(self) -> None:
        now = utc_now()
        metrics = [
            MetricSample(
                sample_id=generate_id("met"),
                service_id="checkout-api",
                recorded_at=to_timestamp(now - timedelta(minutes=(60 - (index * 5)))),
                window_minutes=5,
                requests=2000,
                errors=1,
                latency_p95_ms=180,
                saturation=0.41,
                traffic_rps=320.0,
            )
            for index in range(13)
        ]

        report = self.engine.evaluate_service(self.service, metrics, [])

        self.assertEqual(report.status, "healthy")
        self.assertEqual(report.severity, "normal")
        self.assertIn("No active regression", report.suspected_cause)


if __name__ == "__main__":
    unittest.main()
