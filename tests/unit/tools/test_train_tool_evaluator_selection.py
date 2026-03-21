from metta.common.util.fs import get_repo_root


def test_train_tool_routes_external_envs_to_external_evaluator() -> None:
    source = (get_repo_root() / "metta/tools/train.py").read_text()

    assert 'if self.training_env.source == "external":' in source
    assert "return ExternalEvaluator(" in source


def test_train_tool_skips_eval_component_when_interval_disabled() -> None:
    source = (get_repo_root() / "metta/tools/train.py").read_text()

    assert "if self.evaluator.epoch_interval <= 0:" in source
    assert "return NoOpEvaluator()" in source
