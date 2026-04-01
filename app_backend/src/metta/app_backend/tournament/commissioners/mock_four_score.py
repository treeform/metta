from metta.app_backend.tournament.commissioners.beta_four_score import BetaFourScoreCommissioner
from metta.app_backend.tournament.commissioners.mock import MockMatchExecutionMixin


class MockFourScoreCommissioner(MockMatchExecutionMixin, BetaFourScoreCommissioner):
    season_name = "four-score-mock"
    display_name = "Four Score Mock"
    summary = "Four Score freeplay: 4-player matches with rotated corners (mock, no jobs)"
    promotion_min_score = 0.0
