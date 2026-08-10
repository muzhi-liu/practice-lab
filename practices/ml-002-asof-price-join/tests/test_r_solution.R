# Tests for practice ml-002 (as-of price join), sourcing solutions/solution.R.
#
# Run from the repository root:
#   Rscript tools/run_r_tests.R
# or directly:
#   Rscript -e "testthat::test_file('practices/ml-002-asof-price-join/tests/test_r_solution.R')"

library(testthat)

# Prevent main() from firing when the solution is sourced for testing.
Sys.setenv(CPL_SOLUTION_AUTORUN = "0")

# Locate solution.R regardless of the working directory the runner uses.
.candidates <- c(
  file.path("..", "solutions", "solution.R"),                                  # wd = tests/
  file.path("solutions", "solution.R"),                                        # wd = practice dir
  file.path("practices", "ml-002-asof-price-join", "solutions", "solution.R")  # wd = repo root
)
.solution_path <- .candidates[file.exists(.candidates)][1]
if (is.na(.solution_path)) stop("Cannot locate solutions/solution.R from ", getwd())
source(.solution_path)

test_that("synthetic data has the right shape and is reproducible", {
  dat <- make_synthetic_data()
  expect_identical(names(dat$orders), c("order_id", "product_id", "order_datetime"))
  expect_identical(names(dat$price_history), c("product_id", "price", "effective_from"))
  expect_equal(nrow(dat$orders), 400L)
  expect_false(any(duplicated(dat$orders$order_id)))
  expect_equal(length(unique(dat$price_history$product_id)), 60L)
  per_product <- table(dat$price_history$product_id)
  expect_true(all(per_product >= 1 & per_product <= 5))
  dat2 <- make_synthetic_data()
  expect_equal(dat, dat2)
})

test_that("tiny hand-built example: boundary uses <= and no-price-yet gives NA", {
  price_history <- data.frame(
    product_id = c("A", "A", "A", "B"),
    price = c(10, 12, 9, 50),
    effective_from = as.POSIXct(
      c("2025-01-01", "2025-03-01", "2025-09-01", "2025-06-15"), tz = "UTC"
    )
  )
  orders <- data.frame(
    order_id = c("O1", "O2", "O3", "O4"),
    product_id = c("A", "A", "A", "B"),
    order_datetime = as.POSIXct(
      c("2025-02-15", "2025-03-01", "2025-12-31", "2025-06-01"), tz = "UTC"
    )
  )
  result <- asof_price_join(orders, price_history)
  got <- setNames(result$price, result$order_id)
  expect_equal(unname(got["O1"]), 10)   # Mar 1 change not yet in effect
  expect_equal(unname(got["O2"]), 12)   # boundary: effective exactly at order time
  expect_equal(unname(got["O3"]), 9)    # latest version by year end
  expect_true(is.na(got["O4"]))         # B not priced until Jun 15
})

test_that("as-of join keeps one row per order and never attaches a future price", {
  dat <- make_synthetic_data()
  result <- asof_price_join(dat$orders, dat$price_history)
  expect_equal(nrow(result), nrow(dat$orders))
  expect_false(any(duplicated(result$order_id)))
  matched <- result[!is.na(result$price), ]
  expect_true(all(matched$effective_from <= matched$order_datetime))
  expect_gt(sum(is.na(result$price)), 0)  # seeded data includes no-price-yet orders
})

test_that("naive equality join duplicates orders and carries future prices", {
  dat <- make_synthetic_data()
  naive <- naive_price_join(dat$orders, dat$price_history)
  expect_gt(nrow(naive), nrow(dat$orders))
  expect_gt(sum(naive$effective_from > naive$order_datetime, na.rm = TRUE), 0)
})

test_that("end-to-end: main() runs and the wrong approaches misstate revenue", {
  out <- capture.output(res <- main())
  expect_true(any(grepl("As-of join", out)))
  expect_equal(res$asof_rows, 400L)
  expect_gt(res$naive_rows, res$n_orders)
  expect_gt(res$naive_future_price_rows, 0)
  expect_gt(res$orders_no_price_yet, 0)
  expect_false(isTRUE(all.equal(res$revenue_latest_price_shortcut, res$revenue_correct)))
  expect_gt(res$revenue_naive_row_sum, res$revenue_correct)
})
