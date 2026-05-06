variable "region" {
  default = "us-east-1"
}

variable "cluster_name" {
  default = "main"
}

variable "cluster_version" {
  default = "1.34"
}

variable "oauth_secret_arn" {
  default = "arn:aws:secretsmanager:us-east-1:751442549699:secret:softmax-infra-oauth-rLFTw6"
}

variable "artifacts_account_id" {
  type        = string
  default     = "471879937681"
  description = "AWS account ID for the coworld artifacts account (ECR registry)"
}

variable "oauth_secret_namespaces" {
  type        = list(string)
  default     = ["skypilot", "monitoring", "observatory"]
  description = "The secret with google oauth credentials will be created in these namespaces"
}
