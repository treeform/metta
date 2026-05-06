variable "region" {
  type    = string
  default = "us-east-1"
}

variable "orchestrator_account_id" {
  type        = string
  default     = "751442549699"
  description = "Primary/orchestrator AWS account ID"
}
