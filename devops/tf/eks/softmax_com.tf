data "aws_caller_identity" "current" {}

locals {
  softmax_com_inference_profile_arns = [
    aws_bedrock_inference_profile.softmax_com_haiku.arn,
    aws_bedrock_inference_profile.softmax_com_sonnet.arn,
    aws_bedrock_inference_profile.softmax_com_opus.arn,
  ]

  softmax_com_regional_foundation_model_arns = [
    "arn:aws:bedrock:${var.region}::foundation-model/anthropic.claude-haiku-4-5-20251001-v1:0",
    "arn:aws:bedrock:${var.region}::foundation-model/anthropic.claude-sonnet-4-5-20250929-v1:0",
    "arn:aws:bedrock:${var.region}::foundation-model/anthropic.claude-opus-4-6-v1",
  ]

  softmax_com_global_foundation_model_arns = [
    "arn:aws:bedrock:::foundation-model/anthropic.claude-haiku-4-5-20251001-v1:0",
    "arn:aws:bedrock:::foundation-model/anthropic.claude-sonnet-4-5-20250929-v1:0",
    "arn:aws:bedrock:::foundation-model/anthropic.claude-opus-4-6-v1",
  ]

  softmax_com_bedrock_invoke_actions = [
    "bedrock:InvokeModel",
    "bedrock:InvokeModelWithResponseStream",
  ]
}

resource "aws_bedrock_inference_profile" "softmax_com_haiku" {
  name        = "softmax-com-haiku"
  description = "Softmax.com default chat inference profile"

  model_source {
    copy_from = "arn:aws:bedrock:${var.region}:${data.aws_caller_identity.current.account_id}:inference-profile/global.anthropic.claude-haiku-4-5-20251001-v1:0"
  }
}

resource "aws_bedrock_inference_profile" "softmax_com_opus" {
  name        = "softmax-com-opus"
  description = "Softmax.com Rheomode inference profile"

  model_source {
    copy_from = "arn:aws:bedrock:${var.region}:${data.aws_caller_identity.current.account_id}:inference-profile/global.anthropic.claude-opus-4-6-v1"
  }
}

resource "aws_bedrock_inference_profile" "softmax_com_sonnet" {
  name        = "softmax-com-sonnet"
  description = "Softmax.com stronger general-purpose inference profile"

  model_source {
    copy_from = "arn:aws:bedrock:${var.region}:${data.aws_caller_identity.current.account_id}:inference-profile/global.anthropic.claude-sonnet-4-5-20250929-v1:0"
  }
}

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
    Statement = [
      {
        Effect   = "Allow"
        Action   = local.softmax_com_bedrock_invoke_actions
        Resource = local.softmax_com_inference_profile_arns
      },
      {
        Effect   = "Allow"
        Action   = local.softmax_com_bedrock_invoke_actions
        Resource = local.softmax_com_regional_foundation_model_arns
        Condition = {
          StringEquals = {
            "bedrock:InferenceProfileArn" = local.softmax_com_inference_profile_arns
          }
        }
      },
      {
        Effect   = "Allow"
        Action   = local.softmax_com_bedrock_invoke_actions
        Resource = local.softmax_com_global_foundation_model_arns
        Condition = {
          StringEquals = {
            "aws:RequestedRegion"         = "unspecified"
            "bedrock:InferenceProfileArn" = local.softmax_com_inference_profile_arns
          }
        }
      },
    ]
  })
}

output "softmax_com_irsa_role_arn" {
  value       = module.softmax_com_irsa.iam_role_arn
  description = "ARN of the IAM role for the softmax-com service account"
}
