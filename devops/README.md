# Metta AI Devops

Scripts and infrastructure for setting up development environments, launching cloud jobs, and managing production systems.

Ensure you've run through installation as described in the primary README.

## Components

- [SkyPilot](./skypilot/README.md) — cloud GPU orchestration for training jobs and sandboxes
- [Terraform](./tf/README.md) — AWS infrastructure as code (managed via Spacelift)
- [Charts](./charts/) — Helm charts for EKS deployments, managed by ArgoCD
- [ArgoCD](./argocd/) / [bootstrap](./argocd-bootstrap/) — ArgoCD installation and app-of-apps config
- [App Manifests](./app-manifests/) — umbrella chart wiring charts to ArgoCD
- [Datadog](./datadog/) — monitors, dashboards, and synthetics as code
- [Mettabox](./mettabox/README.md) — bare-metal GPU machine management
