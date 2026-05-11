terraform {
  required_providers {
    spacelift = { source = "spacelift-io/spacelift" }
  }
}

provider "aws" {
  region = "us-east-1"

  default_tags {
    tags = {
      Terraform = "true"
      Stack     = "aws-org"
    }
  }
}
