# IRSA role for observatory and eval workers to access S3
module "observatory_irsa" {
  source  = "terraform-aws-modules/iam/aws//modules/iam-role-for-service-accounts-eks"
  version = "~> 5.34"

  role_name = "observatory-backend"
  # Dispatcher mints presigned S3 URLs for long-running jobs. Use a longer
  # web-identity session so signing credentials outlive job uploads.
  max_session_duration = 43200

  oidc_providers = {
    main = {
      provider_arn = module.eks.oidc_provider_arn
      namespace_service_accounts = [
        "observatory:observatory-backend",
        "observatory:vibeservatory",
      ]
    }
  }

  role_policy_arns = {
    policy  = aws_iam_policy.observatory_s3.arn
    bedrock = aws_iam_policy.observatory_bedrock.arn
    athena  = aws_iam_policy.observatory_bedrock_analytics.arn
  }
}

resource "aws_iam_policy" "observatory_s3" {
  name = "observatory-s3-access"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:PutObject",
          "s3:GetObject",
          "s3:DeleteObject",
          "s3:ListBucket",
        ]
        Resource = [
          "arn:aws:s3:::softmax-public",
          "arn:aws:s3:::softmax-public/*",
          "arn:aws:s3:::observatory-private",
          "arn:aws:s3:::observatory-private/*",
        ]
      },
      {
        Effect = "Allow"
        Action = "sts:AssumeRole"
        Resource = [
          "arn:aws:iam::583928386201:role/PrimaryAccountEKSAccess",
          "arn:aws:iam::${var.artifacts_account_id}:role/coworld-artifact-push",
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "secretsmanager:CreateSecret",
          "secretsmanager:GetSecretValue",
          "secretsmanager:DeleteSecret",
        ]
        Resource = [
          "arn:aws:secretsmanager:us-east-1:751442549699:secret:cogames/policy-secrets/*",
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "s3:PutObject",
          "s3:GetObject",
          "s3:DeleteObject",
        ]
        Resource = [
          "${aws_s3_bucket.policy_secrets.arn}/*",
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "kms:Encrypt",
          "kms:Decrypt",
          "kms:GenerateDataKey",
        ]
        Resource = [
          aws_kms_key.policy_secrets.arn,
        ]
      }
    ]
  })
}

resource "aws_iam_policy" "observatory_bedrock" {
  name = "observatory-bedrock-access"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "bedrock:InvokeModel",
        "bedrock:InvokeModelWithResponseStream",
      ]
      Resource = [
        "arn:aws:bedrock:*:*:inference-profile/*",
        "arn:aws:bedrock:*:*:foundation-model/*",
      ]
    }]
  })
}

resource "aws_iam_policy" "observatory_bedrock_analytics" {
  name = "observatory-bedrock-analytics"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "athena:StartQueryExecution",
          "athena:GetQueryExecution",
          "athena:GetQueryResults",
          "athena:GetWorkGroup",
        ]
        Resource = [
          "arn:aws:athena:${var.region}:${data.aws_caller_identity.current.account_id}:workgroup/bedrock-logs",
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "glue:GetTable",
          "glue:GetDatabase",
          "glue:GetPartitions",
        ]
        Resource = [
          "arn:aws:glue:${var.region}:${data.aws_caller_identity.current.account_id}:catalog",
          "arn:aws:glue:${var.region}:${data.aws_caller_identity.current.account_id}:database/bedrock_logs",
          "arn:aws:glue:${var.region}:${data.aws_caller_identity.current.account_id}:table/bedrock_logs/*",
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:ListBucket",
          "s3:GetBucketLocation",
        ]
        Resource = [
          "arn:aws:s3:::softmax-bedrock-logs-${data.aws_caller_identity.current.account_id}",
          "arn:aws:s3:::softmax-bedrock-logs-${data.aws_caller_identity.current.account_id}/*",
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:ListBucket",
          "s3:GetBucketLocation",
        ]
        Resource = [
          "arn:aws:s3:::softmax-bedrock-athena-results-${data.aws_caller_identity.current.account_id}",
          "arn:aws:s3:::softmax-bedrock-athena-results-${data.aws_caller_identity.current.account_id}/*",
        ]
      },
    ]
  })
}

# Output the role ARN for reference
output "observatory_irsa_role_arn" {
  value       = module.observatory_irsa.iam_role_arn
  description = "ARN of the IAM role for observatory service account"
}
