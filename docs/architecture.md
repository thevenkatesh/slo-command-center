# Architecture

## Components

- `server.py` exposes a small REST API and serves the dashboard.
- `store.py` persists state in SQLite with thread-safe access.
- `engine.py` computes SLO status, burn rates, incident severity, and runbook actions.
- `demo.py` seeds a realistic outage timeline for local demos and screenshots.
- `infra/crossplane` defines the platform API that provisions the command center on Kubernetes.

## Data Flow

1. Services are registered with availability and latency objectives.
2. Metrics arrive as aggregated five-minute windows with requests, errors, latency, and saturation.
3. Deployments are recorded separately and treated as reliability context.
4. The engine evaluates rolling windows at 5, 30, and 60 minutes.
5. If burn rates or saturation cross thresholds, an incident is opened or updated.
6. The API returns a fleet overview that the dashboard renders.

## Crossplane Flow

1. Platform engineers install the `XSRECommandCenter` XRD and Kubernetes composition.
2. A team creates an `SRECommandCenter` claim with image, namespace, replica, storage, and ownership parameters.
3. Crossplane renders provider-kubernetes `Object` resources through the patch-and-transform function.
4. `provider-kubernetes` reconciles the namespace, config, PVC, deployment, service, PDB, and network policy.
5. Ongoing drift is reconciled by Crossplane instead of relying on one-time manifest application.

## Reliability Logic

- Availability burn rate uses `observed error rate / allowed error rate`.
- Latency burn rate uses `non-compliant windows / allowed non-compliant windows`.
- Severity is driven by the highest burn-rate window across objectives.
- Suspected cause prioritizes recent deployments, then capacity pressure, then raw error spikes.
- Recommended actions are generated from the symptom pattern so the output reads like a first-response checklist.

## Why SQLite

SQLite keeps the repo portable while still demonstrating durable incident and telemetry state. That makes the project stronger than a purely in-memory demo but avoids external setup.
