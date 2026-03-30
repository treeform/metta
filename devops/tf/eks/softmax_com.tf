module "softmax_com_irsa" {
  source  = "terraform-aws-modules/iam/aws//modules/iam-role-for-service-accounts-eks"
  version = "~> 5.34"

  role_name = "softmax-com"

  oidc_providers = {
    main = {
      provider_arn = module.eks.oidc_provider_arn
      namespace_service_accounts = [
        "softmax-com:softmax-com",
      ]
    }
  }

  role_policy_arns = {
    bedrock = aws_iam_policy.softmax_com_bedrock.arn
  }
}

resource "aws_iam_policy" "softmax_com_bedrock" {
  name = "softmax-com-bedrock-access"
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

output "softmax_com_irsa_role_arn" {
  value       = module.softmax_com_irsa.iam_role_arn
  description = "ARN of the IAM role for the softmax-com service account"
}
