Each dir in this folder is a Spacelift stack, implemented with OpenTofu (Terraform's fork). Whenever the rest of this doc or other code says "Terraform", it actually means OpenTofu.

Spacelift shares the remote state, so there's no need to configure it.

Don't try to run `tofu` locally - it always runs through Spacelift.  Don't bother with `.gitignore` files for common terraform resources.

AWS provider is configured automatically through Spacelift. Other secrets are usually obtained and stored in AWS secretsmanager through `aws_secretsmanager_secret` resources.

When configuring EKS access to AWS IAM, prefer Pod Identity to IRSA.
