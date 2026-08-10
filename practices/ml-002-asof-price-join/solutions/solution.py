"""Practice ml-002 - As-of joins: prices effective at order time.

Synthetic retail demo. An orders table (order_id, product_id, order_datetime)
must be matched to a price_history table (product_id, price, effective_from)
where prices change over time. The correct price for an order is the most
recent effective_from at or before order_datetime.

The script:
1. generates seeded synthetic data in memory (no files, no downloads),
2. shows why a naive equality join on product_id duplicates orders and can
   attach FUTURE prices,
3. computes the correct match with pandas.merge_asof,
4. reproduces the same result with a filter + groupby-tail approach,
5. quantifies the revenue error of a common wrong shortcut
   ("bill every order at the product's latest price").

Run from any working directory:
    python solution.py
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SEED: int = 42
N_ORDERS: int = 400
N_PRODUCTS: int = 60
CALENDAR_START: str = "2025-01-01"
ORDERS_FIRST_DAY: int = 59  # orders start 2025-03-01 (day 59 of the year)


def make_synthetic_data(
    n_orders: int = N_ORDERS,
    n_products: int = N_PRODUCTS,
    seed: int = SEED,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate seeded synthetic orders and price-history tables.

    Each product gets 1-5 price rows. Most products are priced in Jan-Feb
    2025, but ~15% are first priced only in Jul-Sep, so some early orders
    have no price in effect yet (the tricky edge case). Orders are placed
    Mar-Dec 2025.

    Returns:
        (orders, price_history):
            orders:        order_id, product_id, order_datetime  (n_orders rows)
            price_history: product_id, price, effective_from     (1-5 rows/product)
    """
    rng = np.random.default_rng(seed)
    start = pd.Timestamp(CALENDAR_START)
    product_ids = [f"P{i:03d}" for i in range(1, n_products + 1)]

    hist_rows: list[tuple[str, float, pd.Timestamp]] = []
    for pid in product_ids:
        n_rev = int(rng.integers(1, 6))  # 1-5 price versions
        late_starter = rng.random() < 0.10
        first_day = int(rng.integers(150, 240)) if late_starter else int(rng.integers(0, 60))
        later_days = (
            np.sort(rng.choice(np.arange(first_day + 1, 365), size=n_rev - 1, replace=False))
            if n_rev > 1
            else np.array([], dtype=int)
        )
        days = np.concatenate([[first_day], later_days])
        price = float(rng.uniform(5.0, 120.0))
        for k, day in enumerate(days):
            if k > 0:
                price = max(1.0, price * float(rng.uniform(0.85, 1.25)))
            minute = int(rng.integers(0, 1440))
            ts = start + pd.to_timedelta(int(day) * 1440 + minute, unit="m")
            hist_rows.append((pid, round(price, 2), ts))
    price_history = pd.DataFrame(
        hist_rows, columns=["product_id", "price", "effective_from"]
    )

    order_days = rng.integers(ORDERS_FIRST_DAY, 365, size=n_orders)
    order_minutes = rng.integers(0, 1440, size=n_orders)
    orders = pd.DataFrame(
        {
            "order_id": [f"O{i:04d}" for i in range(1, n_orders + 1)],
            "product_id": rng.choice(product_ids, size=n_orders),
            "order_datetime": [
                start + pd.to_timedelta(int(d) * 1440 + int(m), unit="m")
                for d, m in zip(order_days, order_minutes)
            ],
        }
    )
    return orders, price_history


def naive_price_join(orders: pd.DataFrame, price_history: pd.DataFrame) -> pd.DataFrame:
    """The WRONG approach: plain equality join on product_id.

    Every order matches every price version of its product, so rows are
    duplicated and some attached prices have effective_from AFTER the order.
    Kept here only to measure how bad the mistake is.
    """
    return orders.merge(price_history, on="product_id", how="left")


def asof_price_join(orders: pd.DataFrame, price_history: pd.DataFrame) -> pd.DataFrame:
    """Correct approach: pandas.merge_asof, backward within product_id.

    For each order, attach the price row with the largest effective_from
    satisfying effective_from <= order_datetime. Orders placed before the
    product's first price get NaN price (handled downstream, not dropped).

    Returns one row per order: order_id, product_id, order_datetime,
    price, effective_from -- sorted by order_id.
    """
    left = orders.sort_values("order_datetime", kind="mergesort")
    right = price_history.sort_values("effective_from", kind="mergesort")
    merged = pd.merge_asof(
        left,
        right,
        left_on="order_datetime",
        right_on="effective_from",
        by="product_id",
        direction="backward",  # most recent at or before the order
    )
    return merged.sort_values("order_id").reset_index(drop=True)


def filter_groupby_price_join(
    orders: pd.DataFrame, price_history: pd.DataFrame
) -> pd.DataFrame:
    """Same result as asof_price_join without merge_asof.

    Strategy: join all candidate price versions, keep only those already in
    effect (effective_from <= order_datetime), then take the latest candidate
    per order with groupby(...).tail(1). Finally re-join to the full orders
    table so no-price-yet orders survive with NaN instead of vanishing.
    """
    candidates = orders.merge(price_history, on="product_id", how="inner")
    candidates = candidates[candidates["effective_from"] <= candidates["order_datetime"]]
    candidates = candidates.sort_values(["order_id", "effective_from"], kind="mergesort")
    latest = candidates.groupby("order_id", as_index=False).tail(1)
    out = orders.merge(
        latest[["order_id", "price", "effective_from"]], on="order_id", how="left"
    )
    return out.sort_values("order_id").reset_index(drop=True)


def latest_price_shortcut(orders: pd.DataFrame, price_history: pd.DataFrame) -> pd.DataFrame:
    """Another WRONG approach: bill every order at the product's latest price.

    Fixes the row count but ignores when each order happened, so any order
    placed before the final price change is billed incorrectly.
    """
    latest = (
        price_history.sort_values("effective_from", kind="mergesort")
        .groupby("product_id", as_index=False)
        .tail(1)
    )
    return orders.merge(latest[["product_id", "price"]], on="product_id", how="left")


def main() -> dict[str, float]:
    """Run the full demo and return the key numbers (also printed)."""
    orders, price_history = make_synthetic_data()

    naive = naive_price_join(orders, price_history)
    future_rows = int((naive["effective_from"] > naive["order_datetime"]).sum())

    correct = asof_price_join(orders, price_history)
    alt = filter_groupby_price_join(orders, price_history)

    # The two correct implementations must agree exactly.
    pd.testing.assert_series_equal(correct["price"], alt["price"])
    pd.testing.assert_series_equal(correct["effective_from"], alt["effective_from"])

    missing = int(correct["price"].isna().sum())
    matched = correct.dropna(subset=["price"])
    assert (matched["effective_from"] <= matched["order_datetime"]).all(), (
        "as-of join must never attach a future price"
    )

    revenue_correct = float(correct["price"].sum())
    shortcut = latest_price_shortcut(orders, price_history)
    revenue_shortcut = float(shortcut["price"].sum())
    revenue_naive_sum = float(naive["price"].sum())  # multiple-counts orders

    results: dict[str, float] = {
        "n_orders": float(len(orders)),
        "n_price_rows": float(len(price_history)),
        "n_products": float(price_history["product_id"].nunique()),
        "naive_rows": float(len(naive)),
        "naive_future_price_rows": float(future_rows),
        "asof_rows": float(len(correct)),
        "orders_no_price_yet": float(missing),
        "revenue_correct": round(revenue_correct, 2),
        "revenue_latest_price_shortcut": round(revenue_shortcut, 2),
        "revenue_naive_row_sum": round(revenue_naive_sum, 2),
    }

    print("ml-002  As-of joins: prices effective at order time")
    print("-" * 55)
    print(f"orders:                       {int(results['n_orders'])} rows")
    print(
        f"price history:                {int(results['n_price_rows'])} rows "
        f"across {int(results['n_products'])} products"
    )
    print()
    print("Naive equality join on product_id (WRONG):")
    print(f"  result rows:                {int(results['naive_rows'])} "
          f"(orders duplicated x{results['naive_rows'] / results['n_orders']:.2f})")
    print(f"  rows carrying a FUTURE price: {int(results['naive_future_price_rows'])}")
    print(f"  sum of price column:        {results['revenue_naive_row_sum']:.2f} "
          "(meaningless: multiple-counts orders)")
    print()
    print("As-of join (merge_asof, backward, by product):")
    print(f"  result rows:                {int(results['asof_rows'])} (one per order)")
    print(f"  orders with no price yet:   {int(results['orders_no_price_yet'])}")
    print(f"  correct revenue:            {results['revenue_correct']:.2f}")
    print("  filter+groupby-tail approach agrees exactly: yes")
    print()
    print("Latest-price-per-product shortcut (also WRONG):")
    print(f"  revenue:                    {results['revenue_latest_price_shortcut']:.2f}")
    print(
        "  error vs correct:           "
        f"{results['revenue_latest_price_shortcut'] - results['revenue_correct']:+.2f}"
    )
    return results


if __name__ == "__main__":
    main()
