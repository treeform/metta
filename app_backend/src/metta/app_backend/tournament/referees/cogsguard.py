from metta.app_backend.tournament.referees.envs import get_game
from metta.app_backend.tournament.referees.pairing import PairingRefereeBase
from metta.app_backend.tournament.referees.selfplay import SelfPlayRefereeBase

COGSGUARD_GAME = get_game("cogsguard_8agents")
COGSGUARD_PAIRING_CONFIGURATIONS: tuple[tuple[int, ...], ...] = (
    (0, 0, 1, 1, 1, 1, 1, 1),  # 2v6
    (0, 0, 0, 0, 0, 0, 1, 1),  # 6v2
    (0, 0, 0, 0, 1, 1, 1, 1),  # 4v4
)


class CogsguardSelfPlayReferee(SelfPlayRefereeBase):
    game = COGSGUARD_GAME
    description = "Self-play matches on CogsGuard Machina1"


class CogsguardPairingReferee(PairingRefereeBase):
    game = COGSGUARD_GAME
    match_configurations = [list(config) for config in COGSGUARD_PAIRING_CONFIGURATIONS]
    description = (
        "Pairwise matchups on CogsGuard Machina1 with varied agent splits (2+6, 6+2, 4+4); "
        "scored by participation-weighted average"
    )
