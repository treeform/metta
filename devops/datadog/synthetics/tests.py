"""Datadog synthetic test definitions for Sentinel status page.

Each function returns a SyntheticTest for a specific public endpoint.
Tests are mapped 1:1 to Datadog Status Page components per spec 0035.
"""

from __future__ import annotations

from devops.datadog.synthetics.synthetic_model import (
    StatusPageMapping,
    SyntheticAssertion,
    SyntheticAssertionType,
    SyntheticOptions,
    SyntheticRequest,
    SyntheticRequestMethod,
    SyntheticTest,
)

METTASCOPE_URL = "https://metta-ai.github.io/metta/mettascope/mettascope.html"

# Datadog Status Page IDs — discovered via `cli statuspages list --page-id <id>`.
# These are stable UUIDs; update only if the page or components are recreated.
STATUS_PAGE_ID = "1ff907ff-ca53-402c-a6b4-6ad5c180f1d3"
COMPONENT_WEBSITE = "de49318e-75d4-4e8b-84ff-14918931c992"  # Website group → Website
COMPONENT_API = "8a794c8c-3336-41c3-8837-037d9017a7bc"  # Platform API group → API
COMPONENT_SEASONS = "5c669e3b-c6b8-4368-b026-eda6177f422d"  # Platform API group → Seasons & Leaderboards
COMPONENT_REPLAY_VIEWER = "f239795e-ad14-4168-bd2c-a054a6b26046"  # Replays group → Replay Viewer


def get_synthetic_tests() -> list[SyntheticTest]:
    return [
        website_test(),
        api_health_test(),
        seasons_test(),
        replay_viewer_test(),
    ]


# -- Website group --


def website_test() -> SyntheticTest:
    """[Website] Website — GET https://softmax.com, expect 200."""
    return SyntheticTest(
        name="[Sentinel] Website",
        request=SyntheticRequest(url="https://softmax.com"),
        assertions=[
            SyntheticAssertion(
                type=SyntheticAssertionType.STATUS_CODE,
                operator="is",
                target=200,
            ),
        ],
        options=SyntheticOptions(tick_every=300),
        status_page=StatusPageMapping(page_id=STATUS_PAGE_ID, component_id=COMPONENT_WEBSITE),
    )


# -- Platform API group --


def api_health_test() -> SyntheticTest:
    """[Platform API] API — GET /api/health, expect 200 with database connected."""
    return SyntheticTest(
        name="[Sentinel] API Health",
        request=SyntheticRequest(url="https://softmax.com/api/health"),
        assertions=[
            SyntheticAssertion(
                type=SyntheticAssertionType.STATUS_CODE,
                operator="is",
                target=200,
            ),
            SyntheticAssertion(
                type=SyntheticAssertionType.BODY,
                operator="contains",
                target='"database":"connected"',
            ),
        ],
        options=SyntheticOptions(tick_every=300),
        status_page=StatusPageMapping(page_id=STATUS_PAGE_ID, component_id=COMPONENT_API),
    )


def seasons_test() -> SyntheticTest:
    """[Platform API] Seasons & Leaderboards — GET /api/observatory/tournament/seasons, expect non-empty JSON.

    The Next.js frontend proxies /api/observatory/* to the Observatory backend.
    No auth required for public (canonical, non-hidden) seasons.
    """
    return SyntheticTest(
        name="[Sentinel] Seasons & Leaderboards",
        request=SyntheticRequest(url="https://softmax.com/api/observatory/tournament/seasons"),
        assertions=[
            SyntheticAssertion(
                type=SyntheticAssertionType.STATUS_CODE,
                operator="is",
                target=200,
            ),
            SyntheticAssertion(
                type=SyntheticAssertionType.BODY,
                operator="isNot",
                target="[]",
            ),
        ],
        options=SyntheticOptions(tick_every=300),
        status_page=StatusPageMapping(page_id=STATUS_PAGE_ID, component_id=COMPONENT_SEASONS),
    )


# -- Replays group --


def replay_viewer_test() -> SyntheticTest:
    """[Replays] Replay Viewer — expect 200."""
    return SyntheticTest(
        name="[Sentinel] Replay Viewer",
        request=SyntheticRequest(
            method=SyntheticRequestMethod.HEAD,
            url=METTASCOPE_URL,
        ),
        assertions=[
            SyntheticAssertion(
                type=SyntheticAssertionType.STATUS_CODE,
                operator="is",
                target=200,
            ),
        ],
        options=SyntheticOptions(tick_every=300, follow_redirects=False),
        status_page=StatusPageMapping(page_id=STATUS_PAGE_ID, component_id=COMPONENT_REPLAY_VIEWER),
    )
