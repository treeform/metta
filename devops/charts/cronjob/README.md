# Datadog Metrics Collector CronJob

Runs the Datadog metrics collectors every 15 minutes and pushes metrics to Datadog.

## What it does

Collects GitHub repository metrics using the modular collector architecture:

- Pull request metrics (open, merged, closed, cycle time, stale PRs, review coverage)
- Branch metrics (active branch count)
- Commit & code metrics (commits, hotfixes, reverts, lines added/deleted, files changed)
- CI/CD metrics (workflow runs, failures, duration percentiles)
- Developer metrics (active developers, commits per developer)

**Total: 25 metrics** - See `devops/datadog/docs/CI_CD_METRICS.md` for complete catalog

## Deploy

### Production Deployment

Deployed via ArgoCD. Application definitions live in `devops/argocd/app-manifests/values.yaml`.

Changes merged to `main` are automatically synced by ArgoCD.

### Development/Testing Deployment

For testing new collectors or configurations, deploy a `-dev` copy alongside production.
See `devops/charts/CRONJOB_DEV_WORKFLOW.md` for the full workflow.

**Note**: Services suffixed with `-dev` are safe to destroy and clean up.

## Add a new collector

To add another collector (e.g., AWS infrastructure metrics):

1. **Create your collector** following the modular architecture:
   - See `devops/datadog/docs/ADDING_NEW_COLLECTOR.md` for step-by-step guide
   - Create `devops/datadog/collectors/aws/collector.py` extending `BaseCollector`
   - Implement `collect_metrics()` method

2. **Create Dockerfile** defining the command to run:

   ```dockerfile
   FROM python:3.11-slim
   # ... dependencies setup ...
   CMD ["python", "devops/datadog/run_collector.py", "aws", "--push"]
   ```

3. **Add to `devops/argocd/app-manifests/values.yaml`**:
   ```yaml
   - name: aws-collector-cronjob
     namespace: monitoring
     source:
       repoURL: git@github.com:Metta-AI/metta.git
       path: devops/charts/cronjob
       helm:
         valuesObject:
           schedule: '*/15 * * * *'
           image:
             name: 'aws-collector'
           datadog:
             service: 'aws-collector'
   ```

That's it! One chart, multiple collectors with different schedules. Commands come from Dockerfiles.

## Configuration

Edit `values.yaml`:

- `schedule`: Cron schedule (default: every 15 minutes)
- `image.name`: Docker image name to run
- `resources`: CPU/memory limits
- `datadog.env`: Environment tag for metrics

Note: Commands are defined in Dockerfile CMD, not in Helm values. All cronjobs share the same IAM role and RBAC
permissions for simplicity.

## Troubleshooting

Check logs:

```bash
kubectl logs -n monitoring -l app.kubernetes.io/name=dashboard-cronjob --tail=100
```

View job history:

```bash
kubectl get jobs -n monitoring --sort-by=.metadata.creationTimestamp
```
