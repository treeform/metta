resource "tailscale_tailnet_key" "mettabox" {
  reusable      = true
  preauthorized = true
  description   = "Mettabox key"
  tags          = ["tag:mettabox"]
}

output "mettabox_tailscale_key" {
  value     = tailscale_tailnet_key.mettabox.key
  sensitive = true
}

data "tailscale_devices" "mettaboxes" {
  name_prefix = "metta"
}

resource "tailscale_device_key" "disable_expiry" {
  for_each = {
    for device in data.tailscale_devices.mettaboxes.devices :
    device.id => device if contains(device.tags, "tag:mettabox")
  }
  device_id           = each.value.id
  key_expiry_disabled = true
}
