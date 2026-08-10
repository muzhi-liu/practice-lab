"""Tests for practice ml-002 (as-of price join), importing solutions/solution.py.

Run from the repository root:
    python -m pytest practices/ml-002-asof-price-join/tests -q
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

SOLUTION_PATH = Path(__file__).resolve().parents[1] / "solutions" / "solution.py"


def _load_solution():
    spec = importlib.util.spec_from_file_location("ml002_solution", SOLUTION_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


sol = _load_solution()


@pytest.fixture(scope="module")
def data() -> tuple[pd.DataFrame, pd.DataFrame]:
    return sol.make_synthetic_data()


# ---------------------------------------------------------------- data shape


def test_synthetic_data_shape_and_reproducibility(data):
    orders, price_history = data
    assert list(orders.columns) == ["order_id", "product_id", "order_datetime"]
    assert list(price_history.columns) == ["product_id", "price", "effective_from"]
    assert len(orders) == 400
    assert orders["order_id"].is_unique
    assert price_history["product_id"].nunique() == 60
    # 1-5 price versions per product
    per_product = price_history.groupby("product_id").size()
    assert per_product.between(1, 5).all()
    # no duplicate (product, effective_from) pairs
    assert not price_history.duplicated(["product_id", "effective_from"]).any()
    # same seed -> identical tables
    orders2, price_history2 = sol.make_synthetic_data()
    pd.testing.assert_frame_equal(orders, orders2)
    pd.testing.assert_frame_equal(price_history, price_history2)


# ------------------------------------------------- hand-built tiny example


def test_asof_join_tiny_example_boundaries():
    """Exact-timestamp boundary uses <=, and no-price-yet orders get NaN."""
    price_history = pd.DataFrame(
        {
            "product_id": ["A", "A", "A", "B"],
            "price": [10.0, 12.0, 9.0, 50.0],
            "effective_from": pd.to_datetime(
                ["2025-01-01", "2025-03-01", "2025-09-01", "2025-06-15"]
            ),
        }
    )
    orders = pd.DataFrame(
        {
            "order_id": ["O1", "O2", "O3", "O4"],
            "product_id": ["A", "A", "A", "B"],
            "order_datetime": pd.to_datetime(
                ["2025-02-15", "2025-03-01", "2025-12-31", "2025-06-01"]
            ),
        }
    )
    result = sol.asof_price_join(orders, price_history)
    by_id = result.set_index("order_id")["price"]
    assert by_id["O1"] == 10.0  # Mar 1 change not yet in effect
    assert by_id["O2"] == 12.0  # boundary: effective exactly at order time applies
    assert by_id["O3"] == 9.0   # latest version by year end
    assert pd.isna(by_id["O4"])  # B not priced until Jun 15 -> no price yet


def test_filter_groupby_matches_merge_asof(data):
    orders, price_history = data
    a = sol.asof_price_join(orders, price_history)
    b = sol.filter_groupby_price_join(orders, price_history)
    pd.testing.assert_frame_equal(a, b)


# ------------------------------------------------------ invariants at scale


def test_asof_join_one_row_per_order_and_no_future_prices(data):
    orders, price_history = data
    result = sol.asof_price_join(orders, price_history)
    assert len(result) == len(orders)
    assert result["order_id"].is_unique
    matched = result.dropna(subset=["price"])
    assert (matched["effective_from"] <= matched["order_datetime"]).all()
    # missing prices only for orders before the product's first price
    first_price = price_history.groupby("product_id")["effective_from"].min()
    missing = result[result["price"].isna()]
    assert len(missing) > 0  # the seeded data includes this edge case
    assert (
        missing["order_datetime"]
        < missing["product_id"].map(first_price)
    ).all()


def test_naive_join_duplicates_and_future_prices(data):
    orders, price_history = data
    naive = sol.naive_price_join(orders, price_history)
    assert len(naive) > len(orders)  # duplication
    assert (naive["effective_from"] > naive["order_datetime"]).sum() > 0  # lookahead


# ------------------------------------------------------------- end-to-end


def test_main_end_to_end(capsys):
    results = sol.main()
    out = capsys.readouterr().out
    assert "As-of join" in out
    assert results["asof_rows"] == results["n_orders"] == 400
    assert results["naive_rows"] > results["n_orders"]
    assert results["naive_future_price_rows"] > 0
    assert results["orders_no_price_yet"] > 0
    # the two wrong approaches disagree with the correct revenue
    assert results["revenue_latest_price_shortcut"] != results["revenue_correct"]
    assert results["revenue_naive_row_sum"] > results["revenue_correct"]
