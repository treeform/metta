This directory contains helm charts that are used in the Metta project.

## Configuration

Make sure your `~/.kube/config` is configured.

Install necessary tools with `./devops/macos/setup_machine.py --devops`.

## Deployment

All charts are deployed via ArgoCD. Application definitions live in `devops/argocd/app-manifests/values.yaml`.

- Apps pointing to this repo auto-sync when changes are merged to `main`.
- Apps with `automated: null` require manual sync via ArgoCD UI/CLI.

To update a chart, edit it and merge to `main`. ArgoCD picks up the changes automatically.

For manual sync:

```bash
argocd app sync <app-name>
```
