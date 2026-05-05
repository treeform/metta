from fastapi import APIRouter, HTTPException

from cogames.cli.mission import find_mission, resolve_mission_variants
from cogames.cli.mission import get_all_missions_list as _get_missions
from cogames.core import CoGameMission
from cogames.core import CoGameMissionVariant as MissionVariant
from cogames.game import get_game
from metta.gridworks.common import ConfigWithExtraInfo, extend_config
from mettagrid.mapgen.utils.storable_map import StorableMap, StorableMapDict


def _reject_reward_variants(variants: list[MissionVariant]) -> None:
    reward_variants = [variant.name for variant in variants if type(variant).__name__.endswith("RewardsVariant")]
    if reward_variants:
        reward_list = ", ".join(reward_variants)
        raise ValueError(f"Reward variants are not supported in this context: {reward_list}")


def _supported_route_variants(variants: list[MissionVariant]) -> list[MissionVariant]:
    return [variant for variant in variants if not type(variant).__name__.endswith("RewardsVariant")]


def _get_mission(mission_name: str, variants: str = "", *, game_name: str = "cogsguard") -> CoGameMission:
    game = get_game(game_name)
    try:
        mission = find_mission(game, mission_name)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=f"Mission {mission_name} not found") from e
    try:
        parsed_variants = resolve_mission_variants(game, mission, [v for v in variants.split(",") if v])
        _reject_reward_variants(parsed_variants)
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    return mission.with_variants(parsed_variants)


def make_cogames_routes(game_name: str = "cogsguard") -> APIRouter:
    router = APIRouter(prefix="/cogames")

    @router.get("/missions")
    def get_missions() -> list[ConfigWithExtraInfo]:
        return [extend_config(mission) for mission in _get_missions(game_name=game_name)]

    @router.get("/missions/{mission_name}")
    def get_mission(mission_name: str, variants: str = "") -> ConfigWithExtraInfo:
        mission = _get_mission(mission_name, variants, game_name=game_name)
        return extend_config(mission)

    @router.get("/missions/{mission_name}/map")
    def get_mission_map(mission_name: str, variants: str = "") -> StorableMapDict:
        mission = _get_mission(mission_name, variants, game_name=game_name)
        env = mission.make_env()
        return StorableMap.from_cfg(env.game.map_builder).to_dict()

    @router.get("/missions/{mission_name}/env")
    def get_mission_env(mission_name: str, variants: str = "") -> ConfigWithExtraInfo:
        mission = _get_mission(mission_name, variants, game_name=game_name)
        env = mission.make_env()
        return extend_config(env)

    @router.get("/variants")
    def get_variants() -> list[MissionVariant]:
        return _supported_route_variants(get_game(game_name).variant_registry.all())

    return router
