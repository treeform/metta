import pytest

import mettagrid.builder.envs as eb
from metta.rl.curriculum import CurriculumEnvConfig, SingleTaskGenerator


def test_curriculum_config_allows_num_active_tasks_up_to_max_task_id_plus_one() -> None:
    env = eb.make_arena(num_agents=1)
    CurriculumEnvConfig(task_generator=SingleTaskGenerator.Config(mg_config=env), max_task_id=1, num_active_tasks=2)


def test_curriculum_config_rejects_num_active_tasks_above_max_task_id_plus_one() -> None:
    env = eb.make_arena(num_agents=1)
    with pytest.raises(ValueError, match="max_task_id\\+1"):
        CurriculumEnvConfig(task_generator=SingleTaskGenerator.Config(mg_config=env), max_task_id=1, num_active_tasks=3)
