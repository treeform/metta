from __future__ import annotations

import cog_cyborg.sdk_compat as sdk_compat


def test_sdk_compat_exports_canonical_packages() -> None:
    assert sdk_compat.MettagridSDK.__module__.startswith("mettagrid.sdk.agent")
    assert sdk_compat.CogsguardPromptAdapter.__module__.startswith(
        "cogames.sdk.cogsguard"
    )


def test_sdk_compat_reexports_expected_names() -> None:
    assert "MettagridSDK" in sdk_compat.__all__
    assert "CogsguardPromptAdapter" in sdk_compat.__all__
