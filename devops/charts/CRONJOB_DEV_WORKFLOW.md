# Dev Cronjob Workflow

Quick guide for deploying and cleaning up dev cronjob instances.

## Deploy Dev Cronjob

1. **Add a dev entry** in `devops/argocd/app-manifests/values.yaml`:

   ```yaml
   - name: pr-similarity-cache-cronjob-dev
     namespace: monitoring
     source:
       repoURL: git@github.com:Metta-AI/metta.git
       path: devops/charts/cronjob
       helm:
         valuesObject:
           schedule: '*/5 * * * *' # Every 5 minutes for testing
           datadog:
             service: pr-similarity-cache-refresh-dev
             env: dev
   ```

2. **Commit and push** to your feature branch:

   ```bash
   git add devops/argocd/app-manifests/values.yaml
   git commit -m "chore: enable dev cronjob for testing"
   git push
   ```

3. **Sync via ArgoCD**:

   ```bash
   argocd app sync app-of-apps # create the cronjob app
   argocd app sync pr-similarity-cache-cronjob-dev # sync the cronjob app if auto-sync is not enabled
   ```

4. **Monitor deployment**:

   ```bash
   kubectl get cronjobs -n monitoring | grep dev
   kubectl get jobs -n monitoring | grep dev
   kubectl logs -n monitoring job/<job-name>
   ```

5. **Manually trigger a run** (optional - don't wait for schedule):
   ```bash
   kubectl create job -n monitoring test-run --from=cronjob/pr-similarity-cache-cronjob-dev
   kubectl logs -n monitoring job/test-run -f
   ```

## Remove Dev Cronjob

1. **Remove the dev entry** from `devops/argocd/app-manifests/values.yaml`.

2. **Commit and push** to your branch (or merge to main):

   ```bash
   git add devops/argocd/app-manifests/values.yaml
   git commit -m "chore: remove dev cronjob"
   git push
   ```

3. **Delete the ArgoCD app** (ArgoCD won't auto-delete removed entries):
   ```bash
   argocd app delete pr-similarity-cache-cronjob-dev
   ```

> **Note**: Removing the entry from `values.yaml` prevents ArgoCD from managing it, but the K8s resources must be
> explicitly deleted via `argocd app delete`.

## Why This Pattern?

- **ArgoCD defines and deploys**: Declares what apps exist and syncs them from Git
- **Dev entry creates separate instance**: Different app name, won't interfere with prod
- **Manual cleanup required**: Removing the entry from values.yaml doesn't delete K8s resources
