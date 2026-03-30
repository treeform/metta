module "episode_runner_irsa" {
  source  = "terraform-aws-modules/iam/aws//modules/iam-role-for-service-accounts-eks"
  version = "~> 5.34"

  role_name = "episode-runner-bedrock"

  oidc_providers = {
    main = {
      provider_arn               = module.eks.oidc_provider_arn
      namespace_service_accounts = ["${var.jobs_namespace}:episode-runner"]
    }
  }

  role_policy_arns = {
    bedrock = aws_iam_policy.episode_runner_bedrock.arn
  }
}

resource "aws_iam_policy" "episode_runner_bedrock" {
  name = "episode-runner-bedrock-access"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "bedrock:InvokeModel",
          "bedrock:InvokeModelWithResponseStream",
        ]
        Resource = [
          "arn:aws:bedrock:*:*:inference-profile/*",
          "arn:aws:bedrock:*:*:application-inference-profile/*",
          "arn:aws:bedrock:*:*:foundation-model/*",
        ]
      }
    ]
  })
}

output "episode_runner_irsa_role_arn" {
  value       = module.episode_runner_irsa.iam_role_arn
  description = "ARN of the IAM role for episode-runner Bedrock access"
}
