resource "aws_organizations_organization" "this" {
  feature_set                   = "ALL"
  aws_service_access_principals = ["sso.amazonaws.com"]
  enabled_policy_types          = ["RESOURCE_CONTROL_POLICY"]
}

resource "spacelift_aws_integration" "org" {
  name               = "org-aws"
  role_arn           = aws_iam_role.spacelift.arn
  duration_seconds   = 3600
  autoattach_enabled = true
  labels             = ["autoattach:org-aws"]
}

