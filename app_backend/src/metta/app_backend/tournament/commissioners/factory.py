from uuid import UUID

from metta.app_backend.tournament import registry as tournament_registry
from metta.app_backend.tournament.commissioners.base import CommissionerBase
from metta.app_backend.tournament.commissioners.teams.base import TeamCommissionerBase


async def build_commissioner(season_name: str, *, season_id: UUID) -> CommissionerBase:
    commissioner = tournament_registry.SEASONS[season_name](season_id=season_id)
    if isinstance(commissioner, TeamCommissionerBase):
        await commissioner._load_config()
    return commissioner
