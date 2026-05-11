output "role_arn" {
  value = aws_iam_role.spacelift.arn
}

output "account_id" {
  value = aws_organizations_account.this.id
}
