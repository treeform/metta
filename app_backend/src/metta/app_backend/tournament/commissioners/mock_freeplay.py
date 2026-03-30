from metta.app_backend.tournament.commissioners.beta_cvc import BetaCvcCommissioner
from metta.app_backend.tournament.commissioners.mock import MockMatchExecutionMixin


class MockFreeplayCommissioner(MockMatchExecutionMixin, BetaCvcCommissioner):
    season_name = "freeplay-mock"
    display_name = "Freeplay Mock"
    summary = (
        "CvC freeplay: policies qualify via self-play, then play 20 matches against random partners (mock, no jobs)"
    )
    promotion_min_score = 0.0
