#!/usr/bin/env python3
"""Test for curriculum configuration serialization and deserialization.

This test ensures that configs can be serialized to JSON and deserialized
back to identical configs.
"""

import unittest

import metta.rl.curriculum as cc
import mettagrid.builder.envs as eb
from metta.rl.curriculum import (
    BucketedTaskGenerator,
    CurriculumEnvConfig,
    PolicyPoolGenerator,
    SingleTaskGenerator,
    StaticTransformSetGenerator,
    TaskGeneratorSet,
)
from metta.rl.curriculum.task_generator import Span
from mettagrid.config.reward_config import inventoryReward


class TestCurriculumEnvConfigSerialization(unittest.TestCase):
    """Test curriculum configuration serialization/deserialization round-trip."""

    def test_single_task_generator(self):
        """Test `SingleTaskGenerator.Config` round-trip."""
        arena = eb.make_arena(num_agents=2)
        single_config = SingleTaskGenerator.Config(mg_config=arena)
        original = CurriculumEnvConfig(task_generator=single_config, num_active_tasks=10)

        # Serialize and deserialize
        json_str = original.model_dump_json()
        restored = CurriculumEnvConfig.model_validate_json(json_str)

        # Check they serialize to the same JSON
        self.assertEqual(original.model_dump_json(), restored.model_dump_json())

    def test_sliced_task_generator(self):
        """Test `BucketedTaskGenerator.Config` round-trip."""
        arena = eb.make_arena(num_agents=4)
        arena_tasks = cc.BucketedTaskGenerator.Config(child_generator_config=cc.single_task(arena))

        # Add various bucket types
        arena_tasks.add_bucket("game.level_map.width", [10, 20, 30])
        arena_tasks.add_bucket("game.level_map.height", [10, 20, 30])
        arena_tasks.add_bucket("game.agent.rewards.ore_red.weight", [0, Span(0, 1.0)])

        original = CurriculumEnvConfig(task_generator=arena_tasks)
        # Serialize and deserialize
        json_str = original.model_dump_json()
        restored = CurriculumEnvConfig.model_validate_json(json_str)

        # Check they serialize to the same JSON
        self.assertEqual(original.model_dump_json(), restored.model_dump_json())

    def test_bucketed_reward_overrides_materialize_inventory_rewards(self):
        arena = eb.make_arena(num_agents=4)
        arena_tasks = cc.BucketedTaskGenerator.Config(child_generator_config=cc.single_task(arena))
        arena_tasks.add_bucket("game.agent.rewards.heart.weight", [0.5])
        arena_tasks.add_bucket("game.agent.rewards.heart.max", [2])

        result = arena_tasks.create().get_task(0)

        self.assertEqual(result.config.game.agent.rewards["heart"], inventoryReward("heart", weight=0.5, max=2))

    def test_task_generator_set(self):
        """Test `TaskGeneratorSet.Config` round-trip."""
        arena1 = eb.make_arena(num_agents=2)
        arena2 = eb.make_arena(num_agents=4)

        single1 = SingleTaskGenerator.Config(mg_config=arena1)
        single2 = SingleTaskGenerator.Config(mg_config=arena2)

        set_config = TaskGeneratorSet.Config(task_generators=[single1, single2], weights=[0.5, 0.5])
        original = CurriculumEnvConfig(task_generator=set_config, num_active_tasks=20)

        # Serialize and deserialize
        json_str = original.model_dump_json()
        restored = CurriculumEnvConfig.model_validate_json(json_str)

        # Check they serialize to the same JSON
        self.assertEqual(original.model_dump_json(), restored.model_dump_json())

    def test_config_type_path_deserializes_to_nested_config(self):
        """Test that task-generator config FQCNs validate through the generic open-config path."""
        arena = eb.make_arena(num_agents=2)
        payload = {
            "task_generator": {
                "type": "metta.rl.curriculum.task_generator.SingleTaskGenerator.Config",
                "mg_config": arena.model_dump(),
            },
            "num_active_tasks": 10,
        }

        restored = CurriculumEnvConfig.model_validate(payload)

        task_generator = restored.task_generator
        assert isinstance(task_generator, SingleTaskGenerator.Config)
        self.assertEqual(task_generator.mg_config.model_dump(), arena.model_dump())

    def test_nested_configs_stay_bound_to_generator_classes(self):
        """Nested task-generator configs should create their owning generators directly."""
        arena = eb.make_arena(num_agents=1)

        self.assertIs(SingleTaskGenerator.Config.generator_cls(), SingleTaskGenerator)
        self.assertIs(TaskGeneratorSet.Config.generator_cls(), TaskGeneratorSet)
        self.assertIs(BucketedTaskGenerator.Config.generator_cls(), BucketedTaskGenerator)

        generator = SingleTaskGenerator.Config(mg_config=arena).create()

        self.assertIsInstance(generator, SingleTaskGenerator)

    def test_deeply_nested_sliced(self):
        """Test nested `BucketedTaskGenerator.Config` round-trip."""
        arena = eb.make_arena(num_agents=2)

        # Create inner bucketed config
        inner_tasks = cc.BucketedTaskGenerator.Config(child_generator_config=cc.single_task(arena))
        inner_tasks.add_bucket("game.level_map.width", [5, 10])

        # Create outer bucketed config with inner as child
        outer_config = BucketedTaskGenerator.Config(
            child_generator_config=inner_tasks, buckets={"game.level_map.height": [15, 20]}
        )

        original = CurriculumEnvConfig(task_generator=outer_config)

        # Serialize and deserialize
        json_str = original.model_dump_json()
        restored = CurriculumEnvConfig.model_validate_json(json_str)

        # Check they serialize to the same JSON
        self.assertEqual(original.model_dump_json(), restored.model_dump_json())

    def test_value_ranges(self):
        """Test that ValueRange objects survive round-trip."""
        arena = eb.make_arena(num_agents=1)
        arena_tasks = cc.BucketedTaskGenerator.Config(child_generator_config=cc.single_task(arena))

        # Add bucket with ValueRange
        arena_tasks.add_bucket("test.param", [0, Span(0.5, 1.5), 2])

        original = CurriculumEnvConfig(task_generator=arena_tasks)

        # Serialize and deserialize
        json_str = original.model_dump_json()
        restored = CurriculumEnvConfig.model_validate_json(json_str)

        # Check they serialize to the same JSON
        self.assertEqual(original.model_dump_json(), restored.model_dump_json())

    def test_overrides_ignore_transform_list_outputs(self):
        generator = StaticTransformSetGenerator.Config(overrides={"unused.path": 1}).create()

        task = generator.get_task(0)

        self.assertEqual(task.config, [])

    def test_overrides_ignore_policy_uri_outputs(self):
        generator = PolicyPoolGenerator.Config(initial_uris=["file://policy-a"], overrides={"unused.path": 1}).create()

        task = generator.get_task(0)

        self.assertEqual(task.config, "file://policy-a")


if __name__ == "__main__":
    unittest.main()
