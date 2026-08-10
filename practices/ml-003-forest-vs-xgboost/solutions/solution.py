"""Compare random forest and gradient boosting on a synthetic regression task.

Practice ml-003. Generates a nonlinear regression data set entirely in-script
(n = 2000, 8 features, fixed seed), fits sklearn's RandomForestRegressor and
XGBoost's XGBRegressor on the same train/validation split, and prints:

1. Validation RMSE across ensemble sizes for RF (all defaults) and XGBoost at
   two learning rates -- showing that RF is robust to its defaults while
   boosting trades the learning rate off against the number of rounds.
2. XGBoost early stopping: the best iteration found on the validation set.
3. Top-3 feature importances from both models and how much they agree.

Only features f1-f5 carry signal; f6-f8 are pure noise, so the importance
rankings can be checked against a known ground truth. Everything runs in a
few seconds on a laptop; no files are read or written.

Run from any working directory:
    python practices/ml-003-forest-vs-xgboost/solutions/solution.py
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from xgboost import XGBRegressor

SEED: int = 42
N_ROWS: int = 2000
FEATURE_NAMES: list[str] = [f"f{i}" for i in range(1, 9)]
ENSEMBLE_SIZES: list[int] = [25, 50, 100, 200, 400]


def make_data(n_rows: int = N_ROWS, seed: int = SEED) -> tuple[pd.DataFrame, pd.Series]:
    """Simulate a nonlinear regression task with 8 features.

    Only f1-f5 matter:
        y = 4*sin(1.5*f1) + 3*f2*f3 + 2*f4^2 - 1.5*f5 + eps,  eps ~ N(0, 1.5)
    f6-f8 are irrelevant noise features. Features are Uniform(-2, 2).
    """
    rng = np.random.default_rng(seed)
    X = pd.DataFrame(
        rng.uniform(-2.0, 2.0, size=(n_rows, len(FEATURE_NAMES))),
        columns=FEATURE_NAMES,
    )
    signal = (
        4.0 * np.sin(1.5 * X["f1"])
        + 3.0 * X["f2"] * X["f3"]
        + 2.0 * X["f4"] ** 2
        - 1.5 * X["f5"]
    )
    y = signal + rng.normal(0.0, 1.5, size=n_rows)
    return X, pd.Series(np.asarray(y), name="y")


def split_data(
    X: pd.DataFrame,
    y: pd.Series,
    valid_frac: float = 0.2,
    seed: int = SEED,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """Random train/validation split. Returns (X_tr, X_va, y_tr, y_va)."""
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(X))
    n_valid = int(len(X) * valid_frac)
    va, tr = idx[:n_valid], idx[n_valid:]
    return X.iloc[tr], X.iloc[va], y.iloc[tr], y.iloc[va]


def rmse(y_true: np.ndarray | pd.Series, y_pred: np.ndarray | pd.Series) -> float:
    """Root mean squared error."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def rf_validation_rmse(
    X_tr: pd.DataFrame,
    y_tr: pd.Series,
    X_va: pd.DataFrame,
    y_va: pd.Series,
    n_estimators: int,
) -> float:
    """Fit a default RandomForestRegressor with `n_estimators` trees."""
    model = RandomForestRegressor(
        n_estimators=n_estimators, random_state=SEED, n_jobs=-1
    )
    model.fit(X_tr, y_tr)
    return rmse(y_va, model.predict(X_va))


def xgb_validation_rmse(
    X_tr: pd.DataFrame,
    y_tr: pd.Series,
    X_va: pd.DataFrame,
    y_va: pd.Series,
    n_estimators: int,
    learning_rate: float,
) -> float:
    """Fit XGBoost with a fixed number of rounds and learning rate."""
    model = XGBRegressor(
        n_estimators=n_estimators,
        learning_rate=learning_rate,
        max_depth=3,
        random_state=SEED,
        n_jobs=-1,
        verbosity=0,
    )
    model.fit(X_tr, y_tr)
    return rmse(y_va, model.predict(X_va))


def validation_curve_table(
    X_tr: pd.DataFrame,
    y_tr: pd.Series,
    X_va: pd.DataFrame,
    y_va: pd.Series,
    sizes: list[int] = ENSEMBLE_SIZES,
) -> pd.DataFrame:
    """Validation RMSE for RF and XGBoost (two learning rates) per size."""
    rows: list[dict[str, float | int]] = []
    for s in sizes:
        rows.append(
            {
                "n_estimators": s,
                "rf_default": rf_validation_rmse(X_tr, y_tr, X_va, y_va, s),
                "xgb_lr_030": xgb_validation_rmse(X_tr, y_tr, X_va, y_va, s, 0.30),
                "xgb_lr_005": xgb_validation_rmse(X_tr, y_tr, X_va, y_va, s, 0.05),
            }
        )
    return pd.DataFrame(rows)


def fit_xgb_early_stopping(
    X_tr: pd.DataFrame,
    y_tr: pd.Series,
    X_va: pd.DataFrame,
    y_va: pd.Series,
    learning_rate: float = 0.15,
    max_rounds: int = 500,
    patience: int = 30,
) -> tuple[XGBRegressor, int, float]:
    """Fit XGBoost with early stopping monitored on the validation set.

    Returns (fitted model, best iteration index, validation RMSE). After early
    stopping, `predict` automatically uses the best iteration.
    """
    model = XGBRegressor(
        n_estimators=max_rounds,
        learning_rate=learning_rate,
        max_depth=3,
        random_state=SEED,
        n_jobs=-1,
        verbosity=0,
        early_stopping_rounds=patience,
        eval_metric="rmse",
    )
    model.fit(X_tr, y_tr, eval_set=[(X_va, y_va)], verbose=False)
    best_iter = int(model.best_iteration)
    return model, best_iter, rmse(y_va, model.predict(X_va))


def top_features(importances: pd.Series, k: int = 3) -> list[str]:
    """Names of the k largest importances, in descending order."""
    return list(importances.sort_values(ascending=False).index[:k])


def importance_overlap(imp_a: pd.Series, imp_b: pd.Series, k: int = 3) -> int:
    """How many features the two top-k importance lists share (0..k)."""
    return len(set(top_features(imp_a, k)) & set(top_features(imp_b, k)))


def main() -> None:
    """Run the full comparison and print the results."""
    X, y = make_data()
    X_tr, X_va, y_tr, y_va = split_data(X, y)
    baseline = rmse(y_va, np.full(len(y_va), float(y_tr.mean())))

    print("=== ml-003: Random forest vs gradient boosting (synthetic regression) ===")
    print(f"Data: n={len(X)}, {X.shape[1]} features (f1-f5 informative, f6-f8 noise), seed={SEED}")
    print(f"Split: {len(X_tr)} train / {len(X_va)} validation")
    print(f"Baseline RMSE (predict the training mean): {baseline:.3f}")

    print("\n-- Validation RMSE vs ensemble size --")
    curve = validation_curve_table(X_tr, y_tr, X_va, y_va)
    print(curve.to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    rf_spread = curve["rf_default"].max() - curve["rf_default"].min()
    print(f"\nRF spread across sizes (max - min RMSE): {rf_spread:.3f}"
          "  -> defaults are already close to optimal")

    model_es, best_iter, es_rmse = fit_xgb_early_stopping(X_tr, y_tr, X_va, y_va)
    print("\n-- XGBoost early stopping (lr=0.15, max 500 rounds, patience 30) --")
    print(f"Best iteration: {best_iter}    Validation RMSE: {es_rmse:.3f}")

    rf_final = RandomForestRegressor(n_estimators=200, random_state=SEED, n_jobs=-1)
    rf_final.fit(X_tr, y_tr)
    rf_imp = pd.Series(rf_final.feature_importances_, index=FEATURE_NAMES)
    xgb_imp = pd.Series(model_es.feature_importances_, index=FEATURE_NAMES)
    overlap = importance_overlap(rf_imp, xgb_imp, k=3)

    print("\n-- Feature importances (top 3) --")
    print(f"RF  (impurity): {', '.join(top_features(rf_imp))}")
    print(f"XGB (gain):     {', '.join(top_features(xgb_imp))}")
    print(f"Top-3 overlap: {overlap} of 3")

    noise_share_rf = float(rf_imp[["f6", "f7", "f8"]].sum())
    noise_share_xgb = float(xgb_imp[["f6", "f7", "f8"]].sum())
    print(f"Importance mass on the pure-noise features f6-f8: "
          f"RF={noise_share_rf:.3f}, XGB={noise_share_xgb:.3f}")

    print("\n-- Takeaways --")
    print("RF: averaging deep, decorrelated trees; more trees never hurt accuracy,")
    print("    so the defaults are a strong baseline out of the box.")
    print("XGB: sequential residual fitting; learning rate and rounds interact,")
    print("    so tune them together or let early stopping pick the rounds.")


if __name__ == "__main__":
    main()
