"""Practice ml-004 - Quick tour: clean two columns and calculate F1.

Synthetic customer demo. A small table arrives with two messy columns:
is_returning holds inconsistent Boolean strings ("True", "true", "FALSE",
"False", plus a few stray "yes" entries that must become missing) and spend
holds numbers as text, including one "$"-prefixed value and one literal
"N/A". The script:

1. generates seeded synthetic messy data in memory (no files, no downloads),
2. cleans both columns and drops the rows left with missing values,
3. makes a seeded stratified 70/30 train/validation split on churned,
4. fits a logistic regression and predicts at the 0.5 threshold,
5. computes precision, recall, and F1 by hand from TP/FP/FN/TN.

Run from any working directory:
    python solution.py
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

SEED: int = 7
N_ROWS: int = 300
N_YES: int = 6  # stray "yes" entries in the Boolean column
TRAIN_FRAC: float = 0.7
THRESHOLD: float = 0.5


def make_messy_data(n: int = N_ROWS, seed: int = SEED) -> pd.DataFrame:
    """Generate the seeded messy customer table.

    Columns:
        customer_id  - "C001" ... (str)
        is_returning - "True"/"true"/"FALSE"/"False" plus N_YES "yes" (str)
        spend        - numbers as text; one "$"-prefixed, one "N/A" (str)
        churned      - binary label, depends on spend and is_returning (int)
    """
    rng = np.random.default_rng(seed)
    spend_num = np.round(rng.gamma(4.0, 25.0, size=n), 2)
    is_returning = rng.random(n) < 0.45
    logit = -2.8 + 0.018 * spend_num + 1.0 * is_returning
    churned = (rng.random(n) < 1.0 / (1.0 + np.exp(-logit))).astype(int)

    bool_str = np.where(
        is_returning,
        rng.choice(["True", "true"], size=n),
        rng.choice(["FALSE", "False"], size=n),
    )
    yes_idx = rng.choice(n, size=N_YES, replace=False)
    bool_str[yes_idx] = "yes"

    spend_str = np.array([f"{v:.2f}" for v in spend_num], dtype=object)
    dollar_idx, na_idx = rng.choice(n, size=2, replace=False)
    spend_str[dollar_idx] = "$" + spend_str[dollar_idx]
    spend_str[na_idx] = "N/A"

    return pd.DataFrame(
        {
            "customer_id": [f"C{i:03d}" for i in range(1, n + 1)],
            "is_returning": bool_str,
            "spend": spend_str,
            "churned": churned,
        }
    )


def clean_boolean(raw: pd.Series) -> pd.Series:
    """Map inconsistent Boolean strings to a nullable boolean Series.

    "True"/"true" (any case) -> True, "FALSE"/"False" (any case) -> False,
    anything else (e.g. "yes") -> missing. Ambiguous tokens must NOT be
    guessed into True.
    """
    mapping = {"true": True, "false": False}
    return raw.str.strip().str.lower().map(mapping).astype("boolean")


def clean_spend(raw: pd.Series) -> pd.Series:
    """Parse the text spend column to float.

    Strips a leading "$", turns the literal "N/A" into missing, and raises
    if any other unparseable token remains (better loud than silent).
    """
    s = raw.str.strip().str.lstrip("$")
    s = s.mask(s == "N/A")
    return pd.to_numeric(s, errors="raise")


def clean_table(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Clean both columns, drop rows with missing values.

    Returns (clean_df, n_dropped). is_returning becomes int 0/1 so it can
    feed the model directly.
    """
    out = df.copy()
    out["is_returning"] = clean_boolean(out["is_returning"])
    out["spend"] = clean_spend(out["spend"])
    kept = out.dropna(subset=["is_returning", "spend"]).copy()
    kept["is_returning"] = kept["is_returning"].astype(int)
    return kept.reset_index(drop=True), len(df) - len(kept)


def stratified_split(
    df: pd.DataFrame,
    label_col: str = "churned",
    train_frac: float = TRAIN_FRAC,
    seed: int = SEED,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Seeded stratified split: shuffle within each class, take 70% to train.

    Stratifying keeps the positive share (roughly) equal in both parts, so
    threshold-based metrics on the validation set are not distorted by an
    unlucky class imbalance draw.
    """
    rng = np.random.default_rng(seed)
    train_parts: list[pd.DataFrame] = []
    valid_parts: list[pd.DataFrame] = []
    for _, group in df.groupby(label_col):
        idx = rng.permutation(group.index.to_numpy())
        n_train = int(round(train_frac * len(idx)))
        train_parts.append(df.loc[idx[:n_train]])
        valid_parts.append(df.loc[idx[n_train:]])
    train = pd.concat(train_parts).sort_index()
    valid = pd.concat(valid_parts).sort_index()
    return train, valid


def fit_and_predict(
    train: pd.DataFrame, valid: pd.DataFrame, threshold: float = THRESHOLD
) -> np.ndarray:
    """Fit logistic regression on train, return 0/1 predictions for valid."""
    features = ["spend", "is_returning"]
    model = LogisticRegression(max_iter=1000)
    model.fit(train[features].to_numpy(dtype=float), train["churned"].to_numpy())
    proba = model.predict_proba(valid[features].to_numpy(dtype=float))[:, 1]
    return (proba >= threshold).astype(int)


def confusion_counts(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, int]:
    """The four cells of the 2x2 confusion table."""
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    return {
        "tp": int(((y_pred == 1) & (y_true == 1)).sum()),
        "fp": int(((y_pred == 1) & (y_true == 0)).sum()),
        "fn": int(((y_pred == 0) & (y_true == 1)).sum()),
        "tn": int(((y_pred == 0) & (y_true == 0)).sum()),
    }


def precision_recall_f1(tp: int, fp: int, fn: int) -> dict[str, float]:
    """Precision, recall, and F1 from the confusion counts, by hand.

    Zero denominators return 0.0 rather than raising - the convention used
    when a classifier predicts no positives at all.
    """
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (
        2.0 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    return {"precision": precision, "recall": recall, "f1": f1}


def main() -> dict[str, float]:
    """Run the full demo and return the key numbers (also printed)."""
    raw = make_messy_data()
    clean, n_dropped = clean_table(raw)

    train, valid = stratified_split(clean)
    train_pos = float(train["churned"].mean())
    valid_pos = float(valid["churned"].mean())

    y_pred = fit_and_predict(train, valid)
    counts = confusion_counts(valid["churned"].to_numpy(), y_pred)
    metrics = precision_recall_f1(counts["tp"], counts["fp"], counts["fn"])

    results: dict[str, float] = {
        "n_raw": float(len(raw)),
        "n_dropped": float(n_dropped),
        "n_clean": float(len(clean)),
        "n_train": float(len(train)),
        "n_valid": float(len(valid)),
        "train_pos_share": round(train_pos, 4),
        "valid_pos_share": round(valid_pos, 4),
        "tp": float(counts["tp"]),
        "fp": float(counts["fp"]),
        "fn": float(counts["fn"]),
        "tn": float(counts["tn"]),
        "precision": round(metrics["precision"], 4),
        "recall": round(metrics["recall"], 4),
        "f1": round(metrics["f1"], 4),
    }

    print("ml-004  Quick tour: clean two columns and calculate F1")
    print("-" * 55)
    print(f"raw rows:                 {int(results['n_raw'])}")
    print(f"rows dropped in cleaning: {int(results['n_dropped'])} "
          "(unmappable Boolean or missing spend)")
    print(f"clean rows:               {int(results['n_clean'])}")
    print()
    print("Stratified 70/30 split (seeded):")
    print(f"  train rows:             {int(results['n_train'])} "
          f"(positive share {results['train_pos_share']:.3f})")
    print(f"  valid rows:             {int(results['n_valid'])} "
          f"(positive share {results['valid_pos_share']:.3f})")
    print()
    print("Logistic regression, threshold 0.5, validation set:")
    print(f"  TP={int(results['tp'])}  FP={int(results['fp'])}  "
          f"FN={int(results['fn'])}  TN={int(results['tn'])}")
    print(f"  precision:              {results['precision']:.4f}")
    print(f"  recall:                 {results['recall']:.4f}")
    print(f"  F1:                     {results['f1']:.4f}")
    return results


if __name__ == "__main__":
    main()
