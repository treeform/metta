provider "aws" {
  alias    = "by_account"
  for_each = local.account_provider_instances
  region   = "us-east-1"
  assume_role {
    role_arn = "arn:aws:iam::${each.value.id}:role/OrganizationAccountAccessRole"
  }

  default_tags {
    tags = {
      Terraform = "true"
      Stack     = "aws-org"
    }
  }
}

module "accounts" {
  for_each = local.accounts
  source   = "./modules/account"

  providers = {
    aws.org   = aws
    aws.child = aws.by_account[each.key]
    spacelift = spacelift
  }

  name              = each.value.name
  email             = each.value.email
  label             = "${each.key}-aws"
  spacelift_aws_id  = local.spacelift_aws_id
  spacelift_account = local.spacelift_account
  space_id          = local.space_by_name[each.value.space]
}

