To install ArgoCD and all apps from clean slate:

1. Run `kubectl apply -k devops/argocd` (one time only, after that it will be managed as an ArgoCD app).
2. Run `kubectl apply -f devops/argocd-bootstrap/app-of-apps.yaml`.
3. Go to ArgoCD UI and sync all apps.
