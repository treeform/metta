from metta.games.games import make_game
from metta.games.overcooked.tree_curriculum import (
    OvercookedTreeTaskGenerator,
)
from metta.games.overcooked.variants import OVERCOOKED_INTERFACE_VARIANTS, OVERCOOKED_MECHANICS, parse_variants
from metta.rl.curriculum.learning_progress_algorithm import LearningProgressConfig
from metta.rl.curriculum.tree_curriculum import build_tree_nodes, make_tree_curriculum


def test_overcooked_tree_nodes_are_dependency_closed_and_multi_depth() -> None:
    nodes = build_tree_nodes(game="overcooked", mechanics=OVERCOOKED_MECHANICS)
    assert nodes

    depths = {node.depth for node in nodes}
    assert min(depths) == 1
    assert max(depths) >= 3

    seen: set[tuple[str, ...]] = set()
    for node in nodes:
        assert node.variants not in seen
        seen.add(node.variants)

        assert node.variants == tuple(variant.name for variant in parse_variants(list(node.mechanics)))


def test_overcooked_tree_task_generator_scopes_env_to_full_interface() -> None:
    generator = OvercookedTreeTaskGenerator.Config(
        num_agents=8,
        max_steps=200,
        max_combination_size=2,
    ).create()

    task_env = generator.get_task(0).config
    full_env = make_game(
        "overcooked",
        num_agents=8,
        max_steps=200,
        variants=["full"],
    )

    assert task_env.game.resource_names == full_env.game.resource_names
    assert task_env.game.id_map().tag_names() == full_env.game.id_map().tag_names()
    assert task_env.game.actions.actions() == full_env.game.actions.actions()

    for task_id in range(1, 6):
        next_env = generator.get_task(task_id).config
        assert next_env.game.resource_names == full_env.game.resource_names
        assert next_env.game.id_map().tag_names() == full_env.game.id_map().tag_names()


def test_overcooked_tree_curriculum_defaults_to_learning_progress() -> None:
    curriculum = make_tree_curriculum(
        game="overcooked",
        mechanics=OVERCOOKED_MECHANICS,
        num_agents=8,
        max_steps=180,
        interface_variants=OVERCOOKED_INTERFACE_VARIANTS,
        task_generator_config_cls=OvercookedTreeTaskGenerator.Config,
    )
    assert isinstance(curriculum.algorithm_config, LearningProgressConfig)
    assert curriculum.task_generator.generator_cls() is OvercookedTreeTaskGenerator


def test_overcooked_tree_curriculum_keeps_full_interface_with_subset_mechanics() -> None:
    curriculum = make_tree_curriculum(
        game="overcooked",
        mechanics=["salad_recipe"],
        num_agents=8,
        max_steps=180,
        max_combination_size=1,
        interface_variants=OVERCOOKED_INTERFACE_VARIANTS,
        task_generator_config_cls=OvercookedTreeTaskGenerator.Config,
    )
    generator = curriculum.task_generator.create()

    task_env = generator.get_task(0).config
    full_env = make_game(
        "overcooked",
        num_agents=8,
        max_steps=180,
        variants=["full"],
    )

    assert task_env.game.resource_names == full_env.game.resource_names
    assert task_env.game.id_map().tag_names() == full_env.game.id_map().tag_names()
    assert task_env.game.actions.actions() == full_env.game.actions.actions()


def test_overcooked_mechanics_list_is_non_empty() -> None:
    mechanics = OVERCOOKED_MECHANICS
    assert mechanics
    assert mechanics[0] == "salad_recipe"


def test_overcooked_mechanics_excludes_interface_and_internal_variants() -> None:
    assert "full" not in OVERCOOKED_MECHANICS
    assert "reset_mechanics" not in OVERCOOKED_MECHANICS
    assert "queue_orders" not in OVERCOOKED_MECHANICS
    assert {
        "salad_recipe",
        "soup_recipe",
        "fries_recipe",
        "dishwashing",
        "soup_burn",
        "fries_burn",
    } == set(OVERCOOKED_MECHANICS)
