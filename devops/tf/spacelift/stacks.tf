locals {
  stacks = {
    # Root space
    aws-org = {
      name         = "aws-org"
      description  = "AWS Organization, accounts, and Spacelift IAM roles."
      project_root = "devops/tf/aws-org"
      labels       = ["org-aws"]
      tf_version   = "1.11.6"
      local_preview = true
    }

    # Dev space
    sandbox = {
      name         = "sandbox"
      project_root = "devops/tf/sandbox"
      labels       = ["sandbox-aws"]
      tf_version   = "1.11.5"
      space_id     = spacelift_space.dev.id
      allow_run_promotion = false
    }

    # Prod space
    efs = {
      name         = "shared-efs"
      description  = "Tailscale configuration."
      project_root = "devops/tf/shared-efs"
      labels       = ["infrastructure-aws"]
      tf_version   = "1.9.1"
      space_id     = spacelift_space.prod.id
      local_preview = true
      sensitive_outputs_upload = true
    }
    s3-public = {
      name         = "s3-public"
      description  = "s3://softmax-public bucket"
      project_root = "devops/tf/s3-public"
      labels       = ["infrastructure-aws"]
      tf_version   = "1.9.1"
      space_id     = spacelift_space.prod.id
      local_preview = true
      allow_run_promotion = false
    }
    ecr = {
      name         = "ecr"
      description  = "launch ecr registry"
      project_root = "devops/tf/ecr"
      labels       = ["infrastructure-aws"]
      tf_version   = "1.9.1"
      space_id     = spacelift_space.prod.id
      local_preview = true
    }
    eks = {
      name         = "eks"
      project_root = "devops/tf/eks"
      labels       = ["infrastructure-aws"]
      tf_version   = "1.11.0"
      space_id     = spacelift_space.prod.id
      local_preview = true
    }
    github = {
      name         = "github"
      project_root = "devops/tf/github"
      labels       = ["infrastructure-aws"]
      tf_version   = "1.9.1"
      space_id     = spacelift_space.prod.id
      local_preview = true
    }
    observatory = {
      name         = "observatory"
      project_root = "devops/tf/observatory"
      labels       = ["infrastructure-aws"]
      tf_version   = "1.9.1"
      space_id     = spacelift_space.prod.id
      local_preview = true
    }
    softmax-com = {
      name         = "softmax.com"
      project_root = "devops/tf/softmax.com"
      labels       = ["infrastructure-aws"]
      tf_version   = "1.10.6"
      space_id     = spacelift_space.prod.id
    }
    monitoring = {
      name         = "monitoring"
      project_root = "devops/tf/monitoring"
      labels       = ["infrastructure-aws"]
      tf_version   = "1.10.7"
      space_id     = spacelift_space.prod.id
      local_preview = true
    }
    skypilot = {
      name         = "skypilot"
      project_root = "devops/tf/skypilot"
      labels       = ["infrastructure-aws"]
      tf_version   = "1.11.1"
      space_id     = spacelift_space.prod.id
      sparse_checkout = ["devops/tf"]
    }
    tournament = {
      name         = "tournament"
      project_root = "devops/tf/tournament"
      labels       = ["tournament-aws"]
      tf_version   = "1.11.4"
      space_id     = spacelift_space.prod.id
      autodeploy   = true
    }
    sso = {
      name         = "sso"
      project_root = "devops/tf/sso/"
      labels       = ["infrastructure-aws"]
      tf_version   = "1.11.5"
      space_id     = spacelift_space.prod.id
      allow_run_promotion = false
    }
    bedrock = {
      name         = "bedrock"
      project_root = "devops/tf/bedrock"
      labels       = ["infrastructure-aws"]
      tf_version   = "1.11.5"
      space_id     = spacelift_space.prod.id
      local_preview = true
      sparse_checkout = ["devops/tf"]
    }
    datadog = {
      name         = "datadog"
      project_root = "devops/tf/datadog"
      labels       = ["infrastructure-aws"]
      tf_version   = "1.11.6"
      space_id     = spacelift_space.prod.id
      local_preview = true
      sparse_checkout = ["devops/tf"]
    }
    artifacts = {
      name         = "artifacts"
      project_root = "devops/tf/artifacts"
      labels       = ["artifacts-aws"]
      tf_version   = "1.11.6"
      space_id     = spacelift_space.prod.id
      allow_run_promotion = false
    }
  }
}

resource "spacelift_stack" "this" {
  for_each = local.stacks

  slug        = each.key
  name        = each.value.name
  description = lookup(each.value, "description", null)

  repository   = "metta"
  branch       = "main"
  project_root = each.value.project_root

  terraform_version       = each.value.tf_version
  terraform_workflow_tool  = "OPEN_TOFU"
  terraform_smart_sanitization = true

  labels    = lookup(each.value, "labels", [])
  space_id  = lookup(each.value, "space_id", "root")
  autodeploy = lookup(each.value, "autodeploy", false)

  manage_state                     = true
  enable_local_preview             = lookup(each.value, "local_preview", false)
  enable_well_known_secret_masking = true
  enable_sensitive_outputs_upload  = lookup(each.value, "sensitive_outputs_upload", false)
  allow_run_promotion              = lookup(each.value, "allow_run_promotion", true)
  git_sparse_checkout_paths        = lookup(each.value, "sparse_checkout", [])
}

data "spacelift_role" "space_admin" {
  slug = "space-admin"
}

resource "spacelift_role_attachment" "aws_org_admin" {
  stack_id = spacelift_stack.this["aws-org"].id
  role_id  = data.spacelift_role.space_admin.id
  space_id = "root"
}

