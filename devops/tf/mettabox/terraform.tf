terraform {
  required_providers {
    tailscale = { source = "tailscale/tailscale" }
  }
}

provider "aws" {
  region = "us-east-1"
}

data "aws_secretsmanager_secret_version" "tailscale_oauth" {
  secret_id = "spacelift/tailscale-oauth"
}

locals {
  tailscale_oauth = jsondecode(data.aws_secretsmanager_secret_version.tailscale_oauth.secret_string)
}

provider "tailscale" {
  tailnet             = "softmax.com"
  oauth_client_id     = local.tailscale_oauth.client_id
  oauth_client_secret = local.tailscale_oauth.client_secret
}
