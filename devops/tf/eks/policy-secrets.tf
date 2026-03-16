# KMS key for encrypting per-job policy secrets bundles in S3.
# The dispatcher encrypts bundles on write; episode runner pods decrypt on read.
resource "aws_kms_key" "policy_secrets" {
  description             = "Encrypt policy secrets bundles in S3"
  deletion_window_in_days = 14
  enable_key_rotation     = true
}

resource "aws_kms_alias" "policy_secrets" {
  name          = "alias/policy-secrets"
  target_key_id = aws_kms_key.policy_secrets.key_id
}

# S3 bucket for short-lived per-job secrets bundles.
# Objects are created by the dispatcher at job dispatch time and deleted
# after the job terminates. The lifecycle rule is a safety net.
resource "aws_s3_bucket" "policy_secrets" {
  bucket = "cogames-secrets"
}

resource "aws_s3_bucket_public_access_block" "policy_secrets" {
  bucket = aws_s3_bucket.policy_secrets.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "policy_secrets" {
  bucket = aws_s3_bucket.policy_secrets.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.policy_secrets.arn
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "policy_secrets" {
  bucket = aws_s3_bucket.policy_secrets.id

  rule {
    id     = "expire-job-secrets"
    status = "Enabled"

    filter {
      prefix = "job-secrets/"
    }

    expiration {
      days = 7
    }
  }
}

output "policy_secrets_kms_key_arn" {
  value       = aws_kms_key.policy_secrets.arn
  description = "ARN of the KMS key for policy secrets (set as POLICY_SECRETS_KMS_KEY_ID)"
}
