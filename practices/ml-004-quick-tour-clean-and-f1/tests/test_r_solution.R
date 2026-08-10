# Tests for practice ml-004 (clean two columns and F1), sourcing solutions/solution.R.
#
# Run from the repository root:
#   Rscript tools/run_r_tests.R
# or directly:
#   Rscript -e "testthat::test_file('practices/ml-004-quick-tour-clean-and-f1/tests/test_r_solution.R')"

library(testthat)

# Prevent main() from firing when the solution is sourced for testing.
Sys.setenv(CPL_SOLUTION_AUTORUN = "0")

# Locate solution.R regardless of the working directory the runner uses.
.candidates <- c(
  file.path("..", "solutions", "solution.R"),                                          # wd = tests/
  file.path("solutions", "solution.R"),                                                # wd = practice dir
  file.path("practices", "ml-004-quick-tour-clean-and-f1", "solutions", "solution.R")  # wd = repo root
)
.solution_path <- .candidates[file.exists(.candidates)][1]
if (is.na(.solution_path)) stop("Cannot locate solutions/solution.R from ", getwd())
source(.solution_path)

test_that("messy data has the right shape, mess, and is reproducible", {
  raw <- make_messy_data()
  expect_identical(names(raw),
                   c("customer_id", "is_returning", "spend", "churned"))
  expect_equal(nrow(raw), 300L)
  expect_false(any(duplicated(raw$customer_id)))
  expect_true(all(raw$is_returning %in%
                    c("True", "true", "FALSE", "False", "yes")))
  expect_equal(sum(raw$is_returning == "yes"), 6L)
  expect_equal(sum(startsWith(raw$spend, "$")), 1L)
  expect_equal(sum(raw$spend == "N/A"), 1L)
  expect_setequal(unique(raw$churned), c(0L, 1L))
  expect_equal(raw, make_messy_data())
})

test_that("cleaners work on tiny hand-built examples", {
  booleans <- clean_boolean(c("True", "FALSE", "true", "yes", " False "))
  expect_identical(booleans[1:3], c(TRUE, FALSE, TRUE))
  expect_true(is.na(booleans[4]))    # "yes" must never be guessed into TRUE
  expect_identical(booleans[5], FALSE)  # whitespace+case normalized

  spend <- clean_spend(c("$12.50", "3.00", "N/A"))
  expect_equal(spend[1], 12.50)  # "$" stripped, value repaired not dropped
  expect_equal(spend[2], 3.00)
  expect_true(is.na(spend[3]))
})

test_that("clean_table drops the messy rows and reports the count", {
  raw <- make_messy_data()
  cleaned <- clean_table(raw)
  # six "yes" + one "N/A" (seeded rows do not overlap for seed 7)
  expect_equal(cleaned$n_dropped, 7L)
  expect_equal(nrow(cleaned$clean), 293L)
  expect_true(all(cleaned$clean$is_returning %in% c(0L, 1L)))
  expect_true(is.numeric(cleaned$clean$spend))
  expect_false(anyNA(cleaned$clean$spend))
})

test_that("stratified split partitions the rows and preserves the class share", {
  raw <- make_messy_data()
  clean <- clean_table(raw)$clean
  split <- stratified_split(clean)
  expect_equal(nrow(split$train) + nrow(split$valid), nrow(clean))
  expect_length(intersect(rownames(split$train), rownames(split$valid)), 0)
  expect_lt(abs(nrow(split$train) / nrow(clean) - 0.7), 0.02)
  overall <- mean(clean$churned)
  expect_lt(abs(mean(split$train$churned) - overall), 0.03)
  expect_lt(abs(mean(split$valid$churned) - overall), 0.03)
  # same seed -> same split
  split2 <- stratified_split(clean)
  expect_equal(split$train, split2$train)
  expect_equal(split$valid, split2$valid)
})

test_that("precision/recall/F1 match known values and guard zero denominators", {
  m <- precision_recall_f1(tp = 6, fp = 2, fn = 2)
  expect_equal(m$precision, 0.75)
  expect_equal(m$recall, 0.75)
  expect_equal(m$f1, 0.75)
  m <- precision_recall_f1(tp = 14, fp = 11, fn = 23)
  expect_equal(m$precision, 14 / 25)
  expect_equal(m$recall, 14 / 37)
  expect_equal(m$f1, 2 * 14 / (2 * 14 + 11 + 23))
  expect_lt(m$f1, (m$precision + m$recall) / 2)  # harmonic below arithmetic
  # no predicted positives -> all zeros, no NaN
  m <- precision_recall_f1(tp = 0, fp = 0, fn = 10)
  expect_identical(c(m$precision, m$recall, m$f1), c(0, 0, 0))
})

test_that("end-to-end: main() runs and its numbers are internally consistent", {
  out <- capture.output(res <- main())
  expect_true(any(grepl("F1", out)))
  expect_equal(res$n_raw, 300L)
  expect_equal(res$n_dropped, 7L)
  expect_equal(res$n_clean, res$n_train + res$n_valid)
  expect_lt(abs(res$train_pos_share - res$valid_pos_share), 0.03)
  # the four cells tile the validation set
  expect_equal(res$tp + res$fp + res$fn + res$tn, res$n_valid)
  expect_gt(res$tp, 0)  # the model does find some positives
  expect_gt(res$f1, 0)
  expect_lt(res$f1, 1)
  # F1 recomputed from the reported counts matches the reported F1
  again <- precision_recall_f1(res$tp, res$fp, res$fn)
  expect_equal(res$f1, again$f1)
})
