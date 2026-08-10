"""Tests for practice ml-003 (Python solution).

The solution module is loaded from its file path via importlib so the suite
works no matter where pytest is invoked from. Run from the repo root with:

    python -m pytest practices/ml-003-forest-vs-xgboost/tests -q
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

_SOLUTION_PATH = Path(__file__).resolve().parents[1] / "solutions" / "solution.py"


def _load_solution():
    spec = importlib.util.spec_from_file_location("ml003_solution", _SOLUTION_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["ml003_solution"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def solution():
    """The solution module, imported once for the whole suite."""
    return _load_solution()


@pytest.fixture(scope="module")
def small_split(solution):
    """A small, fast train/validation split shared by the model tests."""
    X, y = solution.make_data(n_rows=600, seed=7)
    return solution.split_data(X, y, valid_frac=0.25, seed=7)


def test_make_data_shape_columns_and_reproducibility(solution):
    X, y = solution.make_data(n_rows=200, seed=123)
    assert X.shape == (200, 8)
    assert list(X.columns) == [f"f{i}" for i in range(1, 9)]
    assert len(y) == 200 and y.name == "y"
    # Same seed -> identical data; different seed -> different data.
    X2, y2 = solution.make_data(n_rows=200, seed=123)
    pd.testing.assert_frame_equal(X, X2)
    assert np.allclose(y, y2)
    X3, _ = solution.make_data(n_rows=200, seed=124)
    assert not np.allclose(X.to_numpy(), X3.to_numpy())


def test_split_data_is_a_partition(solution):
    X, y = solution.make_data(n_rows=200, seed=5)
    X_tr, X_va, y_tr, y_va = solution.split_data(X, y, valid_frac=0.2, seed=5)
    assert len(X_tr) + len(X_va) == len(X)
    assert len(X_va) == 40
    # No row index appears in both parts.
    assert set(X_tr.index).isdisjoint(set(X_va.index))
    assert list(X_tr.index) == list(y_tr.index)
    assert list(X_va.index) == list(y_va.index)


def test_rmse_matches_hand_computed_value(solution):
    # errors 3 and 4 -> RMSE = sqrt((9 + 16) / 2) = sqrt(12.5)
    assert solution.rmse(np.array([0.0, 0.0]), np.array([3.0, 4.0])) == pytest.approx(
        np.sqrt(12.5)
    )
    assert solution.rmse(np.array([1.0, 2.0]), np.array([1.0, 2.0])) == 0.0


def test_random_forest_beats_mean_baseline(solution, small_split):
    X_tr, X_va, y_tr, y_va = small_split
    baseline = solution.rmse(y_va, np.full(len(y_va), float(y_tr.mean())))
    rf_rmse = solution.rf_validation_rmse(X_tr, y_tr, X_va, y_va, n_estimators=50)
    assert rf_rmse < baseline


def test_xgb_early_stopping_stays_within_budget_and_beats_baseline(
    solution, small_split
):
    X_tr, X_va, y_tr, y_va = small_split
    baseline = solution.rmse(y_va, np.full(len(y_va), float(y_tr.mean())))
    model, best_iter, es_rmse = solution.fit_xgb_early_stopping(
        X_tr, y_tr, X_va, y_va, learning_rate=0.30, max_rounds=300, patience=20
    )
    assert 0 <= best_iter < 300
    assert es_rmse < baseline
    # predict() after early stopping must reproduce the reported RMSE.
    assert solution.rmse(y_va, model.predict(X_va)) == pytest.approx(es_rmse)


def test_importance_overlap_bounds(solution):
    a = pd.Series([0.5, 0.3, 0.1, 0.05, 0.05], index=list("abcde"))
    b = pd.Series([0.05, 0.05, 0.1, 0.3, 0.5], index=list("abcde"))
    assert solution.importance_overlap(a, a, k=3) == 3
    assert solution.importance_overlap(a, b, k=2) == 0
    assert solution.top_features(a, k=2) == ["a", "b"]


def test_end_to_end_main_prints_key_results(solution, capsys):
    solution.main()
    out = capsys.readouterr().out
    assert "Validation RMSE vs ensemble size" in out
    assert "Best iteration:" in out
    assert "Top-3 overlap:" in out
    assert "Baseline RMSE" in out
    # No stray emoji or non-ASCII output on the Windows console.
    assert all(ord(ch) < 128 for ch in out)
