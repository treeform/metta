resource "kubernetes_namespace" "maze_navigator" {
  metadata {
    name = local.namespace
  }
}

resource "random_password" "admin_token" {
  length  = 32
  special = false
}

resource "aws_secretsmanager_secret" "admin_token" {
  name = "maze-navigator/admin-token"
}

resource "aws_secretsmanager_secret_version" "admin_token" {
  secret_id     = aws_secretsmanager_secret.admin_token.id
  secret_string = random_password.admin_token.result
}

resource "kubernetes_secret" "admin_token" {
  metadata {
    name      = "maze-navigator-admin"
    namespace = kubernetes_namespace.maze_navigator.metadata[0].name
  }

  data = {
    token = random_password.admin_token.result
  }
}

output "admin_token_secret_arn" {
  value       = aws_secretsmanager_secret.admin_token.arn
  description = "ARN of the admin token in Secrets Manager"
}
