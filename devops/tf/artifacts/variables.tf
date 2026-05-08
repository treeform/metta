variable "region" {
  type    = string
  default = "us-east-1"
}

variable "orchestrator_account_id" {
  type        = string
  default     = "751442549699"
  description = "Primary/orchestrator AWS account ID"
}

variable "public_registry_alias" {
  type        = string
  default     = "softmax"
  description = "ECR Public registry alias for mirrored coworld artifacts"
}

variable "public_repository_name" {
  type        = string
  default     = "cogames"
  description = "ECR Public repository that stores mirrored coworld images"
}
