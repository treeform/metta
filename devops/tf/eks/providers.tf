provider "aws" {
  region = var.region
}

provider "aws" {
  alias  = "tournament"
  region = "us-east-1"
  assume_role {
    role_arn = "arn:aws:iam::583928386201:role/ArgocdEKSAccess"
  }
}

provider "kubernetes" {
  host                   = module.eks.cluster_endpoint
  cluster_ca_certificate = base64decode(module.eks.cluster_certificate_authority_data)
  exec {
    api_version = "client.authentication.k8s.io/v1beta1"
    command     = "aws"
    args        = ["eks", "get-token", "--cluster-name", var.cluster_name]
  }
}
