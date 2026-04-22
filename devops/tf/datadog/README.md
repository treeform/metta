Stack for managing datadog resources as code.

Note: there's some overlap with `devops.datadog` tool. For now, that tool manages monitors and many other resources in Python, while this stack owns less frequently changed configuration.

The reason is that Spacelift is too slow; when/if we migrate to Atlantis, we should reconsider.

-- Slava
