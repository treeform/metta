import pytest

from metta.games.games import make_game
from metta.games.overcooked.tree_curriculum import OvercookedTreeTaskGenerator
from metta.rl.curriculum import Curriculum
from metta.tools.overcooked_audit import OvercookedAuditTool, OvercookedBalanceSweepTool
from recipes.game import cogs_vs_clips, cogsguard, hunger, overcooked


def test_hunger_train_uses_default_steps_when_max_steps_omitted() -> None:
    tool = hunger.train(num_agents=8, max_steps=None)
    env_cfg = Curriculum(tool.training_env.curriculum).get_task().config
    assert env_cfg.game.max_steps == hunger.DEFAULT_MAX_TRAIN_STEPS


def test_overcooked_train_uses_default_steps_when_max_steps_omitted() -> None:
    tool = overcooked.train(num_agents=8, max_steps=None)
    env_cfg = Curriculum(tool.training_env.curriculum).get_task().config
    assert env_cfg.game.max_steps == overcooked.DEFAULT_MAX_TRAIN_STEPS


def test_overcooked_play_uses_scripted_policy_by_default() -> None:
    tool = overcooked.play(num_agents=8, max_steps=120)
    assert tool.policy_uri == "metta://policy/overcooked_agent"
    assert tool.autostart is True


def test_overcooked_play_defaults_to_four_agents_for_readable_gui() -> None:
    tool = overcooked.play(max_steps=120)
    assert tool.sim.env.game.num_agents == 4


def test_overcooked_train_defaults_to_progression_eval_suite() -> None:
    tool = overcooked.train(num_agents=8, max_steps=120, variants=None)
    eval_names = [sim.name for sim in tool.evaluator.simulations]
    assert eval_names == ["eval_basic", "eval_hard+layout_compact", "eval_rush_hour+layout_tight_flow"]


def test_overcooked_train_uses_tree_curriculum_when_variants_omitted() -> None:
    tool = overcooked.train(num_agents=8, max_steps=120, variants=None)
    assert tool.training_env.curriculum.task_generator.generator_cls() is OvercookedTreeTaskGenerator


def test_overcooked_train_with_variants_uses_single_eval_variant() -> None:
    tool = overcooked.train(num_agents=8, max_steps=120, variants=["hard"])
    assert [sim.name for sim in tool.evaluator.simulations] == ["eval_hard"]


def test_overcooked_audit_recipe_returns_tool_with_parsed_variants() -> None:
    tool = overcooked.audit(num_agents=2, max_steps=180, variants=["hard", "tight_hub"], enforce_gates=True)
    assert isinstance(tool, OvercookedAuditTool)
    assert tool.num_agents == 2
    assert tool.max_steps == 180
    assert tool.variants == "hard,tight_hub"
    assert tool.enforce_gates is True


def test_overcooked_balance_sweep_recipe_returns_tool() -> None:
    tool = overcooked.balance_sweep(agent_counts="1,2", seeds="7,11", recommend_thresholds=True)
    assert isinstance(tool, OvercookedBalanceSweepTool)
    assert tool.agent_counts == "1,2"
    assert tool.seeds == "7,11"
    assert tool.recommend_thresholds is True


def test_overcooked_production_gate_recipe_returns_tool() -> None:
    tool = overcooked.production_gate(num_agents=2, max_steps=None, release_suite="default")
    assert isinstance(tool, overcooked.OvercookedProductionGateTool)
    assert tool.num_agents == 2
    assert tool.max_steps is None
    assert tool.release_suite == "default"


class _FakeTournamentGame:
    def __init__(self, num_agents: int):
        self.num_agents = num_agents

    def generate(self, seed: int):
        assert seed == 0
        return make_game("hunger", num_agents=self.num_agents, max_steps=10_000)


def _patch_tournament_game(
    monkeypatch: pytest.MonkeyPatch,
    game_name: str = "cogsguard_8agents",
    num_agents: int = 8,
) -> None:
    monkeypatch.setattr(
        cogs_vs_clips,
        "_resolve_tournament_game",
        lambda name: _FakeTournamentGame(num_agents) if name == game_name else None,
    )


def test_cogs_vs_clips_namespace_falls_back_for_train(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_tournament_game(monkeypatch)

    tool = cogs_vs_clips.train(env_name="cogsguard_8agents", max_steps=321)
    env_cfg = Curriculum(tool.training_env.curriculum).get_task().config

    assert env_cfg.game.max_steps == 321
    assert tool.evaluator.simulations[0].suite == "cogsguard_8agents"


def test_cogs_vs_clips_namespace_falls_back_for_play(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_tournament_game(monkeypatch)

    tool = cogs_vs_clips.play(env_name="cogsguard_8agents", max_steps=222)
    assert tool.sim.suite == "cogsguard_8agents"
    assert tool.max_steps == 222


def test_cogs_vs_clips_rejects_variant_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_tournament_game(monkeypatch)

    with pytest.raises(ValueError, match="does not support variants overrides"):
        cogs_vs_clips.train(env_name="cogsguard_8agents", variants=["no_clips"])


def test_cogs_vs_clips_rejects_mismatched_cogs(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_tournament_game(monkeypatch)

    with pytest.raises(ValueError, match="fixed num_agents=8"):
        cogs_vs_clips.train(env_name="cogsguard_8agents", cogs=4)


def test_cogsguard_recipe_defaults_to_canonical_env_name(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    sentinel = object()

    def fake_train(**kwargs):
        captured.update(kwargs)
        return sentinel

    monkeypatch.setattr(cogs_vs_clips, "train", fake_train)

    result = cogsguard.train(max_steps=123)
    assert result is sentinel
    assert captured["env_name"] == "cogsguard_8agents"
    assert captured["max_steps"] == 123
