from metta.app_backend.tournament.commissioners.beta_cvc import BetaCvcCommissioner
from metta.app_backend.tournament.commissioners.mock import MockMatchExecutionMixin


class MockFreeplayCommissioner(MockMatchExecutionMixin, BetaCvcCommissioner):
    season_name = "freeplay-mock"
    display_name = "Freeplay Mock"
    summary = "Fast local-only mock freeplay with deterministic scores, no jobs"
    promotion_min_score = 0.0
