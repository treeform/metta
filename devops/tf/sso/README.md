# SSO Stack

Manages a subset of IAM Identity Center (SSO) permission sets and group assignments.

## Status: broken

TODO: The Spacelift integration for this stack is misconfigured — it can't apply successfully. The permission sets it
declares were applied manually as a workaround. This needs to be fixed before further changes can go through Spacelift.

## Scope

This stack does **not** manage the full SSO setup. Most permission sets, groups, and account assignments are configured
manually in the AWS IAM Identity Center console. This stack only covers specific permission sets (currently: contractor
Bedrock access across accounts).
