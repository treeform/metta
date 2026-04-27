from __future__ import annotations

import pytest
from glp.core.loss import LossConfig
from glp.core.registry import LossRegistry


class DummyConfig(LossConfig):
    coef: float = 1.0


def test_add_and_iterate():
    reg = LossRegistry()
    reg.add("a", DummyConfig(coef=0.1))
    reg.add("b", DummyConfig(coef=0.2))

    names = list(reg)
    assert names == ["a", "b"]
    assert len(reg) == 2
    assert reg["a"].coef == 0.1


def test_replace():
    reg = LossRegistry()
    reg.add("a", DummyConfig(coef=0.1))
    reg.replace("a", DummyConfig(coef=0.9))
    assert reg["a"].coef == 0.9


def test_replace_missing_raises():
    reg = LossRegistry()
    with pytest.raises(KeyError):
        reg.replace("nonexistent", DummyConfig())


def test_duplicate_add_raises():
    reg = LossRegistry()
    reg.add("a", DummyConfig())
    with pytest.raises(ValueError):
        reg.add("a", DummyConfig())


def test_remove():
    reg = LossRegistry()
    reg.add("a", DummyConfig(coef=0.5))
    removed = reg.remove("a")
    assert removed.coef == 0.5
    assert "a" not in reg


def test_contains():
    reg = LossRegistry()
    reg.add("x", DummyConfig())
    assert "x" in reg
    assert "y" not in reg


def test_items():
    reg = LossRegistry()
    reg.add("c1", DummyConfig(coef=1.0))
    reg.add("c2", DummyConfig(coef=2.0))
    items = list(reg.items())
    assert len(items) == 2
    assert items[0][0] == "c1"
    assert items[1][0] == "c2"
