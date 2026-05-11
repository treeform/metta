Whenever the rest of this doc or other code says "Terraform", it actually means OpenTofu.

Spacelift manages the remote state, so there's no need to configure it.

Don't try to run `tofu` locally - it always runs through Spacelift. Don't bother with `.gitignore` files for common terraform resources.

AWS provider is configured automatically through Spacelift. Other secrets are usually obtained and stored in AWS secretsmanager through `aws_secretsmanager_secret` resources.

When configuring EKS access to AWS IAM, prefer Pod Identity to IRSA.

If you don't have opentofu MCP configured, and struggle with APIs, let the user know and ask for it to be installed:
`claude mcp add opentofu -t sse https://mcp.opentofu.org/sse`
