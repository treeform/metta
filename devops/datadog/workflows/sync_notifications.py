"""Sync Case Management -> Discord notification workflows to Datadog."""

from __future__ import annotations

import difflib
import json

from softmax_common.aws.secrets_manager import get_secretsmanager_secret

from devops.datadog.workflows_client import DatadogWorkflowsClient

MANAGED_TAG = "managed-by:code"

WORKFLOWS = [
    {
        "name": "Case priority change -> Discord",
        "handle": "case-priority-change-discord",
        "description": "**{{ Source.case.key }}** \u00b7 Priority changed",
        "fields": [
            ("Priority \u270f\ufe0f", "{{ Source.case.priority }}", True),
            ("Status", "{{ Source.case.status }}", False),
            ("Assignee", "{{ Steps.Lookup_assignee.attributes.name }}", False),
        ],
    },
    {
        "name": "Case status change -> Discord",
        "handle": "case-status-change-discord",
        "description": "**{{ Source.case.key }}** \u00b7 Status changed",
        "fields": [
            ("Priority", "{{ Source.case.priority }}", False),
            ("Status \u270f\ufe0f", "{{ Source.case.status }}", True),
            ("Assignee", "{{ Steps.Lookup_assignee.attributes.name }}", False),
        ],
    },
    {
        "name": "Case assignee change -> Discord",
        "handle": "case-assignee-change-discord",
        "description": "**{{ Source.case.key }}** \u00b7 Assignee changed",
        "fields": [
            ("Priority", "{{ Source.case.priority }}", False),
            ("Status", "{{ Source.case.status }}", False),
            ("Assignee \u270f\ufe0f", "{{ Steps.Lookup_assignee.attributes.name }}", True),
        ],
    },
    {
        "name": "Case created -> Discord",
        "handle": "case-created-discord",
        "description": "**{{ Source.case.key }}** \u00b7 \ud83c\udd95 New case",
        "fields": [
            ("Priority", "{{ Source.case.priority }}", False),
            ("Status", "{{ Source.case.status }}", False),
            ("Assignee", "{{ Steps.Lookup_assignee.attributes.name }}", False),
        ],
    },
]

SPEC_COMPARE_KEYS = ("triggers", "steps", "handle")


def _make_embed_body(description: str, fields: list[tuple[str, str, bool]]) -> str:
    field_strs = []
    for name, value, bold in fields:
        v = f"**{value}**" if bold else value
        field_strs.append(f'      {{"name": "{name}", "value": "{v}", "inline": true}}')
    return (
        "{\n"
        '  "embeds": [{\n'
        '    "title": "{{ Source.case.title }}",\n'
        '    "url": "{{ Source.case.url }}",\n'
        f'    "description": "{description}",\n'
        '    "color": 5814783,\n'
        '    "fields": [\n' + ",\n".join(field_strs) + "\n"
        "    ]\n"
        "  }]\n"
        "}"
    )


def _make_spec(handle: str, body: str, webhook_url: str) -> dict:
    return {
        "triggers": [
            {
                "startStepNames": ["Lookup_assignee"],
                "caseTrigger": {"rateLimit": {"count": 10, "interval": "60s"}},
            }
        ],
        "steps": [
            {
                "name": "Lookup_assignee",
                "actionId": "com.datadoghq.dd.users.getUser",
                "parameters": [{"name": "user_id", "value": "{{ Source.case.assignee_id }}"}],
                "outboundEdges": [{"branchName": "main", "nextStepName": "Post_to_Discord"}],
                "display": {"bounds": {"x": 0, "y": 192}},
            },
            {
                "name": "Post_to_Discord",
                "actionId": "com.datadoghq.http.request",
                "parameters": [
                    {"name": "verb", "value": "POST"},
                    {"name": "url", "value": webhook_url},
                    {"name": "body", "value": body},
                    {"name": "requestHeaders", "value": [{"key": "Content-Type", "value": ["application/json"]}]},
                ],
                "display": {"bounds": {"x": 0, "y": 432}},
            },
        ],
        "handle": handle,
    }


def _build_payload(wf: dict, webhook_url: str, *, workflow_id: str | None = None) -> dict:
    body = _make_embed_body(wf["description"], wf["fields"])
    spec = _make_spec(wf["handle"], body, webhook_url)
    data: dict = {
        "type": "workflows",
        "attributes": {
            "name": wf["name"],
            "description": "",
            "published": True,
            "spec": spec,
            "tags": [MANAGED_TAG],
        },
    }
    if workflow_id:
        data["id"] = workflow_id
    return {"data": data}


def _specs_match(desired: dict, live: dict) -> bool:
    for key in SPEC_COMPARE_KEYS:
        if desired.get(key) != live.get(key):
            return False
    return True


def _format_spec_diff(desired_spec: dict, live_spec: dict) -> str:
    live_lines = json.dumps(live_spec, indent=2, sort_keys=True).splitlines()
    desired_lines = json.dumps(desired_spec, indent=2, sort_keys=True).splitlines()
    diff = difflib.unified_diff(live_lines, desired_lines, fromfile="live", tofile="desired", lineterm="")
    return "\n".join(f"    {line}" for line in diff)


def sync(*, dry_run: bool = False, verbose: bool = False) -> None:
    client = DatadogWorkflowsClient()
    webhook_url = get_secretsmanager_secret("discord/channel-webhook/infra-alerts")

    live_workflows = client.list_workflows_full()
    live_by_handle: dict[str, dict] = {}
    managed_handles: set[str] = set()
    for wf_data in live_workflows:
        handle = (wf_data.get("attributes", {}).get("spec") or {}).get("handle")
        if handle:
            live_by_handle[handle] = wf_data

    for wf in WORKFLOWS:
        managed_handles.add(wf["handle"])

    created, updated, unchanged = 0, 0, 0

    for wf in WORKFLOWS:
        existing = live_by_handle.get(wf["handle"])

        if existing is None:
            payload = _build_payload(wf, webhook_url)
            if dry_run:
                print(f"  [CREATE] {wf['name']} (handle={wf['handle']})")
            else:
                result = client.create_workflow(payload)
                print(f"  Created: {wf['name']} (id={result['id']})")
            if verbose:
                print(f"    spec:\n    {json.dumps(payload['data']['attributes']['spec'], indent=4)}")
            created += 1
        else:
            workflow_id = existing["id"]
            payload = _build_payload(wf, webhook_url, workflow_id=workflow_id)
            desired_spec = payload["data"]["attributes"]["spec"]
            live_spec = existing.get("attributes", {}).get("spec") or {}

            if _specs_match(desired_spec, live_spec):
                print(f"  [UNCHANGED] {wf['name']}")
                unchanged += 1
            else:
                if dry_run:
                    print(f"  [UPDATE] {wf['name']} (id={workflow_id})")
                else:
                    client.update_workflow(workflow_id, payload)
                    print(f"  Updated: {wf['name']} (id={workflow_id})")
                if verbose:
                    print(_format_spec_diff(desired_spec, live_spec))
                updated += 1

    for handle, wf_data in live_by_handle.items():
        if handle not in managed_handles:
            name = wf_data.get("attributes", {}).get("name", "?")
            print(f"  [UNMANAGED] {name} (handle={handle})")

    action = "Dry run" if dry_run else "Sync"
    print(f"\n{action}: {created} created, {updated} updated, {unchanged} unchanged")
