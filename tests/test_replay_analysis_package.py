from metta.replay_analysis import ReplayAnalysisClient


def test_replay_analysis_package_exports_client() -> None:
    assert ReplayAnalysisClient.__module__ == "metta.replay_analysis.llm_client"
