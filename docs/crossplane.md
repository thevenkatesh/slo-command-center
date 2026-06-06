# Crossplane Platform API

This repo includes a Crossplane package that turns the SLO Command Center into a self-service platform API.

Platform users create a small claim:

```yaml
apiVersion: platform.sre.dev/v1alpha1
kind: SRECommandCenter
metadata:
  name: demo-command-center
  namespace: default
spec:
  parameters:
    namespace: sre-command-center-demo
    image: ghcr.io/example/slo-command-center:0.1.0
    replicas: 2
    servicePort: 8010
    storageSize: 2Gi
    environment: demo
    team: platform-sre
```

Crossplane expands that claim into Kubernetes infrastructure:

- Namespace
- Runtime ConfigMap
- PersistentVolumeClaim
- Deployment with probes and resource limits
- ClusterIP Service
- PodDisruptionBudget
- NetworkPolicy

## Prerequisites

- A Kubernetes cluster
- Crossplane installed in the cluster
- `kubectl` access with permission to install XRDs, providers, functions, and RBAC
- A container image published for this app

The package installs:

- `provider-kubernetes`
- `function-patch-and-transform`

## Install

```bash
kubectl apply -k infra/crossplane
```

Wait for Crossplane packages to become healthy:

```bash
kubectl get providers
kubectl get functions
```

Then create a claim:

```bash
kubectl apply -f infra/crossplane/claims/demo-sre-command-center.yaml
```

Inspect the composite and composed resources:

```bash
kubectl get srecommandcenters.platform.sre.dev -A
kubectl get xsrecommandcenters.platform.sre.dev
kubectl get objects.kubernetes.crossplane.io
```

Port-forward the service:

```bash
kubectl -n sre-command-center-demo port-forward svc/slo-command-center 8010:8010
```

Open `http://127.0.0.1:8010`.

## Why Crossplane Fits This Project

This is a stronger SRE portfolio story than a plain Kubernetes manifest because it demonstrates platform engineering ownership:

- developers request a reliability tool through a small claim
- platform engineers own the composition and guardrails
- runtime posture is encoded once and reused
- drift is reconciled continuously by Crossplane
- the same API can later compose cloud resources, Prometheus rules, Grafana dashboards, or alert routes

