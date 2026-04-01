from metta.app_backend.tournament.commissioners.beta import BetaCommissioner
from metta.app_backend.tournament.referees.four_score import FourScoreFreeplayReferee, FourScoreSelfPlayReferee


class BetaFourScoreCommissioner(BetaCommissioner):
    season_name = "beta-four-score"
    display_name = "Four Score Freeplay"
    referees = {
        "qualifying": FourScoreSelfPlayReferee(),
        "competition": FourScoreFreeplayReferee(),
    }
    summary = "Four Score: policies qualify via self-play, then 4-player freeplay with rotated corner assignments"
    promotion_min_score = 0.05
