# Terraform (OpenTofu)

Infrastructure as code for the Softmax AWS organization.

- **AWS access portal:** https://softmaxx.awsapps.com/start/
- **Spacelift:** https://metta-ai.app.spacelift.io/
- **Cloud Infra project in Asana:** https://app.asana.com/1/1209016784099267/project/1212309302597911/list/1212310006016782
- **Internal links:** https://home.softmax-research.net/

## AWS Organization

We have a multi-account AWS org managed through IAM Identity Center (SSO). The org root account holds IAM Identity
Center; production services run in a separate "Softmax Infrastructure" account. Other accounts isolate workloads
(tournament execution, sandboxes, artifacts, etc.).

SSO permission sets and group assignments are mostly configured manually in the AWS console. The `sso/` stack manages
a subset of these, but is not the source of truth for all access.

## How Stacks Work

Each directory here is an OpenTofu stack managed by Spacelift:

1. Push a PR with terraform changes.
2. Check the planned output in GitHub checks (under **spacelift.io**).
3. Apply from the PR run (promote in Spacelift or click **Deploy** on the GitHub check).
4. Merge the PR.

For faster iteration, use `spacectl stack local-preview` (requires **Local Preview** enabled in stack settings).

### Meta-stacks

Two stacks manage the Spacelift/AWS plumbing itself:

- **`spacelift/`** — Spacelift organizational structure: spaces, stack definitions, policies, roles.
- **`aws-org/`** — AWS Organization, accounts, per-account IAM roles for Spacelift, and Spacelift AWS integrations.

To add a new AWS account: add an entry to `local.accounts` in `aws-org/variables.tf`. The module creates the account,
provisions a Spacelift IAM role in it, and registers the integration.

### Creating a new stack

1. Add the stack to `local.stacks` in `spacelift/stacks.tf`.
2. Create the directory with your OpenTofu config.
3. Push — Spacelift will create the stack and run the first plan.

## Relationship to EKS / Helm

Terraform provisions the underlying infrastructure (VPCs, EKS clusters, IAM roles, etc.). The actual application
deployments live in `devops/charts/` and are managed by ArgoCD, which is a separate layer on top of what Terraform
sets up.
