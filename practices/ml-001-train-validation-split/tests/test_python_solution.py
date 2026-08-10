"""Pytest suite for practice ml-001 (train/validation/test splitting).

Imports ``solutions/solution.py`` via importlib so the tests run from any
working directory (repo root, practice folder, or tests folder).
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np

SOLUTION_PATH = Path(__file__).resolve().parent.parent / "solutions" / "solution.py"


def _load_solution():
    spec = importlib.util.spec_from_file_location("ml001_solution", SOLUTION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sol = _load_solution()


def test_split_sizes_and_partition() -> None:
    """60/20/20 of n=1500 gives 900/300/300 disjoint indices covering all rows."""
    _, y, _ = sol.make_synthetic_data()
    tr, va, te = sol.stratified_three_way_split(y)
    assert (tr.size, va.size, te.size) == (900, 300, 300)
    combined = np.concatenate([tr, va, te])
    assert combined.size == y.size
    assert np.array_equal(np.sort(combined), np.arange(y.size))  # disjoint + full


def test_split_is_stratified() -> None:
    """Each split's positive share is within 2 points of the overall share."""
    _, y, _ = sol.make_synthetic_data()
    tr, va, te = sol.stratified_three_way_split(y)
    overall = y.mean()
    for idx in (tr, va, te):
        assert abs(y[idx].mean() - overall) < 0.02


def test_target_encode_train_only_ignores_heldout_labels() -> None:
    """Flipping a held-out label must not change a train-only encoding."""
    _, y, group = sol.make_synthetic_data()
    tr, va, _ = sol.stratified_three_way_split(y)
    enc_before = sol.target_encode(group, y, tr)
    y_flipped = y.copy()
    y_flipped[va] = 1 - y_flipped[va]  # rewrite every validation label
    enc_after = sol.target_encode(group, y_flipped, tr)
    assert np.allclose(enc_before, enc_after)
    # ...whereas an all-rows encoding does react to held-out labels (the leak)
    all_idx = np.arange(y.size)
    leaky_before = sol.target_encode(group, y, all_idx)
    leaky_after = sol.target_encode(group, y_flipped, all_idx)
    assert not np.allclose(leaky_before, leaky_after)


def test_standardize_uses_only_fit_statistics() -> None:
    """Standardized fit block has mean 0 / sd 1; other blocks reuse its stats."""
    x, y, _ = sol.make_synthetic_data()
    tr, va, _ = sol.stratified_three_way_split(y)
    x_tr_scaled, x_va_scaled = sol.standardize(x[tr], x[tr], x[va])
    assert np.allclose(x_tr_scaled.mean(axis=0), 0.0, atol=1e-10)
    assert np.allclose(x_tr_scaled.std(axis=0), 1.0, atol=1e-10)
    expected_va = (x[va] - x[tr].mean(axis=0)) / x[tr].std(axis=0)
    assert np.allclose(x_va_scaled, expected_va)


def test_auc_score_known_values() -> None:
    """AUC is 1 for a perfect ranking, 0.5 for a constant score."""
    y = np.array([0, 0, 1, 1])
    assert sol.auc_score(y, np.array([0.1, 0.2, 0.8, 0.9])) == 1.0
    assert sol.auc_score(y, np.array([0.5, 0.5, 0.5, 0.5])) == 0.5


def test_end_to_end_experiments() -> None:
    """Full pipeline reproduces the documented qualitative findings."""
    res = sol.run_experiments()
    # 1. standardizing before vs after splitting is negligible here
    assert res["std_val_acc_abs_diff"] < 0.02
    # 2. leaky target encoding fabricates signal on a pure-noise feature
    assert res["te_val_auc_leaky"] > 0.75
    assert abs(res["te_val_auc_proper"] - 0.5) < 0.10
    assert res["te_val_auc_leaky"] > res["te_val_auc_proper"] + 0.20
    # 3. the unconstrained tree overfits; regularization shrinks the gap
    assert res["tree_overfit_train_acc"] >= 0.99
    assert res["tree_overfit_gap"] > res["tree_reg_gap"] + 0.05
    # 4. tuning on validation picks a sane depth; test accuracy is honest
    assert 1 <= res["best_depth"] <= 12
    assert 0.80 <= res["final_test_acc"] <= 1.0
