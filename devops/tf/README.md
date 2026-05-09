# devops/tf

Each directory here is an OpenTofu (Terraform) stack. Most are managed by Spacelift; `*-bootstrap` directories are not (see below).

# Spacelift

## Workflow

1. Update terraform files, push a PR.
2. Check the planned changes in GitHub checks (under **spacelift.io** section).
3. Apply the stack from the PR run (promote the planned run in Spacelift or click **Deploy** on the GitHub check).
4. Merge the PR.

For faster iteration, use `spacectl stack local-preview` (requires **Local Preview** enabled in stack settings).

## Creating new stacks

- Register the stack in Spacelift using the latest OpenTofu.
- If the stack includes AWS resources, attach the cloud integration (**Stack Settings → Integrations**).
- Enable **Local Preview** and **Allow run promotion** under **Stack Settings → Behavior**.

# Bootstrap stacks

Directories named `*-bootstrap` are not managed by Spacelift. They are applied manually with local state:

```bash
cd devops/tf/<name>-bootstrap
tofu init
tofu apply
```

This is a hack (state lives on whoever's machine ran it last), but it's how we bootstrap resources that Spacelift itself depends on. TODO - move to Control Tower or store state on S3, check Asana.
