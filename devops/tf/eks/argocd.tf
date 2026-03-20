resource "kubernetes_namespace" "argocd" {
  metadata {
    name = "argocd"
  }
}

data "aws_secretsmanager_secret" "argocd_github_oauth" {
  name = "argocd/github-oauth"
}

data "aws_secretsmanager_secret_version" "argocd_github_oauth" {
  secret_id = data.aws_secretsmanager_secret.argocd_github_oauth.id
}

data "aws_secretsmanager_secret" "metta_deploy_key" {
  name = "github/metta-deploy-key"
}

data "aws_secretsmanager_secret_version" "metta_deploy_key" {
  secret_id = data.aws_secretsmanager_secret.metta_deploy_key.id
}

resource "kubernetes_secret" "argocd_repo_metta" {
  metadata {
    name      = "repo-metta"
    namespace = kubernetes_namespace.argocd.metadata[0].name
    labels = {
      "argocd.argoproj.io/secret-type" = "repository"
    }
  }

  data = {
    type          = "git"
    url           = "git@github.com:Metta-AI/metta.git"
    sshPrivateKey = data.aws_secretsmanager_secret_version.metta_deploy_key.secret_string
  }
}

resource "random_password" "argocd_webhook_secret" {
  length  = 32
  special = false
}

resource "aws_secretsmanager_secret" "argocd_webhook" {
  name = "argocd/github-webhook-secret"
}

resource "aws_secretsmanager_secret_version" "argocd_webhook" {
  secret_id     = aws_secretsmanager_secret.argocd_webhook.id
  secret_string = random_password.argocd_webhook_secret.result
}

resource "random_password" "argocd_server_secret_key" {
  length  = 32
  special = false
}

# Terraform owns argocd-secret. The kustomize install skips creating it (via $patch: delete in
# patches/argocd-secret.yaml).
resource "kubernetes_secret" "argocd_secret" {
  metadata {
    name      = "argocd-secret"
    namespace = kubernetes_namespace.argocd.metadata[0].name
    labels = {
      "app.kubernetes.io/name"    = "argocd-secret"
      "app.kubernetes.io/part-of" = "argocd"
    }
  }

  data = {
    "server.secretkey"      = random_password.argocd_server_secret_key.result
    "webhook.github.secret" = random_password.argocd_webhook_secret.result
  }

  # ArgoCD writes account tokens (e.g. github_actions_bot) into this secret at runtime.
  # Without ignore_changes, terraform apply wipes those tokens.
  lifecycle {
    ignore_changes = [data]
  }
}

data "aws_secretsmanager_secret" "discord_webhook" {
  name = "discord/channel-webhook/auto-notifications"
}

data "aws_secretsmanager_secret_version" "discord_webhook" {
  secret_id = data.aws_secretsmanager_secret.discord_webhook.id
}

resource "kubernetes_secret" "argocd_notifications_secret" {
  metadata {
    name      = "argocd-notifications-secret"
    namespace = kubernetes_namespace.argocd.metadata[0].name
    labels = {
      "app.kubernetes.io/part-of" = "argocd"
    }
  }

  data = {
    "discord-webhook-url" = data.aws_secretsmanager_secret_version.discord_webhook.secret_string
  }
}

data "aws_secretsmanager_secret" "argocd_github_app" {
  name = "github/argocd-app"
}

data "aws_secretsmanager_secret_version" "argocd_github_app" {
  secret_id = data.aws_secretsmanager_secret.argocd_github_app.id
}

locals {
  argocd_github_app = jsondecode(data.aws_secretsmanager_secret_version.argocd_github_app.secret_string)
}

resource "kubernetes_secret" "argocd_github_app" {
  metadata {
    name      = "argocd-github-app"
    namespace = kubernetes_namespace.argocd.metadata[0].name
  }

  data = {
    url                     = "https://github.com/Metta-AI/metta"
    githubAppID             = local.argocd_github_app["appID"]
    githubAppInstallationID = local.argocd_github_app["appInstallationId"]
    githubAppPrivateKey     = local.argocd_github_app["appPrivateKey"]
  }
}

################################################################################
# Tournament cluster access (cross-account via Pod Identity)
################################################################################

data "aws_eks_cluster" "tournament" {
  provider = aws.tournament
  name     = "tournament"
}

resource "aws_iam_role" "argocd_tournament" {
  name = "argocd-tournament"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = "pods.eks.amazonaws.com"
        }
        Action = [
          "sts:AssumeRole",
          "sts:TagSession"
        ]
      }
    ]
  })
}

resource "aws_iam_role_policy" "argocd_tournament" {
  name = "AssumeArgocdEKSAccess"
  role = aws_iam_role.argocd_tournament.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "sts:AssumeRole",
          "sts:TagSession"
        ]
        Resource = "arn:aws:iam::583928386201:role/ArgocdEKSAccess"
      }
    ]
  })
}

resource "aws_eks_pod_identity_association" "argocd_application_controller" {
  cluster_name    = module.eks.cluster_name
  namespace       = kubernetes_namespace.argocd.metadata[0].name
  service_account = "argocd-application-controller"
  role_arn        = aws_iam_role.argocd_tournament.arn
}

resource "aws_eks_pod_identity_association" "argocd_applicationset_controller" {
  cluster_name    = module.eks.cluster_name
  namespace       = kubernetes_namespace.argocd.metadata[0].name
  service_account = "argocd-applicationset-controller"
  role_arn        = aws_iam_role.argocd_tournament.arn
}

resource "aws_eks_pod_identity_association" "argocd_server" {
  cluster_name    = module.eks.cluster_name
  namespace       = kubernetes_namespace.argocd.metadata[0].name
  service_account = "argocd-server"
  role_arn        = aws_iam_role.argocd_tournament.arn
}

resource "kubernetes_secret" "argocd_cluster_tournament" {
  metadata {
    name      = "cluster-tournament"
    namespace = kubernetes_namespace.argocd.metadata[0].name
    labels = {
      "argocd.argoproj.io/secret-type" = "cluster"
    }
  }

  data = {
    name   = "tournament"
    server = data.aws_eks_cluster.tournament.endpoint
    config = jsonencode({
      awsAuthConfig = {
        clusterName = "tournament"
        roleARN     = "arn:aws:iam::583928386201:role/ArgocdEKSAccess"
      }
      tlsClientConfig = {
        caData = data.aws_eks_cluster.tournament.certificate_authority[0].data
      }
    })
  }
}

resource "kubernetes_secret" "argocd_dex_github_auth" {
  metadata {
    name      = "dex-github-auth"
    namespace = kubernetes_namespace.argocd.metadata[0].name
    labels = {
      "app.kubernetes.io/part-of" = "argocd"
    }
  }

  data = {
    clientID     = jsondecode(data.aws_secretsmanager_secret_version.argocd_github_oauth.secret_string)["clientID"]
    clientSecret = jsondecode(data.aws_secretsmanager_secret_version.argocd_github_oauth.secret_string)["clientSecret"]
  }
}
