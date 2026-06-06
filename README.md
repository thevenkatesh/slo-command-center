# SLO Command Center

`SLO Command Center` is a standalone SRE portfolio project that simulates a reliability control plane for service teams.

It ingests golden-signal metrics, computes multi-window SLO burn rates, correlates degradations into incidents, links regressions to recent deployments, and recommends first-response runbook actions. The project also serves a small dashboard so it is demoable without extra infrastructure.

## Why This Project Works For SRE

- It focuses on error budgets and burn-rate alerting instead of generic dashboards.
- It treats deployments as first-class reliability signals.
- It persists services, metrics, deployments, and incident state in SQLite.
- It includes a Crossplane platform API for self-service provisioning on Kubernetes.
- It is runnable with the Python standard library only.

## Features

- Service registry with availability and latency SLOs
- Rolling burn-rate evaluation across 5, 30, and 60 minute windows
- Incident opening and resolution based on current service health
- Suspected-cause analysis for recent deploys, saturation, and error spikes
- Runbook recommendations for rollback, traffic mitigation, and capacity response
- Built-in demo scenario with multiple services and a realistic regression pattern
- Browser dashboard served from the same process
- Crossplane XRD, composition, provider setup, RBAC, and sample claim

## Quick Start

```bash
cd slo-command-center
PYTHONPATH=src python3 -m slo_command_center --port 8010
```

Then open [http://127.0.0.1:8010](http://127.0.0.1:8010).

Use the `Load Demo Scenario` button to seed data and evaluate the control plane.

## API Highlights

- `GET /health`
- `GET /api/overview`
- `GET /api/services`
- `POST /api/services`
- `POST /api/deployments`
- `POST /api/metrics`
- `POST /api/demo/load`
- `POST /api/evaluate`
- `GET /api/services/{service_id}/report`
- `GET /api/incidents`

## Local Testing

```bash
cd slo-command-center
python3 -m unittest discover -s tests -v
```

## Crossplane Platform API

This repo includes a Crossplane package under `infra/crossplane/` that exposes the app as a self-service `SRECommandCenter` claim. The composition expands a small request into a namespace, config, PVC, deployment, service, pod disruption budget, and network policy through `provider-kubernetes`.

Install the platform API into a cluster that already has Crossplane:

```bash
kubectl apply -k infra/crossplane
kubectl apply -f infra/crossplane/claims/demo-sre-command-center.yaml
```

See `docs/crossplane.md` for the full workflow.

## Project Layout

- `src/slo_command_center/models.py`: domain models and serialization helpers
- `src/slo_command_center/store.py`: SQLite-backed service, metrics, deployment, and incident storage
- `src/slo_command_center/engine.py`: SLO evaluation, burn-rate analysis, and incident synthesis
- `src/slo_command_center/server.py`: dependency-free HTTP server and JSON API
- `src/slo_command_center/demo.py`: seeded portfolio scenario
- `infra/crossplane/`: XRD, composition, provider setup, RBAC, and sample claim
- `docs/architecture.md`: architecture and evaluation flow
- `docs/crossplane.md`: Crossplane platform API workflow
- `docs/linkedin-post.md`: a ready-to-edit LinkedIn post

## Demo Scenario

The built-in scenario creates:

- `checkout-api` with a recent deployment followed by availability and latency regression
- `inventory-api` with mild latency drift
- `payments-worker` with rising saturation

That gives you a realistic incident board instead of empty scaffolding.
