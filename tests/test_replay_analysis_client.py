from metta.replay_analysis import ReplayAnalysisClient


def test_replay_analysis_prompt_uses_hub_not_assembler() -> None:
    client = ReplayAnalysisClient.__new__(ReplayAnalysisClient)

    prompt = client._create_system_prompt()

    assert "**Hub**" in prompt
    assert "Equip or switch agent roles" in prompt
    assert "Assembler" not in prompt
