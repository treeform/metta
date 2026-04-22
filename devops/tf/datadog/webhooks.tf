data "aws_secretsmanager_secret_version" "discord_infra_alerts_webhook" {
  secret_id = "discord/channel-webhook/infra-alerts"
}

locals {
  discord_webhook_url = data.aws_secretsmanager_secret_version.discord_infra_alerts_webhook.secret_string

  discord_webhooks = {
    "Discord-alert"          = 16711680 # red
    "Discord-alert-recovery" = 3066993  # green
  }
}

resource "datadog_webhook" "discord" {
  for_each  = local.discord_webhooks
  name      = each.key
  url       = local.discord_webhook_url
  encode_as = "json"
  payload = jsonencode({
    username   = "Datadog"
    avatar_url = "https://imgix.datadoghq.com/img/dd_logo_n_70x75.png"
    embeds = [{
      title       = "$ALERT_TITLE"
      url         = "$LINK"
      description = "### $EVENT_TITLE\n\n$ALERT_STATUS"
      color       = each.value
      fields = [
        { name = "Scope", value = "$ALERT_SCOPE", inline = true },
        { name = "Priority", value = "$ALERT_PRIORITY", inline = true },
        { name = "Status", value = "$ALERT_TRANSITION", inline = true },
        { name = "Metric", value = "`$ALERT_METRIC`", inline = true },
      ]
      image = { url = "$SNAPSHOT" }
    }]
  })
}
