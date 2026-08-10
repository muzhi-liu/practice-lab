# testthat suite for practice ml-001 (train/validation/test splitting).
#
# Sources solutions/solution.R with autorun disabled so only the function
# definitions load. Run via:  Rscript tools/run_r_tests.R  (repo root).

library(testthat)

Sys.setenv(CPL_SOLUTION_AUTORUN = "0")

# Locate solution.R regardless of the working directory testthat leaves us in.
candidates <- c(
  file.path("..", "solutions", "solution.R"),          # wd = tests/
  file.path("solutions", "solution.R"),                # wd = practice folder
  file.path("practices", "ml-001-train-validation-split",
            "solutions", "solution.R")                  # wd = repo root
)
sol_path <- candidates[file.exists(candidates)]
if (length(sol_path) == 0) {
  stop("Cannot locate solution.R from working directory: ", getwd())
}
source(sol_path[[1]])

test_that("split sizes are 900/300/300 and form a partition", {
  d <- make_synthetic_data()
  sp <- stratified_three_way_split(d$y)
  expect_equal(length(sp$train), 900)
  expect_equal(length(sp$val), 300)
  expect_equal(length(sp$test), 300)
  combined <- sort(c(sp$train, sp$val, sp$test))
  expect_equal(combined, seq_along(d$y))  # disjoint and covering
})

test_that("split is stratified on the imbalanced target", {
  d <- make_synthetic_data()
  sp <- stratified_three_way_split(d$y)
  overall <- mean(d$y)
  for (idx in sp) {
    expect_lt(abs(mean(d$y[idx]) - overall), 0.02)
  }
})

test_that("train-only target encoding ignores held-out labels", {
  d <- make_synthetic_data()
  sp <- stratified_three_way_split(d$y)
  enc_before <- target_encode(d$group, d$y, sp$train)
  y_flipped <- d$y
  y_flipped[sp$val] <- 1L - y_flipped[sp$val]
  enc_after <- target_encode(d$group, y_flipped, sp$train)
  expect_equal(enc_before, enc_after)
  # ...whereas an all-rows encoding reacts to held-out labels (the leak)
  leaky_before <- target_encode(d$group, d$y, seq_along(d$y))
  leaky_after <- target_encode(d$group, y_flipped, seq_along(d$y))
  expect_false(isTRUE(all.equal(leaky_before, leaky_after)))
})

test_that("auc_score matches known values", {
  y <- c(0, 0, 1, 1)
  expect_equal(auc_score(y, c(0.1, 0.2, 0.8, 0.9)), 1.0)
  expect_equal(auc_score(y, c(0.5, 0.5, 0.5, 0.5)), 0.5)
})

test_that("end-to-end pipeline reproduces the documented findings", {
  res <- run_experiments()
  # 1. standardizing before vs after splitting is negligible here
  expect_lt(res$std_val_acc_abs_diff, 0.02)
  # 2. leaky target encoding fabricates signal on a pure-noise feature
  expect_gt(res$te_val_auc_leaky, 0.75)
  expect_lt(abs(res$te_val_auc_proper - 0.5), 0.10)
  expect_gt(res$te_val_auc_leaky, res$te_val_auc_proper + 0.20)
  # 3. the unconstrained tree overfits; regularization shrinks the gap
  expect_gte(res$tree_overfit_train_acc, 0.99)
  expect_gt(res$tree_overfit_gap, res$tree_reg_gap + 0.05)
  # 4. tuning on validation picks a sane depth; test accuracy is honest
  expect_true(res$best_depth >= 1 && res$best_depth <= 12)
  expect_true(res$final_test_acc >= 0.80 && res$final_test_acc <= 1.0)
})
