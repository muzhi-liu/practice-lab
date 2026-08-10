"""Tests for practice ml-004 (clean two columns and F1), importing solutions/solution.py.

Run from the repository root:
    python -m pytest practices/ml-004-quick-tour-clean-and-f1/tests -q
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

SOLUTION_PATH = Path(__file__).resolve().parents[1] / "solutions" / "solution.py"


def _load_solution():
    spec = importlib.util.spec_from_file_location("ml004_solution", SOLUTION_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


sol = _load_solution()


@pytest.fixture(scope="module")
def raw() -> pd.DataFrame:
    return sol.make_messy_data()


# ---------------------------------------------------------------- data shape


def test_messy_data_shape_and_reproducibility(raw):
    assert list(raw.columns) == ["customer_id", "is_returning", "spend", "churned"]
    assert len(raw) == 300
    assert raw["customer_id"].is_unique
    # the Boolean column only contains the four spellings plus "yes"
    assert set(raw["is_returning"]) <= {"True", "true", "FALSE", "False", "yes"}
    assert (raw["is_returning"] == "yes").sum() == 6
    # exactly one "$"-prefixed spend and exactly one literal "N/A"
    assert raw["spend"].str.startswith("$").sum() == 1
    assert (raw["spend"] == "N/A").sum() == 1
    assert set(raw["churned"].unique()) == {0, 1}
    # same seed -> identical table
    pd.testing.assert_frame_equal(raw, sol.make_messy_data())


# ------------------------------------------------- hand-built tiny examples


def test_cleaners_on_tiny_examples():
    booleans = sol.clean_boolean(
        pd.Series(["True", "FALSE", "true", "yes", " False "])
    )
    assert booleans.tolist()[:3] == [True, False, True]
    assert pd.isna(booleans.iloc[3])  # "yes" must never be guessed into True
    assert booleans.iloc[4] == False  # noqa: E712 - whitespace+case normalized

    spend = sol.clean_spend(pd.Series(["$12.50", "3.00", "N/A"]))
    assert spend.iloc[0] == 12.50  # "$" stripped, value repaired not dropped
    assert spend.iloc[1] == 3.00
    assert pd.isna(spend.iloc[2])

    with pytest.raises(ValueError):
        sol.clean_spend(pd.Series(["12.50", "not-a-number"]))  # loud, not silent


def test_clean_table_drops_and_reports(raw):
    clean, n_dropped = sol.clean_table(raw)
    # six "yes" + one "N/A" (seeded rows do not overlap for seed 7)
    assert n_dropped == 7
    assert len(clean) == 293
    assert clean["is_returning"].isin([0, 1]).all()
    assert clean["spend"].dtype == float
    assert not clean[["is_returning", "spend"]].isna().any().any()


# ------------------------------------------------------ split and metrics


def test_stratified_split_partitions_and_preserves_shares(raw):
    clean, _ = sol.clean_table(raw)
    train, valid = sol.stratified_split(clean)
    # exact partition of the clean rows
    assert len(train) + len(valid) == len(clean)
    assert set(train.index).isdisjoint(valid.index)
    assert abs(len(train) / len(clean) - 0.7) < 0.02
    # positive share preserved on both sides
    overall = clean["churned"].mean()
    assert abs(train["churned"].mean() - overall) < 0.03
    assert abs(valid["churned"].mean() - overall) < 0.03
    # same seed -> same split
    train2, valid2 = sol.stratified_split(clean)
    pd.testing.assert_frame_equal(train, train2)
    pd.testing.assert_frame_equal(valid, valid2)


def test_precision_recall_f1_known_values_and_guards():
    m = sol.precision_recall_f1(tp=6, fp=2, fn=2)
    assert m["precision"] == pytest.approx(0.75)
    assert m["recall"] == pytest.approx(0.75)
    assert m["f1"] == pytest.approx(0.75)
    # harmonic mean sits below the arithmetic mean when P != R
    m = sol.precision_recall_f1(tp=8, fp=5, fn=20)
    assert m["precision"] == pytest.approx(8 / 13)
    assert m["recall"] == pytest.approx(8 / 28)
    assert m["f1"] == pytest.approx(2 * 8 / (2 * 8 + 5 + 20))
    assert m["f1"] < (m["precision"] + m["recall"]) / 2
    # no predicted positives -> all zeros, no exception
    m = sol.precision_recall_f1(tp=0, fp=0, fn=10)
    assert m == {"precision": 0.0, "recall": 0.0, "f1": 0.0}


def test_confusion_counts_sum_to_n():
    y_true = np.array([1, 1, 0, 0, 1, 0])
    y_pred = np.array([1, 0, 1, 0, 1, 0])
    counts = sol.confusion_counts(y_true, y_pred)
    assert counts == {"tp": 2, "fp": 1, "fn": 1, "tn": 2}
    assert sum(counts.values()) == len(y_true)


# ------------------------------------------------------------- end-to-end


def test_main_end_to_end(capsys):
    results = sol.main()
    out = capsys.readouterr().out
    assert "F1" in out
    assert results["n_raw"] == 300
    assert results["n_dropped"] == 7
    assert results["n_clean"] == results["n_train"] + results["n_valid"]
    assert abs(results["train_pos_share"] - results["valid_pos_share"]) < 0.03
    # the four cells tile the validation set
    assert (
        results["tp"] + results["fp"] + results["fn"] + results["tn"]
        == results["n_valid"]
    )
    assert results["tp"] > 0  # the model does find some positives
    assert 0.0 < results["f1"] < 1.0
    # F1 recomputed from the reported counts matches the reported F1
    again = sol.precision_recall_f1(
        int(results["tp"]), int(results["fp"]), int(results["fn"])
    )
    assert results["f1"] == pytest.approx(again["f1"], abs=1e-4)
