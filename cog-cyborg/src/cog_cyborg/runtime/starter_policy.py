from __future__ import annotations

STARTER_POLICY_NAME = "slanky"


def slanky_starter_policy_source() -> str:
    return "\n".join(
        [
            "def step(sdk):",
            "    if sdk.state.step == 1:",
            '        sdk.log.write(LogRecord(level="info", message="Starter slanky active.", step=sdk.state.step))',
            "    return {",
            '        "note": "starter_slanky",',
            f'        "metadata": {{"delegate_policy": "{STARTER_POLICY_NAME}"}},',
            "    }",
        ]
    )
