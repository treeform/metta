resource "datadog_monitor_notification_rule" "p1_alerts" {
  name = "P1 alert notifications"
  filter {
    tags = ["priority:p1"]
  }
  conditional_recipients {
    conditions {
      scope      = "transition_type:is_alert"
      recipients = ["webhook-Discord-alert", "oncall-on-call"]
    }
    conditions {
      scope      = "transition_type:is_recovery"
      recipients = ["webhook-Discord-alert-recovery"]
    }
  }
}

resource "datadog_monitor_notification_rule" "p2_alerts" {
  name = "P2 alert notifications"
  filter {
    tags = ["priority:p2"]
  }
  conditional_recipients {
    conditions {
      scope      = "transition_type:is_alert"
      recipients = ["webhook-Discord-alert", "oncall-on-call"]
    }
    conditions {
      scope      = "transition_type:is_recovery"
      recipients = ["webhook-Discord-alert-recovery"]
    }
  }
}

resource "datadog_monitor_notification_rule" "p3_alerts" {
  name = "P3 alert notifications"
  filter {
    tags = ["priority:p3"]
  }
  conditional_recipients {
    conditions {
      scope      = "transition_type:is_alert"
      recipients = ["webhook-Discord-alert"]
    }
    conditions {
      scope      = "transition_type:is_recovery"
      recipients = ["webhook-Discord-alert-recovery"]
    }
  }
}
