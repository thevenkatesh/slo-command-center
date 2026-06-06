# LinkedIn Post Draft

Built a new SRE portfolio project: `SLO Command Center`.

It is a lightweight reliability control plane that:

- ingests golden-signal metrics
- evaluates SLO burn rates across multiple windows
- correlates degradations into incidents
- links regressions to recent deployments
- recommends first-response runbook actions
- ships a Crossplane API for self-service Kubernetes provisioning

I kept the runtime dependency-light with Python's standard library plus SQLite, then added a dashboard, seeded demo scenario, Dockerfile, and Crossplane package so the system is easy to run, deploy, and explain.

What I wanted to show:

- practical error-budget thinking
- incident automation beyond static monitoring
- deployment-aware reliability analysis
- Crossplane-powered self-service infrastructure APIs
- clean, demoable engineering for small teams

Next iteration ideas:

- PagerDuty or Slack hooks
- Prometheus remote-write ingestion
- canary-aware rollback automation
- per-team alert routing and ownership policies
