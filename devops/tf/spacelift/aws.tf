data "aws_caller_identity" "current" {}

locals {
  iam_role_name    = "Spacelift"
  spacelift_aws_id = "324880187172"
  spacelift_account = "Metta-AI"

  aws_integrations = {
    infrastructure = { account_id = "751442549699", label = "infrastructure-aws" }
    tournament     = { account_id = "583928386201", label = "tournament-aws" }
    sandbox        = { account_id = "015142856185", label = "sandbox-aws" }
    staging        = { account_id = "879816410702", label = "staging-aws" }
    artifacts      = { account_id = "471879937681", label = "artifacts-aws" }
  }
}

resource "aws_iam_role" "spacelift" {
  name        = local.iam_role_name
  description = "Role allowing Spacelift to deploy to AWS. Created by Terraform."

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { "AWS" : "arn:aws:iam::${local.spacelift_aws_id}:root" }
        Action    = "sts:AssumeRole"
        Condition = {
          StringLike = { "sts:ExternalId" : "${local.spacelift_account}@*" }
        }
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "spacelift_poweruser" {
  policy_arn = "arn:aws:iam::aws:policy/PowerUserAccess"
  role       = aws_iam_role.spacelift.name
}

import {
  to = aws_iam_role.spacelift
  id = local.iam_role_name
}

resource "spacelift_aws_integration" "this" {
  for_each = local.aws_integrations

  name               = each.value.label
  role_arn           = "arn:aws:iam::${each.value.account_id}:role/Spacelift"
  duration_seconds   = 3600
  autoattach_enabled = true
  labels             = ["autoattach:${each.value.label}"]
}

moved {
  from = spacelift_aws_integration.this["softmax"]
  to   = spacelift_aws_integration.this["infrastructure"]
}
