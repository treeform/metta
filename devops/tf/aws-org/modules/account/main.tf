terraform {
  required_providers {
    aws = {
      source                = "hashicorp/aws"
      configuration_aliases = [aws.org, aws.child]
    }
    spacelift = { source = "spacelift-io/spacelift" }
  }
}

resource "aws_organizations_account" "this" {
  provider = aws.org
  name     = var.name
  email    = var.email
}

resource "aws_iam_role" "spacelift" {
  provider    = aws.child
  name        = "Spacelift"
  description = "Role allowing Spacelift to deploy to AWS. Created by Terraform."

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { "AWS" : "arn:aws:iam::${var.spacelift_aws_id}:root" }
        Action    = "sts:AssumeRole"
        Condition = {
          StringLike = { "sts:ExternalId" : "${var.spacelift_account}@*" }
        }
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "poweruser" {
  provider   = aws.child
  role       = aws_iam_role.spacelift.name
  policy_arn = "arn:aws:iam::aws:policy/PowerUserAccess"
}

resource "aws_iam_role_policy_attachment" "iam" {
  provider   = aws.child
  role       = aws_iam_role.spacelift.name
  policy_arn = "arn:aws:iam::aws:policy/IAMFullAccess"
}

resource "spacelift_aws_integration" "this" {
  name               = var.label
  role_arn           = aws_iam_role.spacelift.arn
  duration_seconds   = 3600
  autoattach_enabled = true
  labels             = ["autoattach:${var.label}"]
  space_id           = var.space_id
}
