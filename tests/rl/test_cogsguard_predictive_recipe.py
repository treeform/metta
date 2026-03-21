from types import SimpleNamespace

import pytest

from metta.agent.policies.default_future_attr_pred import DefaultFutureAttrPredConfig
from metta.rl.loss.future_attribute_prediction import FutureAttributePredictionLossConfig
from metta.rl.loss.muesli import MuesliConfig
from recipes.experiment import cogsguard_predictive


class _LossRegistry:
    def __init__(self) -> None:
        self.losses = {"ppo_critic": object(), "ppo_actor": object()}

    def __getitem__(self, key: str) -> object:
        return self.losses[key]


def _make_fake_tool() -> SimpleNamespace:
    return SimpleNamespace(
        trainer=SimpleNamespace(losses=_LossRegistry()),
        trajectory_isolation=SimpleNamespace(slices=[SimpleNamespace(losses=["ppo_critic", "ppo_actor"])]),
    )


@pytest.mark.parametrize(
    ("mode", "loss_name"),
    [
        ("vic_rec_core", "vic_rec_core"),
        ("world_model", "world_model"),
        ("ada_world", "ada_world"),
        ("muesli", "muesli"),
    ],
)
def test_train_inserts_selected_predictive_loss_between_ppo_losses(mode: str, loss_name: str) -> None:
    tool = _make_fake_tool()
    cogsguard_predictive._insert_mode_loss(
        tool,
        mode=mode,
        use_retrace=True,
        vic_rec_core=None,
        world_model=None,
        ada_world=None,
        muesli=None,
        fap=None,
    )

    ordered_losses = list(tool.trainer.losses.losses)
    assert loss_name in ordered_losses
    assert ordered_losses.index("ppo_critic") < ordered_losses.index(loss_name) < ordered_losses.index("ppo_actor")

    default_slice = tool.trajectory_isolation.slices[0]
    assert loss_name in default_slice.losses
    assert (
        default_slice.losses.index("ppo_critic")
        < default_slice.losses.index(loss_name)
        < default_slice.losses.index("ppo_actor")
    )


def test_fap_mode_uses_default_future_attr_pred_architecture() -> None:
    architecture = cogsguard_predictive._resolve_policy_architecture(mode="fap", policy_architecture=None)

    assert isinstance(architecture, DefaultFutureAttrPredConfig)


def test_fap_mode_appends_future_attr_pred_loss() -> None:
    tool = _make_fake_tool()
    cogsguard_predictive._insert_mode_loss(
        tool,
        mode="fap",
        use_retrace=True,
        vic_rec_core=None,
        world_model=None,
        ada_world=None,
        muesli=None,
        fap=None,
    )

    ordered_losses = list(tool.trainer.losses.losses)
    assert ordered_losses[-1] == "future_attr_pred"
    assert isinstance(tool.trainer.losses["future_attr_pred"], FutureAttributePredictionLossConfig)

    default_slice = tool.trajectory_isolation.slices[0]
    assert default_slice.losses[-1] == "future_attr_pred"


def test_muesli_mode_respects_use_retrace_flag() -> None:
    tool = _make_fake_tool()
    cogsguard_predictive._insert_mode_loss(
        tool,
        mode="muesli",
        use_retrace=False,
        vic_rec_core=None,
        world_model=None,
        ada_world=None,
        muesli=None,
        fap=None,
    )

    muesli_cfg = tool.trainer.losses["muesli"]
    assert isinstance(muesli_cfg, MuesliConfig)
    assert muesli_cfg.use_retrace is False
    assert muesli_cfg.prior_forward_minibatch_size == 4096
