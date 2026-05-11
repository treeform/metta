data "aws_caller_identity" "current" {}

resource "aws_iam_role" "spacelift" {
  name        = "Spacelift"
  description = "Role allowing Spacelift to manage the AWS Organization. Created by Terraform."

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

resource "aws_iam_policy" "spacelift_org" {
  name        = "SpaceliftOrgAccess"
  description = "Scoped permissions for the aws-org Spacelift stack."

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "Organizations"
        Effect   = "Allow"
        Action   = "organizations:*"
        Resource = "*"
      },
      {
        Sid      = "IAM"
        Effect   = "Allow"
        Action   = "iam:*"
        Resource = [
          "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/Spacelift",
          "arn:aws:iam::${data.aws_caller_identity.current.account_id}:policy/SpaceliftOrgAccess",
        ]
      },
      {
        Sid    = "AssumeChildAccounts"
        Effect = "Allow"
        Action = "sts:AssumeRole"
        Resource = [for _, acct in local.accounts : "arn:aws:iam::${acct.id}:role/OrganizationAccountAccessRole"]
      },
    ]
  })
}

resource "aws_iam_role_policy_attachment" "spacelift_org" {
  role       = aws_iam_role.spacelift.name
  policy_arn = aws_iam_policy.spacelift_org.arn
}
