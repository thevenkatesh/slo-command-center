from __future__ import annotations

from datetime import timedelta

from slo_command_center.models import Deployment, MetricSample, Service, generate_id, to_timestamp, utc_now
from slo_command_center.store import ControlPlaneStore


def load_demo_scenario(store: ControlPlaneStore) -> dict[str, int]:
    store.reset()

    services = [
        Service(
            service_id="checkout-api",
            display_name="checkout-api",
            team="commerce-sre",
            tier="tier-1",
            availability_target=0.999,
            latency_target=0.95,
            latency_threshold_ms=350,
            description="Handles cart checkout and order placement.",
        ),
        Service(
            service_id="inventory-api",
            display_name="inventory-api",
            team="supply-platform",
            tier="tier-2",
            availability_target=0.995,
            latency_target=0.95,
            latency_threshold_ms=400,
            description="Serves stock availability and reservation calls.",
        ),
        Service(
            service_id="payments-worker",
            display_name="payments-worker",
            team="payments-platform",
            tier="tier-1",
            availability_target=0.995,
            latency_target=0.9,
            latency_threshold_ms=300,
            description="Processes asynchronous payment reconciliation jobs.",
        ),
    ]

    for service in services:
        store.upsert_service(service)

    now = utc_now()
    deployments = [
        Deployment(
            deployment_id=generate_id("dep"),
            service_id="checkout-api",
            version="2026.06.06-rc1",
            change_ref="git:9e2f5c1",
            actor="release-bot",
            started_at=to_timestamp(now - timedelta(minutes=25)),
        ),
        Deployment(
            deployment_id=generate_id("dep"),
            service_id="inventory-api",
            version="2026.06.05-1",
            change_ref="git:b28d120",
            actor="release-bot",
            started_at=to_timestamp(now - timedelta(hours=4)),
        ),
        Deployment(
            deployment_id=generate_id("dep"),
            service_id="payments-worker",
            version="2026.06.04-2",
            change_ref="git:0fce311",
            actor="release-bot",
            started_at=to_timestamp(now - timedelta(hours=6)),
        ),
    ]

    for deployment in deployments:
        store.add_deployment(deployment)

    samples: list[MetricSample] = []
    for index in range(13):
        recorded_at = to_timestamp(now - timedelta(minutes=(60 - (index * 5))))

        checkout_errors = 8 if index < 8 else 140 + (index * 4)
        checkout_latency = 180 if index < 8 else 650 + (index * 12)
        checkout_saturation = 0.42 if index < 8 else min(0.96, 0.78 + (index * 0.02))
        samples.append(
            MetricSample(
                sample_id=generate_id("met"),
                service_id="checkout-api",
                recorded_at=recorded_at,
                window_minutes=5,
                requests=2600,
                errors=checkout_errors,
                latency_p95_ms=checkout_latency,
                saturation=checkout_saturation,
                traffic_rps=430.0,
            )
        )

        inventory_latency = 240 if index < 10 else 360 + ((index - 10) * 10)
        samples.append(
            MetricSample(
                sample_id=generate_id("met"),
                service_id="inventory-api",
                recorded_at=recorded_at,
                window_minutes=5,
                requests=1900,
                errors=4,
                latency_p95_ms=inventory_latency,
                saturation=0.48 if index < 10 else 0.66,
                traffic_rps=310.0,
            )
        )

        payment_saturation = 0.55 if index < 9 else min(0.94, 0.72 + ((index - 8) * 0.05))
        payment_latency = 210 if index < 9 else 258 + ((index - 8) * 6)
        samples.append(
            MetricSample(
                sample_id=generate_id("met"),
                service_id="payments-worker",
                recorded_at=recorded_at,
                window_minutes=5,
                requests=900,
                errors=3,
                latency_p95_ms=payment_latency,
                saturation=payment_saturation,
                traffic_rps=95.0,
            )
        )

    inserted = store.add_metrics(samples)
    return {
        "services": len(services),
        "deployments": len(deployments),
        "metrics": inserted,
    }
