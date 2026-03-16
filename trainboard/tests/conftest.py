import pytest

from metta.trainingboard.testing import make_execution_scores, make_llm_scores, make_paper, make_run_sample


@pytest.fixture(name="make_paper")
def make_paper_fixture():
    return make_paper


@pytest.fixture(name="make_execution_scores")
def make_execution_scores_fixture():
    return make_execution_scores


@pytest.fixture(name="make_llm_scores")
def make_llm_scores_fixture():
    return make_llm_scores


@pytest.fixture(name="make_wandb_sample")
def make_wandb_sample_fixture():
    return make_run_sample
