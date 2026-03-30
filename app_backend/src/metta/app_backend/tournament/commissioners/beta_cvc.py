from metta.app_backend.tournament.commissioners.beta import BetaCommissioner
from metta.app_backend.tournament.referees.base import RefereeBase
from metta.app_backend.tournament.referees.cvc import (
    CvcFreeplayReferee,
    CvcSelfPlayReferee,
)
from metta.app_backend.tournament.referees.envs import get_game
from metta.app_backend.tournament.referees.freeplay import FreeplayRefereeBase

V2_CVC_GAME = get_game("cogsguard_machina_1_8agents")
V2_CVC_FREEPLAY_CONFIGURATIONS: tuple[tuple[int, ...], ...] = (
    (0, 0, 1, 1, 1, 1, 1, 1),  # 2v6
    (0, 0, 0, 0, 0, 0, 1, 1),  # 6v2
    (0, 0, 0, 0, 1, 1, 1, 1),  # 4v4
)


class _CvcSelfPlayV2(CvcSelfPlayReferee):
    game = V2_CVC_GAME
    description = "Self-play matches on CogsGuard Machina1 (8 agents)"


class _CvcFreeplayV2(FreeplayRefereeBase):
    game = V2_CVC_GAME
    match_configurations = [list(config) for config in V2_CVC_FREEPLAY_CONFIGURATIONS]
    description = (
        "Freeplay matchups on CogsGuard Machina1 with 8 agents (2+6, 6+2, 4+4); "
        "20 matches per policy against random latest-version partners"
    )


class BetaCvcCommissioner(BetaCommissioner):
    season_name = "beta-cvc"
    display_name = "Cogs vs Clips Freeplay"
    referees = {
        "qualifying": CvcSelfPlayReferee(),
        "competition": CvcFreeplayReferee(),
    }
    _v2_referees: dict[str, RefereeBase] = {
        "qualifying": _CvcSelfPlayV2(),
        "competition": _CvcFreeplayV2(),
    }
    summary = "CvC freeplay: policies qualify via self-play, then play 20 matches against random partners"
    promotion_min_score = 0.05

    def get_referees(self, season_version: int) -> dict[str, RefereeBase]:
        if season_version >= 2:
            return self._v2_referees
        return self.referees
