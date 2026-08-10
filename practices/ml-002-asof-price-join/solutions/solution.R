# Practice ml-002 - As-of joins: prices effective at order time.
#
# Synthetic retail demo. An orders table (order_id, product_id, order_datetime)
# must be matched to a price_history table (product_id, price, effective_from)
# where prices change over time. The correct price for an order is the most
# recent effective_from at or before order_datetime.
#
# The script:
#   1. generates seeded synthetic data in memory (no files, no downloads),
#   2. shows why a naive equality join on product_id duplicates orders and
#      can attach FUTURE prices,
#   3. computes the correct match with dplyr filter + slice_max per order,
#   4. quantifies the revenue error of the "latest price per product" shortcut.
#
# Run from any working directory:
#   Rscript solution.R
#
# Tests source this file with CPL_SOLUTION_AUTORUN=0 so main() does not fire.

if (!requireNamespace("dplyr", quietly = TRUE)) {
  stop("The 'dplyr' package is required. One-time install: install.packages('dplyr')",
       call. = FALSE)
}

#' Generate seeded synthetic orders and price-history tables.
#'
#' Each product gets 1-5 price rows. Most products are priced in Jan-Feb 2025,
#' but ~10% are first priced only around Jun-Aug, so some early orders have no
#' price in effect yet (the tricky edge case). Orders are placed Mar-Dec 2025.
#'
#' @param n_orders integer, number of orders (default 400)
#' @param n_products integer, number of products (default 60)
#' @param seed integer RNG seed (default 42)
#' @return list(orders = data.frame, price_history = data.frame)
make_synthetic_data <- function(n_orders = 400L, n_products = 60L, seed = 42L) {
  set.seed(seed)
  origin <- as.POSIXct("2025-01-01 00:00:00", tz = "UTC")
  product_ids <- sprintf("P%03d", seq_len(n_products))

  hist_list <- vector("list", n_products)
  for (i in seq_len(n_products)) {
    pid <- product_ids[i]
    n_rev <- sample(1:5, 1)                       # 1-5 price versions
    late_starter <- runif(1) < 0.10
    first_day <- if (late_starter) sample(150:239, 1) else sample(0:59, 1)
    later_days <- if (n_rev > 1) {
      sort(sample((first_day + 1):364, n_rev - 1, replace = FALSE))
    } else {
      integer(0)
    }
    days <- c(first_day, later_days)
    prices <- numeric(n_rev)
    price <- runif(1, 5, 120)
    for (k in seq_len(n_rev)) {
      if (k > 1) price <- max(1, price * runif(1, 0.85, 1.25))
      prices[k] <- round(price, 2)
    }
    minutes <- sample(0:1439, n_rev, replace = TRUE)
    hist_list[[i]] <- data.frame(
      product_id = pid,
      price = prices,
      effective_from = origin + days * 86400 + minutes * 60
    )
  }
  price_history <- do.call(rbind, hist_list)
  rownames(price_history) <- NULL

  order_days <- sample(59:364, n_orders, replace = TRUE)   # Mar 1 onwards
  order_minutes <- sample(0:1439, n_orders, replace = TRUE)
  orders <- data.frame(
    order_id = sprintf("O%04d", seq_len(n_orders)),
    product_id = sample(product_ids, n_orders, replace = TRUE),
    order_datetime = origin + order_days * 86400 + order_minutes * 60
  )
  list(orders = orders, price_history = price_history)
}

#' The WRONG approach: plain equality join on product_id.
#'
#' Every order matches every price version of its product, so rows are
#' duplicated and some attached prices have effective_from AFTER the order.
#' Kept only to measure how bad the mistake is.
naive_price_join <- function(orders, price_history) {
  dplyr::left_join(orders, price_history, by = "product_id",
                   relationship = "many-to-many")
}

#' Correct approach: as-of join via filter + slice_max per order.
#'
#' Join all candidate price versions, keep only those already in effect
#' (effective_from <= order_datetime), then take the latest candidate per
#' order. Finally re-join to the full orders table so no-price-yet orders
#' survive with NA instead of vanishing.
#'
#' @return one row per order: order_id, product_id, order_datetime,
#'   price, effective_from -- sorted by order_id.
asof_price_join <- function(orders, price_history) {
  candidates <- dplyr::inner_join(orders, price_history, by = "product_id",
                                  relationship = "many-to-many") |>
    dplyr::filter(effective_from <= order_datetime) |>
    dplyr::group_by(order_id) |>
    dplyr::slice_max(effective_from, n = 1, with_ties = FALSE) |>
    dplyr::ungroup()
  orders |>
    dplyr::left_join(
      dplyr::select(candidates, order_id, price, effective_from),
      by = "order_id"
    ) |>
    dplyr::arrange(order_id)
}

#' Another WRONG approach: bill every order at the product's latest price.
#'
#' Fixes the row count but ignores when each order happened, so any order
#' placed before the final price change is billed incorrectly.
latest_price_shortcut <- function(orders, price_history) {
  latest <- price_history |>
    dplyr::group_by(product_id) |>
    dplyr::slice_max(effective_from, n = 1, with_ties = FALSE) |>
    dplyr::ungroup()
  dplyr::left_join(orders, dplyr::select(latest, product_id, price),
                   by = "product_id")
}

#' Run the full demo, print the key numbers, and return them invisibly.
main <- function() {
  dat <- make_synthetic_data()
  orders <- dat$orders
  price_history <- dat$price_history

  naive <- naive_price_join(orders, price_history)
  future_rows <- sum(naive$effective_from > naive$order_datetime, na.rm = TRUE)

  correct <- asof_price_join(orders, price_history)
  stopifnot(nrow(correct) == nrow(orders))
  matched <- correct[!is.na(correct$price), ]
  stopifnot(all(matched$effective_from <= matched$order_datetime))
  missing <- sum(is.na(correct$price))

  revenue_correct <- sum(correct$price, na.rm = TRUE)
  shortcut <- latest_price_shortcut(orders, price_history)
  revenue_shortcut <- sum(shortcut$price, na.rm = TRUE)
  revenue_naive_sum <- sum(naive$price, na.rm = TRUE)

  cat("ml-002  As-of joins: prices effective at order time (R)\n")
  cat(strrep("-", 55), "\n", sep = "")
  cat(sprintf("orders:                       %d rows\n", nrow(orders)))
  cat(sprintf("price history:                %d rows across %d products\n",
              nrow(price_history), length(unique(price_history$product_id))))
  cat("\nNaive equality join on product_id (WRONG):\n")
  cat(sprintf("  result rows:                %d (orders duplicated x%.2f)\n",
              nrow(naive), nrow(naive) / nrow(orders)))
  cat(sprintf("  rows carrying a FUTURE price: %d\n", future_rows))
  cat(sprintf("  sum of price column:        %.2f (meaningless: multiple-counts orders)\n",
              revenue_naive_sum))
  cat("\nAs-of join (filter + slice_max per order):\n")
  cat(sprintf("  result rows:                %d (one per order)\n", nrow(correct)))
  cat(sprintf("  orders with no price yet:   %d\n", missing))
  cat(sprintf("  correct revenue:            %.2f\n", revenue_correct))
  cat("\nLatest-price-per-product shortcut (also WRONG):\n")
  cat(sprintf("  revenue:                    %.2f\n", revenue_shortcut))
  cat(sprintf("  error vs correct:           %+.2f\n",
              revenue_shortcut - revenue_correct))

  invisible(list(
    n_orders = nrow(orders),
    n_price_rows = nrow(price_history),
    naive_rows = nrow(naive),
    naive_future_price_rows = future_rows,
    asof_rows = nrow(correct),
    orders_no_price_yet = missing,
    revenue_correct = revenue_correct,
    revenue_latest_price_shortcut = revenue_shortcut,
    revenue_naive_row_sum = revenue_naive_sum
  ))
}

if (identical(Sys.getenv("CPL_SOLUTION_AUTORUN", "1"), "1")) main()
