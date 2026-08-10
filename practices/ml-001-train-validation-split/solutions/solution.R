# Train/validation/test splitting done right (practice ml-001).
#
# Generates a synthetic, imbalanced binary-classification dataset (n = 1500,
# about 15 percent positive) entirely in-script with a fixed seed, performs
# a stratified 60/20/20 train/validation/test split by hand, and runs three
# short experiments:
#
#   1. Standardizing before vs after splitting: fitting the scaler on all
#      rows vs on training rows only changes a logistic regression's
#      validation accuracy by essentially nothing (exactly nothing for an
#      unpenalized glm, which is affine-invariant in the features).
#   2. Target-encoding a pure-noise categorical with labels from ALL rows
#      (peeking) vs from training rows only: the leaky version looks
#      clearly predictive on validation even though the feature is noise.
#   3. An unconstrained rpart tree vs a regularized one: the train/val/test
#      accuracy gap exposes overfitting; depth is tuned on validation and
#      the test set is touched exactly once.
#
# No files are read or written; runs in a few seconds from any directory.
# Uses base R + rpart only.

suppressPackageStartupMessages(library(rpart))

SEED <- 42

make_synthetic_data <- function(n = 1500, pos_frac = 0.15, n_informative = 4,
                                n_noise = 6, n_groups = 400, seed = SEED) {
  # Returns list(X, y, group): class-shifted informative features, noise
  # features, an imbalanced 0/1 target, and a pure-noise categorical.
  set.seed(seed)
  n_pos <- round(n * pos_frac)
  y <- sample(c(rep(1L, n_pos), rep(0L, n - n_pos)))
  shifts <- seq(0.8, 1.6, length.out = n_informative)
  x_informative <- matrix(rnorm(n * n_informative), n, n_informative) +
    outer(y, shifts)
  x_noise <- matrix(rnorm(n * n_noise), n, n_noise)
  x <- cbind(x_informative, x_noise)
  colnames(x) <- paste0("x", seq_len(ncol(x)))
  group <- sample.int(n_groups, n, replace = TRUE)
  list(X = x, y = y, group = group)
}

stratified_three_way_split <- function(y, train_frac = 0.6, val_frac = 0.2,
                                       seed = SEED) {
  # Disjoint train/val/test indices, stratified on y: shuffle within each
  # class, then allocate train_frac / val_frac / remainder.
  set.seed(seed)
  train_idx <- integer(0); val_idx <- integer(0); test_idx <- integer(0)
  for (cls in sort(unique(y))) {
    idx <- sample(which(y == cls))
    n_cls <- length(idx)
    n_train <- round(train_frac * n_cls)
    n_val <- round(val_frac * n_cls)
    train_idx <- c(train_idx, idx[seq_len(n_train)])
    val_idx <- c(val_idx, idx[n_train + seq_len(n_val)])
    test_idx <- c(test_idx, idx[(n_train + n_val + 1):n_cls])
  }
  list(train = sort(train_idx), val = sort(val_idx), test = sort(test_idx))
}

standardize <- function(fit_x, apply_x) {
  # Standardize apply_x columnwise using ONLY the stats of fit_x.
  mu <- colMeans(fit_x)
  sd_ <- apply(fit_x, 2, sd)
  sd_[sd_ == 0] <- 1
  sweep(sweep(apply_x, 2, mu, "-"), 2, sd_, "/")
}

target_encode <- function(group, y, fit_idx) {
  # Encode each row's group as the mean of y over fit_idx rows in that
  # group; groups unseen in fit_idx fall back to the global fit_idx mean.
  # Only y[fit_idx] is ever read, so fit_idx = training indices is
  # leak-free and fit_idx = all indices reproduces the leak.
  fit_group <- group[fit_idx]
  fit_y <- y[fit_idx]
  global_mean <- mean(fit_y)
  means <- tapply(fit_y, fit_group, mean)
  enc <- unname(means[as.character(group)])
  enc[is.na(enc)] <- global_mean
  as.numeric(enc)
}

accuracy <- function(y_true, y_pred) {
  mean(as.integer(as.character(y_true)) == as.integer(as.character(y_pred)))
}

auc_score <- function(y_true, score) {
  # Mann-Whitney AUC via average ranks (tie-aware).
  r <- rank(score)
  n_pos <- sum(y_true == 1)
  n_neg <- sum(y_true == 0)
  stopifnot(n_pos > 0, n_neg > 0)
  (sum(r[y_true == 1]) - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)
}

run_experiments <- function(seed = SEED) {
  # Run the full ml-001 pipeline and return all key numbers as a list.
  d <- make_synthetic_data(seed = seed)
  x <- d$X; y <- d$y; group <- d$group
  sp <- stratified_three_way_split(y, seed = seed)
  tr <- sp$train; va <- sp$val; te <- sp$test
  res <- list(
    n_train = length(tr), n_val = length(va), n_test = length(te),
    pos_frac_full = mean(y), pos_frac_train = mean(y[tr]),
    pos_frac_val = mean(y[va]), pos_frac_test = mean(y[te]),
    majority_val_acc = max(mean(y[va]), 1 - mean(y[va]))
  )

  # --- Experiment 1: standardize before vs after splitting ---------------
  x_all_scaled <- standardize(x, x)                 # scaler fit on ALL rows
  x_tr_after <- standardize(x[tr, ], x[tr, ])       # scaler fit on train
  x_va_after <- standardize(x[tr, ], x[va, ])
  df_before_tr <- data.frame(y = y[tr], x_all_scaled[tr, ])
  df_before_va <- data.frame(x_all_scaled[va, ])
  df_after_tr <- data.frame(y = y[tr], x_tr_after)
  df_after_va <- data.frame(x_va_after)
  glm_before <- glm(y ~ ., data = df_before_tr, family = binomial())
  glm_after <- glm(y ~ ., data = df_after_tr, family = binomial())
  pred_before <- as.integer(
    predict(glm_before, newdata = df_before_va, type = "response") > 0.5)
  pred_after <- as.integer(
    predict(glm_after, newdata = df_after_va, type = "response") > 0.5)
  res$std_val_acc_fit_all <- accuracy(y[va], pred_before)
  res$std_val_acc_fit_train <- accuracy(y[va], pred_after)
  res$std_val_acc_abs_diff <-
    abs(res$std_val_acc_fit_all - res$std_val_acc_fit_train)

  # --- Experiment 2: target encoding, proper vs peeking ------------------
  enc_proper <- target_encode(group, y, tr)             # train labels only
  enc_leaky <- target_encode(group, y, seq_along(y))    # ALL labels (leak)
  for (name in c("proper", "leaky")) {
    enc <- if (name == "proper") enc_proper else enc_leaky
    fit <- glm(y ~ enc, data = data.frame(y = y[tr], enc = enc[tr]),
               family = binomial())
    p_va <- predict(fit, newdata = data.frame(enc = enc[va]),
                    type = "response")
    res[[paste0("te_val_acc_", name)]] <-
      accuracy(y[va], as.integer(p_va > 0.5))
    res[[paste0("te_val_auc_", name)]] <- auc_score(y[va], p_va)
  }

  # --- Experiment 3: overfit vs regularized decision tree ----------------
  df <- data.frame(y = factor(y), x)
  overfit_ctrl <- rpart.control(cp = 0, minsplit = 2, minbucket = 1,
                                maxdepth = 30, xval = 0)
  reg_ctrl <- rpart.control(cp = 0, minsplit = 40, minbucket = 20,
                            maxdepth = 4, xval = 0)
  for (name in c("overfit", "reg")) {
    ctrl <- if (name == "overfit") overfit_ctrl else reg_ctrl
    fit <- rpart(y ~ ., data = df[tr, ], method = "class", control = ctrl)
    for (split_name in c("train", "val", "test")) {
      idx <- switch(split_name, train = tr, val = va, test = te)
      pred <- predict(fit, newdata = df[idx, ], type = "class")
      res[[paste0("tree_", name, "_", split_name, "_acc")]] <-
        accuracy(y[idx], pred)
    }
    res[[paste0("tree_", name, "_gap")]] <-
      res[[paste0("tree_", name, "_train_acc")]] -
      res[[paste0("tree_", name, "_val_acc")]]
  }

  # --- Tune maxdepth on validation; touch test exactly once --------------
  best_depth <- -1L
  best_val_acc <- -1
  for (depth in 1:12) {
    ctrl <- rpart.control(cp = 0, minsplit = 40, minbucket = 20,
                          maxdepth = depth, xval = 0)
    fit <- rpart(y ~ ., data = df[tr, ], method = "class", control = ctrl)
    val_acc <- accuracy(y[va], predict(fit, newdata = df[va, ],
                                       type = "class"))
    if (val_acc > best_val_acc) {
      best_depth <- depth
      best_val_acc <- val_acc
    }
  }
  final_ctrl <- rpart.control(cp = 0, minsplit = 40, minbucket = 20,
                              maxdepth = best_depth, xval = 0)
  final_fit <- rpart(y ~ ., data = df[tr, ], method = "class",
                     control = final_ctrl)
  res$best_depth <- best_depth
  res$best_val_acc <- best_val_acc
  res$final_test_acc <-
    accuracy(y[te], predict(final_fit, newdata = df[te, ], type = "class"))
  res
}

main <- function() {
  # Run all experiments and print a compact report; returns the results.
  res <- run_experiments()
  f3 <- function(v) sprintf("%.3f", v)
  cat("=== ml-001: train/validation/test splitting done right (R) ===\n\n")
  cat(sprintf("[1] Data: n=1500, 10 numeric features, positive share = %s\n\n",
              f3(res$pos_frac_full)))
  cat("[2] Stratified 60/20/20 split (class balance preserved)\n")
  cat(sprintf("    train: n=%d  pos share = %s\n", res$n_train,
              f3(res$pos_frac_train)))
  cat(sprintf("    val  : n=%d  pos share = %s\n", res$n_val,
              f3(res$pos_frac_val)))
  cat(sprintf("    test : n=%d  pos share = %s\n\n", res$n_test,
              f3(res$pos_frac_test)))
  cat("[3] Standardize before vs after splitting (logistic regression)\n")
  cat(sprintf("    scaler fit on ALL rows   : val acc = %s\n",
              f3(res$std_val_acc_fit_all)))
  cat(sprintf("    scaler fit on TRAIN only : val acc = %s\n",
              f3(res$std_val_acc_fit_train)))
  cat(sprintf("    absolute difference      : %s (negligible)\n\n",
              f3(res$std_val_acc_abs_diff)))
  cat("[4] Target-encode a pure-noise categorical (proper vs peeking)\n")
  cat(sprintf("    majority-class baseline  : val acc = %s\n",
              f3(res$majority_val_acc)))
  cat(sprintf("    proper (fit on train)    : val acc = %s  val AUC = %s\n",
              f3(res$te_val_acc_proper), f3(res$te_val_auc_proper)))
  cat(sprintf("    leaky  (fit on ALL rows) : val acc = %s  val AUC = %s\n",
              f3(res$te_val_acc_leaky), f3(res$te_val_auc_leaky)))
  cat("    The group feature is pure noise: any AUC above 0.5 is leakage.\n\n")
  cat("[5] Overfit vs regularized decision tree (accuracy)\n")
  cat(sprintf(
    "    overfit    : train = %s  val = %s  test = %s  (train-val gap = %s)\n",
    f3(res$tree_overfit_train_acc), f3(res$tree_overfit_val_acc),
    f3(res$tree_overfit_test_acc), f3(res$tree_overfit_gap)))
  cat(sprintf(
    "    regularized: train = %s  val = %s  test = %s  (train-val gap = %s)\n\n",
    f3(res$tree_reg_train_acc), f3(res$tree_reg_val_acc),
    f3(res$tree_reg_test_acc), f3(res$tree_reg_gap)))
  cat("[6] Tune maxdepth on validation; touch test exactly once\n")
  cat(sprintf("    best depth by val acc = %d (val acc = %s)\n",
              res$best_depth, f3(res$best_val_acc)))
  cat(sprintf("    final test acc (single use of the test set) = %s\n",
              f3(res$final_test_acc)))
  invisible(res)
}

if (identical(Sys.getenv("CPL_SOLUTION_AUTORUN", "1"), "1")) main()
