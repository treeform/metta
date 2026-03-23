from __future__ import annotations

import ast
from pathlib import Path


def test_cogsguard_train_does_not_expose_unused_efficientzero_consistency_overrides() -> None:
    source = Path("recipes/experiment/cogsguard.py").read_text()
    module = ast.parse(source)
    train_fn = next(node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == "train")
    arg_names = {arg.arg for arg in train_fn.args.args}

    assert "efficientzero_consistency_coef" not in arg_names
    assert "efficientzero_consistency_decay" not in arg_names
    assert "efficientzero_consistency_horizon" not in arg_names
    assert "efficientzero_consistency_hidden" not in arg_names
