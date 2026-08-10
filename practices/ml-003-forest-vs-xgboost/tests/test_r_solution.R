# Tests for practice ml-003 (R solution).
#
# Run from the repo root with:
#   Rscript tools/run_r_tests.R
# or directly:
#   Rscript practices/ml-003-forest-vs-xgboost/tests/test_r_solution.R
#
# The autorun guard below stops solution.R from executing main() at source
# time; the end-to-end test calls main() explicitly.

library(testthat)

Sys.setenv(CPL_SOLUTION_AUTORUN = "0")

# Locate solutions/solution.R regardless of the current working directory.
.candidates <- c(
  "practices/ml-003-forest-vs-xgboost/solutions/solution.R",  # repo root
  file.path("..", "solutions", "solution.R"),                 # tests/ dir
  file.path("solutions", "solution.R")                        # practice dir
)
.solution_path <- NULL
for (.p in .candidates) {
  if (file.exists(.p)) {
    .solution_path <- .p
    break
  }
}
if (is.null(.solution_path)) {
  # Fall back to the location of this script when run via Rscript --file=...
  .args <- commandArgs(trailingOnly = FALSE)
  .this_file <- sub("^--file=", "", grep("^--file=", .args, value = TRUE))
  if (length(.this_file) == 1) {
    .solution_path <- file.path(dirname(.this_file), "..", "solutions", "solution.R")
  }
}
stopifnot(!is.null(.solution_path), file.exists(.solution_path))
source(.solution_path)

test_that("make_data is reproducible and has the documented shape", {
  df <- make_data(n_rows = 200L, seed = 123L)
  expect_equal(dim(df), c(200L, 9L))
  expect_equal(names(df), c(paste0("f", 1:8), "y"))
  df2 <- make_data(n_rows = 200L, seed = 123L)
  expect_identical(df, df2)
  df3 <- make_data(n_rows = 200L, seed = 124L)
  expect_false(isTRUE(all.equal(df$y, df3$y)))
})

test_that("split_data partitions the rows without overlap", {
  df <- make_data(n_rows = 200L, seed = 5L)
  parts <- split_data(df, valid_frac = 0.2, seed = 5L)
  expect_equal(nrow(parts$train) + nrow(parts$valid), nrow(df))
  expect_equal(nrow(parts$valid), 40L)
  expect_length(intersect(rownames(parts$train), rownames(parts$valid)), 0)
})

test_that("rmse matches a hand-computed value", {
  # errors 3 and 4 -> RMSE = sqrt((9 + 16) / 2) = sqrt(12.5)
  expect_equal(rmse(c(0, 0), c(3, 4)), sqrt(12.5))
  expect_equal(rmse(c(1, 2), c(1, 2)), 0)
})

test_that("random forest beats the mean-only baseline", {
  df <- make_data(n_rows = 600L, seed = 7L)
  parts <- split_data(df, valid_frac = 0.25, seed = 7L)
  baseline <- rmse(parts$valid$y, rep(mean(parts$train$y), nrow(parts$valid)))
  rf_rmse <- rf_validation_rmse(parts$train, parts$valid, num_trees = 50L)
  expect_lt(rf_rmse, baseline)
})

test_that("xgboost early stopping stays within budget and beats baseline", {
  df <- make_data(n_rows = 600L, seed = 7L)
  parts <- split_data(df, valid_frac = 0.25, seed = 7L)
  baseline <- rmse(parts$valid$y, rep(mean(parts$train$y), nrow(parts$valid)))
  es <- fit_xgb_early_stopping(parts$train, parts$valid, eta = 0.30,
                               max_rounds = 300L, patience = 20L)
  expect_true(es$best_iteration >= 0L && es$best_iteration < 300L)
  expect_lt(es$valid_rmse, baseline)
})

test_that("importance helpers behave at the boundaries", {
  a <- c(a = 0.5, b = 0.3, c = 0.1, d = 0.05, e = 0.05)
  b <- rev(a)
  names(b) <- names(a)  # reversed values, same names -> reversed ranking
  expect_equal(importance_overlap(a, a, k = 3L), 3L)
  expect_equal(top_features(a, k = 2L), c("a", "b"))
  expect_equal(importance_overlap(a, b, k = 2L), 0L)
})

test_that("end-to-end main() runs and prints key results", {
  out <- capture.output(main())
  expect_true(any(grepl("Validation RMSE vs ensemble size", out)))
  expect_true(any(grepl("Best iteration:", out)))
  expect_true(any(grepl("Top-3 overlap:", out)))
  expect_true(any(grepl("Baseline RMSE", out)))
})
