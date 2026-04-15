from cogames.variants import VariantRegistry
from metta.games.diplomacy.game import DiplomacyGame
from metta.games.diplomacy.tree_curriculum import (
    DiplomacyTreeTaskGenerator,
    build_diplomacy_tree_nodes,
    make_diplomacy_tree_curriculum,
)
from metta.games.diplomacy.variants import DIPLOMACY_INTERFACE_VARIANTS
from metta.games.games import make_game
from metta.rl.curriculum import Curriculum
from metta.rl.curriculum.learning_progress_algorithm import LearningProgressConfig


def test_diplomacy_tree_nodes_are_dependency_closed_and_multi_depth() -> None:
    nodes = build_diplomacy_tree_nodes()
    assert nodes

    depths = {node.depth for node in nodes}
    assert min(depths) == 1
    assert max(depths) >= 2

    seen: set[tuple[str, ...]] = set()
    for node in nodes:
        assert node.variants not in seen
        seen.add(node.variants)

        registry = VariantRegistry()
        registry.run_configure(list(node.mechanics), preferred_modules=DiplomacyGame.variant_module_prefixes())
        assert node.variants == tuple(registry.configured_names())


def test_diplomacy_tree_task_generator_scopes_env_to_full_interface() -> None:
    generator = DiplomacyTreeTaskGenerator.Config(
        num_agents=8,
        max_steps=200,
        max_combination_size=2,
    ).create()

    task_env = generator.get_task(0).config
    full_env = make_game(
        "diplomacy",
        num_agents=8,
        max_steps=200,
        variants=DIPLOMACY_INTERFACE_VARIANTS,
    )

    assert task_env.game.resource_names == full_env.game.resource_names
    assert task_env.game.id_map().tag_names() == full_env.game.id_map().tag_names()
    assert task_env.game.actions.actions() == full_env.game.actions.actions()


def test_make_diplomacy_tree_curriculum_defaults_to_learning_progress() -> None:
    curriculum = make_diplomacy_tree_curriculum(num_agents=8, max_steps=200)
    assert isinstance(curriculum.algorithm_config, LearningProgressConfig)
    assert curriculum.task_generator.generator_cls() is DiplomacyTreeTaskGenerator


def test_make_diplomacy_tree_curriculum_uses_diplomacy_config_defaults() -> None:
    defaults = DiplomacyTreeTaskGenerator.Config()
    env_cfg = Curriculum(make_diplomacy_tree_curriculum()).get_task().config

    assert env_cfg.game.num_agents == defaults.num_agents
    assert env_cfg.game.max_steps == defaults.max_steps
