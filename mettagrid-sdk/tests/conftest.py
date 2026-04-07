from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

import pytest
from mettagrid_sdk.games.cogsguard import CogsguardStateAdapter
from mettagrid_sdk.runtime.observation import ObservationEnvelope
from mettagrid_sdk.sdk import MettagridState

from mettagrid.config.id_map import ObservationFeatureSpec
from mettagrid.mettagrid_c import PackedCoordinate
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import AgentObservation, ObservationToken, VisibleTalk


@pytest.fixture
def cogsguard_env_info() -> PolicyEnvInterface:
    make_cogsguard_mission = pytest.importorskip(
        "cogames.games.cogs_vs_clips.missions.machina_1"
    ).make_cogsguard_mission
    mission = make_cogsguard_mission(num_agents=4, max_steps=50)
    env_info = PolicyEnvInterface.from_mg_cfg(mission.make_env())
    if any(feature.name == "agent:frozen" for feature in env_info.obs_features):
        return env_info

    return env_info.model_copy(
        update={
            "obs_features": [
                *env_info.obs_features,
                ObservationFeatureSpec(
                    id=max(feature.id for feature in env_info.obs_features) + 1,
                    name="agent:frozen",
                    normalization=1.0,
                ),
            ]
        }
    )


@dataclass(slots=True)
class CogsguardCase:
    policy_env_info: PolicyEnvInterface
    _feature_by_name: dict[str, Any] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._feature_by_name = {feature.name: feature for feature in self.policy_env_info.obs_features}

    def _coordinates(self, *, row_offset: int = 0, col_offset: int = 0) -> tuple[int, int]:
        return (
            self.policy_env_info.obs_height // 2 + row_offset,
            self.policy_env_info.obs_width // 2 + col_offset,
        )

    def token(
        self,
        feature_name: str,
        value: int,
        *,
        row_offset: int = 0,
        col_offset: int = 0,
        is_global: bool = False,
    ) -> ObservationToken:
        feature = self._feature_by_name.get(feature_name)
        if feature is None:
            raise KeyError(f"Unknown feature: {feature_name}")
        packed = (
            PackedCoordinate.GLOBAL_LOCATION
            if is_global
            else PackedCoordinate.pack(*self._coordinates(row_offset=row_offset, col_offset=col_offset))
        )
        return ObservationToken(feature=feature, value=value, raw_token=(packed, feature.id, value))

    def tag(self, tag_name: str, *, row_offset: int = 0, col_offset: int = 0) -> ObservationToken:
        return self.token(
            "tag",
            self.policy_env_info.tags.index(tag_name),
            row_offset=row_offset,
            col_offset=col_offset,
        )

    def cell(
        self,
        *,
        row_offset: int = 0,
        col_offset: int = 0,
        tags: Iterable[str] = (),
        features: Mapping[str, int] | None = None,
    ) -> list[ObservationToken]:
        tokens = [self.tag(tag_name, row_offset=row_offset, col_offset=col_offset) for tag_name in tags]
        tokens.extend(
            self.token(feature_name, value, row_offset=row_offset, col_offset=col_offset)
            for feature_name, value in (features or {}).items()
        )
        return tokens

    def self_agent(
        self,
        *,
        team: str = "cogs",
        agent_id: int = 0,
        row_offset: int = 0,
        col_offset: int = 0,
        inventory: Mapping[str, int] | None = None,
        features: Mapping[str, int] | None = None,
        tags: Iterable[str] = (),
    ) -> list[ObservationToken]:
        inventory_features = {f"inv:{name}": value for name, value in (inventory or {}).items()}
        return self.cell(
            row_offset=row_offset,
            col_offset=col_offset,
            tags=(f"team:{team}", "type:agent", *tuple(tags)),
            features={"agent_id": agent_id, **inventory_features, **(features or {})},
        )

    def observation(
        self,
        tokens: Iterable[ObservationToken],
        *,
        agent_id: int = 0,
        talk: Iterable[VisibleTalk] = (),
    ) -> AgentObservation:
        return AgentObservation(agent_id=agent_id, tokens=list(tokens), talk=list(talk))

    def state(
        self,
        tokens: Iterable[ObservationToken],
        *,
        step: int,
        agent_id: int = 0,
        adapter: CogsguardStateAdapter | None = None,
        talk: Iterable[VisibleTalk] = (),
    ) -> MettagridState:
        return (adapter or CogsguardStateAdapter()).build_state(
            ObservationEnvelope(
                raw_observation=self.observation(tokens, agent_id=agent_id, talk=talk),
                policy_env_info=self.policy_env_info,
                step=step,
            )
        )


@pytest.fixture
def cogsguard_case(cogsguard_env_info: PolicyEnvInterface) -> CogsguardCase:
    return CogsguardCase(cogsguard_env_info)
