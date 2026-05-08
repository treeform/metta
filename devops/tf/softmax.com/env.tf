data "aws_secretsmanager_secret" "softmax_db" {
  name = "observatory/db-uri"
}

data "aws_secretsmanager_secret_version" "softmax_db" {
  secret_id = data.aws_secretsmanager_secret.softmax_db.id
}

data "aws_secretsmanager_secret" "oauth_secret" {
  arn = var.oauth_secret_arn
}

data "aws_secretsmanager_secret_version" "oauth_secret" {
  secret_id = data.aws_secretsmanager_secret.oauth_secret.id
}

data "aws_secretsmanager_secret" "github_oauth_secret" {
  name = var.github_oauth_secret_name
}

data "aws_secretsmanager_secret_version" "github_oauth_secret" {
  secret_id = data.aws_secretsmanager_secret.github_oauth_secret.id
}

data "aws_secretsmanager_secret" "github_app_secret" {
  name = var.github_app_secret_name
}

data "aws_secretsmanager_secret_version" "github_app_secret" {
  secret_id = data.aws_secretsmanager_secret.github_app_secret.id
}

data "aws_secretsmanager_secret" "discord_app" {
  name = var.discord_app_secret_name
}

data "aws_secretsmanager_secret_version" "discord_app" {
  secret_id = data.aws_secretsmanager_secret.discord_app.id
}

# copy observatory auth secret to softmax-com secrets
data "kubernetes_secret" "observatory_backend_env" {
  metadata {
    name      = "observatory-backend-env"
    namespace = "observatory"
  }
}

resource "random_password" "auth_secret" {
  length  = 32
  special = true
}

locals {
  common_env_vars = {
    DATABASE_URL = data.aws_secretsmanager_secret_version.softmax_db.secret_string
  }

  frontend_env_vars = {
    # Auth Configuration
    NEXTAUTH_SECRET      = random_password.auth_secret.result
    GOOGLE_CLIENT_ID     = jsondecode(data.aws_secretsmanager_secret_version.oauth_secret.secret_string)["client-id"]
    GOOGLE_CLIENT_SECRET = jsondecode(data.aws_secretsmanager_secret_version.oauth_secret.secret_string)["client-secret"]

    # GitHub OAuth App — used by Auth.js for user sign-in
    GITHUB_CLIENT_ID     = jsondecode(data.aws_secretsmanager_secret_version.github_oauth_secret.secret_string)["client-id"]
    GITHUB_CLIENT_SECRET = jsondecode(data.aws_secretsmanager_secret_version.github_oauth_secret.secret_string)["client-secret"]

    # GitHub App — used only by the update-softmax-team cron job for org member sync
    GITHUB_APP_CLIENT_ID       = jsondecode(data.aws_secretsmanager_secret_version.github_app_secret.secret_string)["client_id"]
    GITHUB_APP_INSTALLATION_ID = jsondecode(data.aws_secretsmanager_secret_version.github_app_secret.secret_string)["installation_id"]
    GITHUB_APP_PEM             = jsondecode(data.aws_secretsmanager_secret_version.github_app_secret.secret_string)["pem"]

    DISCORD_CLIENT_ID                 = jsondecode(data.aws_secretsmanager_secret_version.discord_app.secret_string)["DISCORD_CLIENT_ID"]
    DISCORD_CLIENT_SECRET             = jsondecode(data.aws_secretsmanager_secret_version.discord_app.secret_string)["DISCORD_CLIENT_SECRET"]
    DISCORD_ANNOUNCEMENTS_WEBHOOK_URL = jsondecode(data.aws_secretsmanager_secret_version.discord_app.secret_string)["DISCORD_ANNOUNCEMENTS_WEBHOOK_URL"]

    # Environment Configuration
    DEV_MODE              = "false"
    ALLOWED_EMAIL_DOMAINS = "stem.ai,softmax.com"

    OBSERVATORY_AUTH_SECRET = data.kubernetes_secret.observatory_backend_env.data["OBSERVATORY_AUTH_SECRET"]
  }
}
