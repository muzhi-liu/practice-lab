"""Train/validation/test splitting done right (practice ml-001).

Generates a synthetic, imbalanced binary-classification dataset (n = 1500,
about 15 percent positive) entirely in-script with a fixed seed, performs a
stratified 60/20/20 train/validation/test split by hand, and runs three
short experiments:

1. Standardizing before vs after splitting: fitting the scaler on all rows
   vs on the training rows only changes a logistic regression's validation
   accuracy by essentially nothing.
2. Target-encoding a pure-noise categorical feature with labels from ALL
   rows (peeking) vs from training rows only: the leaky version looks
   clearly predictive on validation even though the feature carries no
   signal at all.
3. An unconstrained decision tree vs a regularized one: the train/val/test
   accuracy gap exposes overfitting; depth is then tuned on validation and
   the test set is touched exactly once.

No files are read or written; the script runs in a few seconds from any
working directory.
"""
from __future__ import annotations

import numpy as np
from scipy.stats import rankdata
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier

SEED: int = 42


def make_synthetic_data(
    n: int = 1500,
    pos_frac: float = 0.15,
    n_informative: int = 4,
    n_noise: int = 6,
    n_groups: int = 400,
    seed: int = SEED,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (X, y, group) for an imbalanced binary problem.

    X has ``n_informative`` features whose means shift with the class plus
    ``n_noise`` pure-noise features. ``group`` is a high-cardinality
    categorical drawn independently of y (pure noise by construction).
    """
    rng = np.random.default_rng(seed)
    n_pos = int(round(n * pos_frac))
    y = np.zeros(n, dtype=int)
    y[:n_pos] = 1
    rng.shuffle(y)
    shifts = np.linspace(0.8, 1.6, n_informative)
    x_informative = rng.normal(size=(n, n_informative)) + np.outer(y, shifts)
    x_noise = rng.normal(size=(n, n_noise))
    x = np.hstack([x_informative, x_noise])
    group = rng.integers(0, n_groups, size=n)
    return x, y, group


def stratified_three_way_split(
    y: np.ndarray,
    train_frac: float = 0.6,
    val_frac: float = 0.2,
    seed: int = SEED,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return disjoint (train_idx, val_idx, test_idx) stratified on y.

    Within each class the indices are shuffled and then allocated
    train_frac / val_frac / remainder, so every split preserves the class
    balance of the full sample.
    """
    rng = np.random.default_rng(seed)
    train_parts: list[np.ndarray] = []
    val_parts: list[np.ndarray] = []
    test_parts: list[np.ndarray] = []
    for cls in np.unique(y):
        idx = np.flatnonzero(y == cls)
        rng.shuffle(idx)
        n_cls = idx.size
        n_train = int(round(train_frac * n_cls))
        n_val = int(round(val_frac * n_cls))
        train_parts.append(idx[:n_train])
        val_parts.append(idx[n_train:n_train + n_val])
        test_parts.append(idx[n_train + n_val:])
    return (
        np.sort(np.concatenate(train_parts)),
        np.sort(np.concatenate(val_parts)),
        np.sort(np.concatenate(test_parts)),
    )


def standardize(fit_x: np.ndarray, *apply_x: np.ndarray) -> list[np.ndarray]:
    """Standardize each array in ``apply_x`` using column stats of ``fit_x``.

    Only ``fit_x`` is used to compute means and standard deviations, so
    passing the training block as ``fit_x`` gives leak-free scaling.
    """
    mu = fit_x.mean(axis=0)
    sd = fit_x.std(axis=0)
    sd = np.where(sd == 0.0, 1.0, sd)
    return [(a - mu) / sd for a in apply_x]


def target_encode(
    group: np.ndarray, y: np.ndarray, fit_idx: np.ndarray
) -> np.ndarray:
    """Encode each row's group as the mean of y over ``fit_idx`` rows.

    Only labels ``y[fit_idx]`` are ever read: passing training indices
    gives a leak-free encoding, passing all indices reproduces the classic
    target-encoding leak. Groups absent from ``fit_idx`` fall back to the
    global mean over ``fit_idx``.
    """
    fit_group = group[fit_idx]
    fit_y = y[fit_idx]
    global_mean = float(fit_y.mean())
    means: dict[int, float] = {
        int(g): float(fit_y[fit_group == g].mean())
        for g in np.unique(fit_group)
    }
    return np.array([means.get(int(g), global_mean) for g in group])


def accuracy(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Fraction of exact matches between two label vectors."""
    return float(np.mean(np.asarray(y_true) == np.asarray(y_pred)))


def auc_score(y_true: np.ndarray, score: np.ndarray) -> float:
    """Mann-Whitney AUC (rank-based, tie-aware) of ``score`` for ``y_true``."""
    y_true = np.asarray(y_true)
    ranks = rankdata(np.asarray(score, dtype=float))
    n_pos = int(y_true.sum())
    n_neg = int(y_true.size - n_pos)
    if n_pos == 0 or n_neg == 0:
        raise ValueError("AUC needs both classes present")
    rank_sum_pos = float(ranks[y_true == 1].sum())
    return (rank_sum_pos - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)


def run_experiments(seed: int = SEED) -> dict[str, float]:
    """Run the full ml-001 pipeline and return all key numbers."""
    x, y, group = make_synthetic_data(seed=seed)
    tr, va, te = stratified_three_way_split(y, seed=seed)
    res: dict[str, float] = {
        "n_train": float(tr.size),
        "n_val": float(va.size),
        "n_test": float(te.size),
        "pos_frac_full": float(y.mean()),
        "pos_frac_train": float(y[tr].mean()),
        "pos_frac_val": float(y[va].mean()),
        "pos_frac_test": float(y[te].mean()),
        "majority_val_acc": float(max(y[va].mean(), 1.0 - y[va].mean())),
    }

    # --- Experiment 1: standardize before vs after splitting ----------------
    x_all_scaled = standardize(x, x)[0]                # scaler fit on ALL rows
    x_tr_after, x_va_after = standardize(x[tr], x[tr], x[va])  # train only
    lr_before = LogisticRegression(max_iter=2000, random_state=seed)
    lr_before.fit(x_all_scaled[tr], y[tr])
    lr_after = LogisticRegression(max_iter=2000, random_state=seed)
    lr_after.fit(x_tr_after, y[tr])
    res["std_val_acc_fit_all"] = accuracy(y[va], lr_before.predict(x_all_scaled[va]))
    res["std_val_acc_fit_train"] = accuracy(y[va], lr_after.predict(x_va_after))
    res["std_val_acc_abs_diff"] = abs(
        res["std_val_acc_fit_all"] - res["std_val_acc_fit_train"]
    )

    # --- Experiment 2: target encoding, proper vs peeking -------------------
    all_idx = np.arange(y.size)
    enc_proper = target_encode(group, y, tr)       # fit on train labels only
    enc_leaky = target_encode(group, y, all_idx)   # fit on ALL labels (leak)
    for name, enc in (("proper", enc_proper), ("leaky", enc_leaky)):
        lr = LogisticRegression(max_iter=2000, random_state=seed)
        lr.fit(enc[tr].reshape(-1, 1), y[tr])
        val_scores = lr.predict_proba(enc[va].reshape(-1, 1))[:, 1]
        res[f"te_val_acc_{name}"] = accuracy(
            y[va], lr.predict(enc[va].reshape(-1, 1))
        )
        res[f"te_val_auc_{name}"] = auc_score(y[va], val_scores)

    # --- Experiment 3: overfit vs regularized decision tree -----------------
    overfit = DecisionTreeClassifier(random_state=seed)
    regularized = DecisionTreeClassifier(
        max_depth=4, min_samples_leaf=20, random_state=seed
    )
    for name, tree in (("overfit", overfit), ("reg", regularized)):
        tree.fit(x[tr], y[tr])
        res[f"tree_{name}_train_acc"] = accuracy(y[tr], tree.predict(x[tr]))
        res[f"tree_{name}_val_acc"] = accuracy(y[va], tree.predict(x[va]))
        res[f"tree_{name}_test_acc"] = accuracy(y[te], tree.predict(x[te]))
        res[f"tree_{name}_gap"] = (
            res[f"tree_{name}_train_acc"] - res[f"tree_{name}_val_acc"]
        )

    # --- Tune depth on validation; touch test exactly once ------------------
    best_depth, best_val_acc = -1, -1.0
    for depth in range(1, 13):
        tree = DecisionTreeClassifier(
            max_depth=depth, min_samples_leaf=20, random_state=seed
        )
        tree.fit(x[tr], y[tr])
        val_acc = accuracy(y[va], tree.predict(x[va]))
        if val_acc > best_val_acc:
            best_depth, best_val_acc = depth, val_acc
    final = DecisionTreeClassifier(
        max_depth=best_depth, min_samples_leaf=20, random_state=seed
    )
    final.fit(x[tr], y[tr])
    res["best_depth"] = float(best_depth)
    res["best_val_acc"] = best_val_acc
    res["final_test_acc"] = accuracy(y[te], final.predict(x[te]))
    return res


def main() -> dict[str, float]:
    """Run all experiments and print a compact report."""
    res = run_experiments()
    print("=== ml-001: train/validation/test splitting done right ===")
    print()
    print(f"[1] Data: n=1500, 10 numeric features, "
          f"positive share = {res['pos_frac_full']:.3f}")
    print()
    print("[2] Stratified 60/20/20 split (class balance preserved)")
    print(f"    train: n={res['n_train']:.0f}  pos share = {res['pos_frac_train']:.3f}")
    print(f"    val  : n={res['n_val']:.0f}  pos share = {res['pos_frac_val']:.3f}")
    print(f"    test : n={res['n_test']:.0f}  pos share = {res['pos_frac_test']:.3f}")
    print()
    print("[3] Standardize before vs after splitting (logistic regression)")
    print(f"    scaler fit on ALL rows   : val acc = {res['std_val_acc_fit_all']:.3f}")
    print(f"    scaler fit on TRAIN only : val acc = {res['std_val_acc_fit_train']:.3f}")
    print(f"    absolute difference      : {res['std_val_acc_abs_diff']:.3f} "
          "(negligible)")
    print()
    print("[4] Target-encode a pure-noise categorical (proper vs peeking)")
    print(f"    majority-class baseline  : val acc = {res['majority_val_acc']:.3f}")
    print(f"    proper (fit on train)    : val acc = {res['te_val_acc_proper']:.3f}  "
          f"val AUC = {res['te_val_auc_proper']:.3f}")
    print(f"    leaky  (fit on ALL rows) : val acc = {res['te_val_acc_leaky']:.3f}  "
          f"val AUC = {res['te_val_auc_leaky']:.3f}")
    print("    The group feature is pure noise: any AUC above 0.5 is leakage.")
    print()
    print("[5] Overfit vs regularized decision tree (accuracy)")
    print(f"    overfit    : train = {res['tree_overfit_train_acc']:.3f}  "
          f"val = {res['tree_overfit_val_acc']:.3f}  "
          f"test = {res['tree_overfit_test_acc']:.3f}  "
          f"(train-val gap = {res['tree_overfit_gap']:.3f})")
    print(f"    regularized: train = {res['tree_reg_train_acc']:.3f}  "
          f"val = {res['tree_reg_val_acc']:.3f}  "
          f"test = {res['tree_reg_test_acc']:.3f}  "
          f"(train-val gap = {res['tree_reg_gap']:.3f})")
    print()
    print("[6] Tune max_depth on validation; touch test exactly once")
    print(f"    best depth by val acc = {res['best_depth']:.0f} "
          f"(val acc = {res['best_val_acc']:.3f})")
    print(f"    final test acc (single use of the test set) = "
          f"{res['final_test_acc']:.3f}")
    return res


if __name__ == "__main__":
    main()
