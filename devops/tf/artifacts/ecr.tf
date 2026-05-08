data "aws_caller_identity" "current" {}

# ECR repositories are created dynamically by the observatory backend via the
# coworld image upload API. Pull access is granted per repository by the backend
# so tournament jobs can pull only uploaded Coworld images they actually run.
# Uploaded images are also mirrored by the backend into one public ECR repository
# so public coworld manifests can reference anonymous pullable digest URIs.

resource "aws_ecrpublic_repository" "cogames" {
  repository_name = var.public_repository_name
}

# IAM role assumed by the observatory backend (in orchestrator account) to manage
# repos and issue scoped push credentials to users.
resource "aws_iam_role" "artifact_push" {
  name                 = "coworld-artifact-push"
  max_session_duration = 3600

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { AWS = "arn:aws:iam::${var.orchestrator_account_id}:root" }
      Action    = "sts:AssumeRole"
      Condition = {
        StringEquals = {
          "sts:ExternalId" = "coworld-artifact-access"
        }
      }
    }]
  })
}

resource "aws_iam_policy" "artifact_push" {
  name = "coworld-artifact-push"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "ecr:GetAuthorizationToken",
          "ecr:DescribeRegistry",
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "ecr:CreateRepository",
          "ecr:BatchGetImage",
          "ecr:DescribeImages",
          "ecr:DescribeRepositories",
          "ecr:GetDownloadUrlForLayer",
          "ecr:SetRepositoryPolicy",
          "ecr:BatchCheckLayerAvailability",
          "ecr:InitiateLayerUpload",
          "ecr:UploadLayerPart",
          "ecr:CompleteLayerUpload",
          "ecr:PutImage",
        ]
        Resource = "arn:aws:ecr:${var.region}:${data.aws_caller_identity.current.account_id}:repository/cogames/*"
      },
      {
        Effect = "Allow"
        Action = [
          "ecr-public:GetAuthorizationToken",
          "ecr-public:DescribeRegistries",
          "sts:GetServiceBearerToken",
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "ecr-public:BatchGetImage",
          "ecr-public:DescribeImages",
          "ecr-public:DescribeRepositories",
          "ecr-public:BatchCheckLayerAvailability",
          "ecr-public:InitiateLayerUpload",
          "ecr-public:UploadLayerPart",
          "ecr-public:CompleteLayerUpload",
          "ecr-public:AbortLayerUpload",
          "ecr-public:PutImage",
        ]
        Resource = aws_ecrpublic_repository.cogames.arn
      },
    ]
  })
}

resource "aws_iam_role_policy_attachment" "artifact_push" {
  role       = aws_iam_role.artifact_push.name
  policy_arn = aws_iam_policy.artifact_push.arn
}

output "artifact_push_role_arn" {
  value       = aws_iam_role.artifact_push.arn
  description = "ARN of the role the observatory backend assumes for artifact management"
}

output "registry_uri" {
  value       = "${data.aws_caller_identity.current.account_id}.dkr.ecr.${var.region}.amazonaws.com"
  description = "ECR registry URI for coworld artifacts"
}

output "public_registry_uri" {
  value       = "public.ecr.aws/${var.public_registry_alias}"
  description = "Public ECR registry URI for mirrored coworld artifacts"
}

output "public_repository_uri" {
  value       = "public.ecr.aws/${var.public_registry_alias}/${aws_ecrpublic_repository.cogames.repository_name}"
  description = "Public ECR repository URI for mirrored coworld artifacts"
}
